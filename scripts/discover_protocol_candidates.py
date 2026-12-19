#!/usr/bin/env python3
"""Free, read-only protocol-directory discovery. Directory candidates are NOT verified markets."""
from __future__ import annotations
import argparse, csv, json, os, sqlite3, sys, time
from datetime import datetime, timezone
from pathlib import Path
import requests

URL = "https://api.llama.fi/protocols"
CHAINS = {"Ethereum", "Arbitrum", "Base", "Optimism", "BSC", "Polygon", "Solana"}
CATEGORIES = {"Lending", "CDP", "Borrowing"}
HEADERS = {"User-Agent": "defi-lab-readonly-research/1.0", "Accept": "application/json"}

def utcnow():
    return datetime.now(timezone.utc).isoformat()

def fetch():
    errors=[]
    for attempt in range(4):
        try:
            r=requests.get(URL, headers=HEADERS, timeout=(10,45))
            r.raise_for_status()
            data=r.json()
            if not isinstance(data,list):
                raise ValueError(f"Unexpected response type: {type(data).__name__}")
            return data, errors
        except Exception as e:
            errors.append({"source":URL,"attempt":attempt+1,"time":utcnow(),"error":str(e)})
            if attempt < 3: time.sleep(2 ** attempt)
    return None, errors

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out-dir",default="artifacts/discovery")
    ap.add_argument("--db",default="database/defi_intelligence.sqlite")
    args=ap.parse_args()
    started=utcnow()
    out=Path(args.out_dir); out.mkdir(parents=True,exist_ok=True)
    dbp=Path(args.db); dbp.parent.mkdir(parents=True,exist_ok=True)
    data,errors=fetch()
    run_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    con=sqlite3.connect(dbp)
    con.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS discovery_runs(
      run_id TEXT PRIMARY KEY, started_at TEXT, completed_at TEXT,
      source TEXT, source_status TEXT, raw_count INTEGER, candidate_count INTEGER);
    CREATE TABLE IF NOT EXISTS protocol_candidates(
      source TEXT NOT NULL, source_id TEXT NOT NULL, name TEXT, slug TEXT,
      category TEXT, chains_json TEXT, tvl_usd REAL, url TEXT,
      first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
      PRIMARY KEY(source,source_id));
    CREATE TABLE IF NOT EXISTS source_failures(
      run_id TEXT, source TEXT, attempt INTEGER, occurred_at TEXT, error TEXT);
    """)
    candidates=[]
    if data is not None:
        for p in data:
            if not isinstance(p,dict): continue
            chains=p.get("chains") or []
            category=p.get("category") or ""
            if category not in CATEGORIES or not CHAINS.intersection(chains): continue
            slug=str(p.get("slug") or p.get("name") or "")
            candidates.append({
              "source_id":slug,"name":p.get("name"),"slug":p.get("slug"),
              "category":category,"chains":chains,"tvl":p.get("tvl"),
              "url":p.get("url") or p.get("twitter") or ""
            })
        rawfile=out/"defillama_protocols_raw.json"
        rawfile.write_text(json.dumps({"source":URL,"retrieved_at":utcnow(),"records":data},indent=2),encoding="utf-8")
        with (out/"protocol_candidates.csv").open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=["source_id","name","slug","category","chains","tvl_usd","url","verification_status"])
            w.writeheader()
            for p in candidates:
                w.writerow({"source_id":p["source_id"],"name":p["name"],"slug":p["slug"],"category":p["category"],"chains":";".join(p["chains"]),"tvl_usd":p["tvl"],"url":p["url"],"verification_status":"DIRECTORY_CANDIDATE_NOT_MARKET_VERIFIED"})
        now=utcnow()
        for p in candidates:
            con.execute("""INSERT INTO protocol_candidates
              (source,source_id,name,slug,category,chains_json,tvl_usd,url,first_seen,last_seen)
              VALUES(?,?,?,?,?,?,?,?,?,?)
              ON CONFLICT(source,source_id) DO UPDATE SET
              name=excluded.name,slug=excluded.slug,category=excluded.category,
              chains_json=excluded.chains_json,tvl_usd=excluded.tvl_usd,url=excluded.url,
              last_seen=excluded.last_seen""",
              ("defillama",p["source_id"],p["name"],p["slug"],p["category"],
               json.dumps(p["chains"]),p["tvl"],p["url"],now,now))
    for e in errors:
        con.execute("INSERT INTO source_failures VALUES(?,?,?,?,?)",
          (run_id,e["source"],e["attempt"],e["time"],e["error"]))
    completed=utcnow()
    status="success" if data is not None else "failed"
    con.execute("INSERT INTO discovery_runs VALUES(?,?,?,?,?,?,?)",
      (run_id,started,completed,URL,status,len(data) if data is not None else None,len(candidates)))
    con.commit()
    con.close()
    report={"run_id":run_id,"started_at":started,"completed_at":completed,"source":URL,
      "source_status":status,"raw_protocol_records":len(data) if data is not None else None,
      "candidate_protocols":len(candidates),"networks_in_scope":sorted(CHAINS),
      "categories_included":sorted(CATEGORIES),"source_failures":errors,
      "important_limit":"These are directory protocol candidates, not verified market deployments, not on-chain confirmations, and TVL is not available borrow liquidity."}
    (out/"discovery_run.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if data is not None else 2

if __name__=="__main__":
    sys.exit(main())
