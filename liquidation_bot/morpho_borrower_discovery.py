#!/usr/bin/env python3
"""Read-only Morpho Blue borrower discovery using the official public Read API."""
from __future__ import annotations
import argparse, csv, json, time
from datetime import datetime, timezone
from pathlib import Path
import requests

BASE = "https://api.morpho.org"
HEADERS = {"User-Agent": "defi-lab-liquidation-research/0.2", "Accept": "application/json"}

def get_json(session, url, params=None, retries=3):
    errors=[]
    for attempt in range(1,retries+1):
        try:
            r=session.get(url,params=params,headers=HEADERS,timeout=(10,40))
            if r.status_code==429:
                wait=min(int(r.headers.get("Retry-After","20")),60)
                errors.append({"attempt":attempt,"status":429,"error":"rate limited","retry_after":wait})
                if attempt<retries:
                    time.sleep(wait)
                    continue
            r.raise_for_status()
            body=r.json()
            if not isinstance(body,dict) or not isinstance(body.get("data"),list):
                raise ValueError("Unexpected Morpho borrow-positions response")
            return body,errors
        except Exception as exc:
            errors.append({"attempt":attempt,"status":getattr(getattr(exc,"response",None),"status_code",None),"error":str(exc)})
            if attempt<retries: time.sleep(2**(attempt-1))
    return None,errors

def positive_borrow(row):
    try: return int(row.get("borrow_assets") or "0")>0 or int(row.get("borrow_shares") or "0")>0
    except (TypeError,ValueError): return False

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--markets-csv",default="artifacts/liquidation/morpho/morpho_blue_markets.csv")
    p.add_argument("--out-dir",default="artifacts/liquidation/morpho")
    p.add_argument("--markets-per-chain",type=int,default=15)
    p.add_argument("--max-pages-per-market",type=int,default=3)
    p.add_argument("--pause",type=float,default=0.15)
    a=p.parse_args()
    source=Path(a.markets_csv)
    if not source.exists(): raise SystemExit(f"missing market inventory: {source}")
    by_chain={}
    with source.open(newline="",encoding="utf-8") as f:
        for row in csv.DictReader(f):
            by_chain.setdefault(row["chain_id"],[]).append(row)
    selected=[]
    for chain_id,rows in sorted(by_chain.items(),key=lambda x:int(x[0])):
        selected.extend(rows[:max(0,a.markets_per_chain)])
    session=requests.Session(); candidates={}; failures=[]; markets_checked=0
    started=datetime.now(timezone.utc).isoformat()
    for market in selected:
        chain_id=market["chain_id"]; mid=market["market_id"]
        selector=f"{chain_id}:{mid}"
        cursor=None; page=0; tip=None
        while page<a.max_pages_per_market:
            params={"limit":1000}
            if cursor: params["cursor"]=cursor
            url=f"{BASE}/v0/blue/markets/{selector}/borrow-positions"
            body,errs=get_json(session,url,params)
            for e in errs: failures.append({"chain_id":chain_id,"market_id":mid,"endpoint":"borrow-positions",**e})
            if body is None: break
            page+=1; tip=body.get("last_indexed_block") or tip
            for row in body["data"]:
                if not positive_borrow(row): continue
                addr=(row.get("borrower_address") or "").lower()
                if not addr.startswith("0x") or len(addr)!=42: continue
                key=(chain_id,addr)
                rec=candidates.setdefault(key,{"chain_id":int(chain_id),"borrower_address":addr,"markets":[],"indexed_blocks":[],"source":"Morpho public Read API"})
                rec["markets"].append({"market_id":mid,"borrow_assets":row.get("borrow_assets"),"borrow_shares":row.get("borrow_shares"),"collateral_assets":row.get("collateral_assets")})
            cursor=body.get("cursor")
            if not cursor: break
            time.sleep(a.pause)
        markets_checked+=1
        for rec in candidates.values():
            if rec["chain_id"]==int(chain_id) and any(x["market_id"]==mid for x in rec["markets"]):
                if tip and tip not in rec["indexed_blocks"]: rec["indexed_blocks"].append(tip)
        time.sleep(a.pause)
    out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    rows=[]
    for rec in candidates.values():
        rows.append({"chain_id":rec["chain_id"],"borrower_address":rec["borrower_address"],"market_count":len(rec["markets"]),"market_ids":";".join(x["market_id"] for x in rec["markets"]),"indexed_blocks":";".join(rec["indexed_blocks"]),"markets_json":json.dumps(rec["markets"],separators=(",",":")),"source":rec["source"]})
    rows.sort(key=lambda x:(x["chain_id"],x["borrower_address"]))
    csv_path=out/"morpho_borrower_candidates.csv"
    fields=["chain_id","borrower_address","market_count","market_ids","indexed_blocks","markets_json","source"]
    with csv_path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    report={"checked_at":datetime.now(timezone.utc).isoformat(),"started_at":started,"status":"success" if not failures else ("partial" if rows else "failed"),"mode":"READ_ONLY_BORROWER_CANDIDATE_DISCOVERY","markets_inventory":str(source),"markets_checked":markets_checked,"candidate_borrower_addresses":len(rows),"candidate_market_positions":sum(x["market_count"] for x in rows),"markets_per_chain_limit":a.markets_per_chain,"max_pages_per_market":a.max_pages_per_market,"failures":failures,"important_limitations":["A borrower position is not proof of liquidation eligibility.","Morpho API pagination is not snapshot-isolated and rows can change between pages.","The API response indexed block is freshness metadata; it is not an on-chain verification block.","Re-read market state, oracle price and borrower position at one pinned RPC block before computing eligibility.","This initial bounded sample is not a complete scan of all discovered markets."],"source_docs":["https://docs.morpho.org/api/blue/get-blue-market-borrow-positions/","https://docs.morpho.org/api/blue/get-market-positions-health/"]}
    (out/"morpho_borrower_discovery.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2)); print(f"saved={csv_path}")
    return 0 if report["status"] in ("success","partial") else 2

if __name__=="__main__": raise SystemExit(main())
