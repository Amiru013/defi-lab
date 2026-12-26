#!/usr/bin/env python3
"""Concurrent, read-only Morpho borrower discovery with deterministic market prioritization."""
from __future__ import annotations
import argparse, csv, json, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import requests

BASE="https://api.morpho.org"
HEADERS={"User-Agent":"defi-lab-liquidation-research/0.4","Accept":"application/json"}

def get_json(session,url,params=None,retries=3):
    errors=[]
    for attempt in range(1,retries+1):
        try:
            r=session.get(url,params=params,headers=HEADERS,timeout=(8,25))
            if r.status_code==429:
                wait=min(int(r.headers.get("Retry-After","10")),30)
                errors.append({"attempt":attempt,"status":429,"error":"rate limited","retry_after":wait})
                if attempt<retries: time.sleep(wait); continue
            r.raise_for_status(); body=r.json()
            if not isinstance(body,dict) or not isinstance(body.get("data"),list):
                raise ValueError("Unexpected Morpho borrow-positions response")
            return body,errors
        except Exception as exc:
            errors.append({"attempt":attempt,"status":getattr(getattr(exc,"response",None),"status_code",None),"error":str(exc)})
            if attempt<retries: time.sleep(min(2**(attempt-1),4))
    return None,errors

def positive_borrow(row):
    try: return int(row.get("borrow_assets") or "0")>0 or int(row.get("borrow_shares") or "0")>0
    except (TypeError,ValueError): return False

def market_rank(row):
    """Use numeric debt/liquidity fields if the inventory supplies them; otherwise stable API order."""
    for key in ("total_borrow_assets","borrow_assets","totalBorrowAssets","market_liquidity","marketLiquidity"):
        value=row.get(key)
        if value not in (None,""):
            try: return (1,int(value))
            except (TypeError,ValueError): pass
    return (0,0)

def scan_market(market,max_pages):
    chain_id=market["chain_id"]; mid=market["market_id"]; selector=f"{chain_id}:{mid}"
    session=requests.Session(); candidates={}; failures=[]; cursor=None; page=0; tip=None; positions=0
    while page<max_pages:
        params={"limit":1000}
        if cursor: params["cursor"]=cursor
        body,errs=get_json(session,f"{BASE}/v0/blue/markets/{selector}/borrow-positions",params)
        failures.extend({"chain_id":chain_id,"market_id":mid,"endpoint":"borrow-positions",**e} for e in errs)
        if body is None: break
        page+=1; tip=body.get("last_indexed_block") or tip
        for row in body["data"]:
            if not positive_borrow(row): continue
            addr=(row.get("borrower_address") or "").lower()
            if not addr.startswith("0x") or len(addr)!=42: continue
            rec=candidates.setdefault(addr,{"chain_id":int(chain_id),"borrower_address":addr,"markets":[],"indexed_blocks":[],"source":"Morpho public Read API"})
            rec["markets"].append({"market_id":mid,"borrow_assets":row.get("borrow_assets"),"borrow_shares":row.get("borrow_shares"),"collateral_assets":row.get("collateral_assets")})
            positions+=1
        cursor=body.get("cursor")
        if not cursor: break
    for rec in candidates.values():
        if tip: rec["indexed_blocks"].append(tip)
    return {"chain_id":int(chain_id),"market_id":mid,"candidates":candidates,"failures":failures,"pages":page,"positions":positions,"tip":tip}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--markets-csv",default="artifacts/liquidation/morpho/morpho_blue_markets.csv")
    p.add_argument("--out-dir",default="artifacts/liquidation/morpho")
    p.add_argument("--markets-per-chain",type=int,default=40)
    p.add_argument("--max-pages-per-market",type=int,default=3)
    p.add_argument("--workers",type=int,default=4)
    a=p.parse_args()
    source=Path(a.markets_csv)
    if not source.exists(): raise SystemExit(f"missing market inventory: {source}")
    by_chain={}
    with source.open(newline="",encoding="utf-8-sig") as f:
        for row in csv.DictReader(f): by_chain.setdefault(row["chain_id"],[]).append(row)
    selected=[]
    for cid,rows in sorted(by_chain.items(),key=lambda x:int(x[0])):
        ordered=sorted(enumerate(rows),key=lambda pair:(market_rank(pair[1]),-pair[0]),reverse=True)
        selected.extend(row for _,row in ordered[:max(0,a.markets_per_chain)])
    started=datetime.now(timezone.utc).isoformat(); results=[]; failures=[]
    with ThreadPoolExecutor(max_workers=max(1,min(a.workers,8))) as pool:
        futures=[pool.submit(scan_market,m,a.max_pages_per_market) for m in selected]
        for future in as_completed(futures):
            try: results.append(future.result())
            except Exception as exc: failures.append({"error":str(exc)})
    candidates={}
    for result in results:
        failures.extend(result["failures"])
        for addr,rec in result["candidates"].items():
            key=(rec["chain_id"],addr)
            dest=candidates.setdefault(key,{"chain_id":rec["chain_id"],"borrower_address":addr,"markets":[],"indexed_blocks":[],"source":rec["source"]})
            dest["markets"].extend(rec["markets"])
            dest["indexed_blocks"].extend(x for x in rec["indexed_blocks"] if x not in dest["indexed_blocks"])
    rows=[]
    for rec in candidates.values():
        rows.append({"chain_id":rec["chain_id"],"borrower_address":rec["borrower_address"],"market_count":len(rec["markets"]),"market_ids":";".join(x["market_id"] for x in rec["markets"]),"indexed_blocks":";".join(rec["indexed_blocks"]),"markets_json":json.dumps(rec["markets"],separators=(",",":")),"source":rec["source"]})
    rows.sort(key=lambda x:(x["chain_id"],x["borrower_address"]))
    out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    csv_path=out/"morpho_borrower_candidates.csv"
    fields=["chain_id","borrower_address","market_count","market_ids","indexed_blocks","markets_json","source"]
    with csv_path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
    report={"checked_at":datetime.now(timezone.utc).isoformat(),"started_at":started,"status":"success" if not failures else ("partial" if rows else "failed"),
      "mode":"READ_ONLY_CONCURRENT_BORROWER_CANDIDATE_DISCOVERY","markets_inventory":str(source),"markets_checked":len(results),
      "candidate_borrower_addresses":len(rows),"candidate_market_positions":sum(x["market_count"] for x in rows),
      "markets_per_chain_limit":a.markets_per_chain,"max_pages_per_market":a.max_pages_per_market,"workers":max(1,min(a.workers,8)),
      "market_ranking":"descending numeric debt/liquidity fields when present in inventory; otherwise stable original API order. Ranking coverage is not guaranteed.",
      "market_scan_results":[{"chain_id":x["chain_id"],"market_id":x["market_id"],"pages":x["pages"],"positions":x["positions"],"indexed_block":x["tip"]} for x in results],
      "failures":failures,"important_limitations":["A borrower position is not proof of liquidation eligibility.","Morpho API pagination is not snapshot-isolated.","API indexed block is freshness metadata, not an on-chain verification block.","Re-read position, market state and oracle at one pinned RPC block.","Bounded scan is not complete coverage."]}
    (out/"morpho_borrower_discovery.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2)); return 0 if report["status"] in ("success","partial") else 2
if __name__=="__main__": raise SystemExit(main())
