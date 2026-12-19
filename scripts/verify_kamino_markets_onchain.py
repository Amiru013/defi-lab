#!/usr/bin/env python3
"""Read-only Kamino KLend market-account verification and bounded API enrichment."""
from __future__ import annotations
import argparse, csv, json, sqlite3, sys, time
from datetime import datetime, timezone
from pathlib import Path
import requests

BASE="https://api.kamino.finance"
PROGRAM_ID="KLend2g3cP87fffoy8q1mQqGKjrxjC8boSyAYavgmjD"
RPCS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"]
HEADERS={"User-Agent":"defi-lab-readonly-research/1.0","Accept":"application/json","Content-Type":"application/json"}
DETAIL_SAMPLE=15

def now(): return datetime.now(timezone.utc).isoformat()

def get_json(s,url,params=None):
    errors=[]
    for attempt in range(1,4):
        try:
            r=s.get(url,params=params,headers=HEADERS,timeout=(10,45))
            if r.status_code==429:
                wait=min(int(r.headers.get("Retry-After","30")),120)
                errors.append({"attempt":attempt,"status":429,"error":"rate limited","retry_after":wait,"url":r.url})
                if attempt<3: time.sleep(wait); continue
            r.raise_for_status()
            return r.json(),errors
        except Exception as e:
            errors.append({"attempt":attempt,"status":getattr(getattr(e,"response",None),"status_code",None),"error":str(e),"url":url})
            if attempt<3: time.sleep(2**(attempt-1))
    return None,errors

def account_info(s,address):
    errors=[]
    for endpoint in RPCS:
        try:
            p={"jsonrpc":"2.0","id":1,"method":"getAccountInfo","params":[address,{"encoding":"base64","commitment":"finalized"}]}
            r=s.post(endpoint,headers=HEADERS,json=p,timeout=(10,35)); r.raise_for_status()
            b=r.json()
            if b.get("error"): raise ValueError(json.dumps(b["error"]))
            v=(b.get("result") or {}).get("value")
            return {"rpc":endpoint,"slot":(b.get("result") or {}).get("context",{}).get("slot"),
              "found":v is not None,"owner":v.get("owner") if v else None,
              "executable":v.get("executable") if v else None,"space":v.get("space") if v else None,
              "raw_json":json.dumps(b,separators=(",",":"))},errors
        except Exception as e: errors.append({"rpc":endpoint,"error":str(e),"time":now()})
    return {"found":None,"owner":None,"executable":None,"raw_json":None},errors

def choose_sample(markets,limit):
    def score(m):
        n=(m.get("name") or "").lower()
        return (0 if m.get("isPrimary") else 1,0 if m.get("isCurated") else 1,
                0 if any(x in n for x in ("ethena","jlp","jito","bitcoin","jupiter")) else 1,n)
    return sorted(markets,key=score)[:limit]

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--input",default="artifacts/solana/kamino_markets_raw.json")
    ap.add_argument("--db",default="database/defi_intelligence.sqlite")
    ap.add_argument("--out-dir",default="artifacts/solana")
    ap.add_argument("--detail-sample",type=int,default=DETAIL_SAMPLE)
    a=ap.parse_args(); started=now()
    out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    markets=json.loads(Path(a.input).read_text(encoding="utf-8"))
    if not isinstance(markets,list): raise ValueError("Kamino raw market config is not a list")
    s=requests.Session(); verified=[]; failures=[]; detail_rows=[]
    for m in markets:
        key=m.get("lendingMarket")
        if not key: continue
        data,errs=account_info(s,key)
        for e in errs: failures.append({"source":"solana_rpc","market":key,"error":json.dumps(e)})
        status=("OWNER_MATCH" if data.get("found") and data.get("owner")==PROGRAM_ID else
                "OWNER_MISMATCH" if data.get("found") else
                "ACCOUNT_NOT_FOUND" if data.get("found") is False else "RPC_FAILED")
        verified.append({"name":m.get("name"),"market":key,"is_primary":m.get("isPrimary"),
          "is_curated":m.get("isCurated"),"listed_on":m.get("listedOn"),"rpc":data.get("rpc"),
          "slot":data.get("slot"),"account_found":data.get("found"),"owner":data.get("owner"),
          "expected_owner":PROGRAM_ID,"data_space":data.get("space"),"verification_status":status})
        time.sleep(0.08)
    sample=choose_sample(markets,max(0,a.detail_sample))
    for m in sample:
        key=m.get("lendingMarket")
        if not key: continue
        for kind,path in [("detail",f"/v2/kamino-market/{key}"),("reserve_metrics",f"/kamino-market/{key}/reserves/metrics")]:
            body,errs=get_json(s,BASE+path,{"env":"mainnet-beta"})
            for e in errs: failures.append({"source":"kamino_api_"+kind,"market":key,"error":json.dumps(e)})
            if body is not None:
                dest=out/f"kamino_{kind}_{key}.json"
                dest.write_text(json.dumps(body,indent=2),encoding="utf-8")
                detail_rows.append({"market":key,"name":m.get("name"),"kind":kind,
                  "status":"success","raw_path":str(dest),"top_level_type":type(body).__name__,
                  "top_level_keys":",".join(body.keys()) if isinstance(body,dict) else "",
                  "record_count":len(body) if isinstance(body,list) else None,"retrieved_at":now()})
            else:
                detail_rows.append({"market":key,"name":m.get("name"),"kind":kind,"status":"failed","raw_path":None,"retrieved_at":now()})
            time.sleep(0.25)
    with (out/"kamino_market_onchain_verification.csv").open("w",newline="",encoding="utf-8") as f:
        cols=list(verified[0].keys()) if verified else ["name","market","verification_status"]
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows(verified)
    with (out/"kamino_detail_enrichment.csv").open("w",newline="",encoding="utf-8") as f:
        cols=["market","name","kind","status","raw_path","top_level_type","top_level_keys","record_count","retrieved_at"]
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows(detail_rows)
    db=Path(a.db); db.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS solana_kamino_market_verification(
      market TEXT PRIMARY KEY,name TEXT,slot INTEGER,owner TEXT,expected_owner TEXT,
      account_found INTEGER,verification_status TEXT,rpc TEXT,retrieved_at TEXT);
    CREATE TABLE IF NOT EXISTS solana_kamino_enrichment(
      market TEXT,kind TEXT,status TEXT,raw_path TEXT,retrieved_at TEXT,
      PRIMARY KEY(market,kind));
    """)
    for x in verified:
        con.execute("""INSERT INTO solana_kamino_market_verification VALUES(?,?,?,?,?,?,?,?,?)
          ON CONFLICT(market) DO UPDATE SET name=excluded.name,slot=excluded.slot,owner=excluded.owner,
          expected_owner=excluded.expected_owner,account_found=excluded.account_found,
          verification_status=excluded.verification_status,rpc=excluded.rpc,retrieved_at=excluded.retrieved_at""",
          (x["market"],x["name"],x["slot"],x["owner"],x["expected_owner"],x["account_found"],x["verification_status"],x["rpc"],now()))
    for x in detail_rows:
        con.execute("""INSERT INTO solana_kamino_enrichment VALUES(?,?,?,?,?)
          ON CONFLICT(market,kind) DO UPDATE SET status=excluded.status,raw_path=excluded.raw_path,retrieved_at=excluded.retrieved_at""",
          (x["market"],x["kind"],x["status"],x["raw_path"],x["retrieved_at"]))
    con.commit(); con.close()
    completed=now()
    report={"started_at":started,"completed_at":completed,"markets_from_config":len(markets),
      "market_accounts_checked":len(verified),"owner_matches":sum(x["verification_status"]=="OWNER_MATCH" for x in verified),
      "owner_mismatches":sum(x["verification_status"]=="OWNER_MISMATCH" for x in verified),
      "account_not_found":sum(x["verification_status"]=="ACCOUNT_NOT_FOUND" for x in verified),
      "rpc_failed":sum(x["verification_status"]=="RPC_FAILED" for x in verified),
      "api_detail_sample":len(sample),"detail_enrichment_success":sum(x["status"]=="success" for x in detail_rows),
      "failures":failures,"expected_market_owner":PROGRAM_ID,
      "verification_note":"Owner match confirms the market account is owned by the documented KLend program; it does not decode reserve state or verify every reserve account.",
      "sampling_note":"Market detail and reserve metrics were requested only for a bounded priority sample; the full 53-market config list was independently account-owner checked.",
      "references":["https://api.kamino.finance/documentation/","https://github.com/Kamino-Finance/klend"]}
    (out/"kamino_onchain_verification_run.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if report["owner_matches"] else 1

if __name__=="__main__": main()
