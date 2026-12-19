#!/usr/bin/env python3
"""Read-only Morpho Blue discovery and bounded state enrichment.

Configuration is enumerated for each requested chain. To keep public API use
below documented abuse thresholds, dynamic state/liquidity is enriched for a
deterministic bounded sample (15 markets per chain). No Action API calls.
"""
from __future__ import annotations
import argparse, csv, json, sqlite3, sys, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
import requests

BASE = "https://api.morpho.org"
CHAINS = {
    1: "Ethereum", 42161: "Arbitrum", 8453: "Base",
    10: "Optimism", 56: "BNB Chain", 137: "Polygon",
}
HEADERS = {"User-Agent": "defi-lab-readonly-research/1.0", "Accept": "application/json"}
SAMPLE_PER_CHAIN = 15
PRIORITY_MARKETS = {
    1: [
        "0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96",
        "0x90ef0c5a0dc7c4de4ad4585002d44e9d411d212d2f6258e94948beecf8b4c0d5",
        "0xc9629945524f3fde56c7e8854a6c3d48e76b9d97236abbe73c750fcc7aeb8501",
        "0x2a0b893471c785a1f0fda00df7fca578b703eef7ae7186d2429c2824b5212467",
        "0xaf2e077047775d7cac1f270bba9cb4c6286114b5000d4d647a1b577c7e28d41b",
        "0xe3df58f9d3011b7481ff36b939fa5f8da642f34ea5792d25d3958dbf1efa26d7",
        "0x002278ea242ec722813b4fe3c8eeaa07dbc331c731cc0b4248a1bf0771f933ea"
    ],
    8453: [
        "0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354",
        "0x2e26ecfe44dd56f2e6b0257e421e69474e838397b7194e2c934195c6d975af62",
        "0x6b18063dad27c7493f47350f7c066f430e004feb78d00e9b1d46d6b5098fee92"
    ]
}  # Buff Phase 39 top-risk Morpho market IDs

def now():
    return datetime.now(timezone.utc).isoformat()

def get_json(session, url, params=None, retries=3):
    errors=[]
    for attempt in range(1, retries+1):
        try:
            r=session.get(url, params=params, headers=HEADERS, timeout=(10,35))
            if r.status_code == 429:
                wait=min(int(r.headers.get("Retry-After","30")), 120)
                errors.append({"attempt":attempt,"status":429,"error":"rate limited","retry_after":wait,"url":r.url})
                if attempt < retries:
                    time.sleep(wait)
                    continue
            r.raise_for_status()
            body=r.json()
            if not isinstance(body,dict) or "data" not in body:
                raise ValueError("Unexpected Morpho response envelope")
            return body, errors
        except Exception as exc:
            errors.append({"attempt":attempt,"status":getattr(getattr(exc,"response",None),"status_code",None),"error":str(exc),"url":url})
            if attempt < retries:
                time.sleep(2 ** (attempt-1))
    return None, errors

def init_db(con):
    con.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS morpho_runs(
      run_id TEXT PRIMARY KEY, started_at TEXT, completed_at TEXT,
      api_base TEXT, status TEXT, market_count INTEGER, enriched_count INTEGER,
      chain_results_json TEXT);
    CREATE TABLE IF NOT EXISTS morpho_blue_markets(
      chain_id INTEGER NOT NULL, market_id TEXT NOT NULL, chain_name TEXT,
      loan_token TEXT, collateral_token TEXT, oracle_address TEXT, irm_address TEXT,
      lltv_wad TEXT, creation_block_number TEXT, creation_timestamp INTEGER,
      source_url TEXT, retrieved_at TEXT, raw_json TEXT,
      PRIMARY KEY(chain_id,market_id));
    CREATE TABLE IF NOT EXISTS morpho_market_state(
      chain_id INTEGER NOT NULL, market_id TEXT NOT NULL, retrieved_at TEXT,
      total_supply_assets TEXT, total_borrow_assets TEXT, total_supply_shares TEXT,
      total_borrow_shares TEXT, raw_json TEXT,
      PRIMARY KEY(chain_id,market_id));
    CREATE TABLE IF NOT EXISTS morpho_market_liquidity(
      chain_id INTEGER NOT NULL, market_id TEXT NOT NULL, retrieved_at TEXT,
      market_liquidity TEXT, reallocatable_liquidity TEXT,
      borrow_amount_to_target_utilization TEXT, raw_json TEXT,
      PRIMARY KEY(chain_id,market_id));
    CREATE TABLE IF NOT EXISTS morpho_api_failures(
      run_id TEXT, chain_id INTEGER, endpoint TEXT, attempt INTEGER,
      status_code INTEGER, occurred_at TEXT, error TEXT, request_url TEXT);
    """)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--db",default="database/defi_intelligence.sqlite")
    ap.add_argument("--out-dir",default="artifacts/morpho")
    ap.add_argument("--sample-per-chain",type=int,default=SAMPLE_PER_CHAIN)
    args=ap.parse_args()
    started=now()
    run_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out=Path(args.out_dir); out.mkdir(parents=True,exist_ok=True)
    db=Path(args.db); db.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(db); init_db(con)
    session=requests.Session()
    all_markets=[]; chain_results={}; failures=[]; enriched=0
    for chain_id, chain_name in CHAINS.items():
        cursor=None; page=0; chain_markets=[]; chain_errors=[]
        while True:
            params={"chain_id":chain_id,"limit":1000}
            if cursor is not None: params["cursor"]=cursor
            body, errs=get_json(session,f"{BASE}/v0/blue/markets",params)
            for e in errs:
                e.update({"chain_id":chain_id,"endpoint":"markets","occurred_at":now()})
                failures.append(e); chain_errors.append(e)
            if body is None: break
            rows=body.get("data") or []
            if not isinstance(rows,list): 
                chain_errors.append({"chain_id":chain_id,"endpoint":"markets","error":"data is not a list","occurred_at":now()}); break
            page += 1
            stamp=now()
            for m in rows:
                if not isinstance(m,dict) or not m.get("market_id"): continue
                rec={
                  "chain_id":chain_id,"chain_name":chain_name,"market_id":str(m["market_id"]),
                  "loan_token":m.get("loan_token"),"collateral_token":m.get("collateral_token"),
                  "oracle_address":m.get("oracle_address"),"irm_address":m.get("irm_address"),
                  "lltv_wad":m.get("lltv_wad"),"creation_block_number":m.get("creation_block_number"),
                  "creation_timestamp":m.get("creation_timestamp"),"source_url":f"{BASE}/v0/blue/markets",
                  "retrieved_at":stamp,"raw_json":json.dumps(m,separators=(",",":"))
                }
                chain_markets.append(rec); all_markets.append(rec)
                con.execute("""INSERT INTO morpho_blue_markets VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                  ON CONFLICT(chain_id,market_id) DO UPDATE SET
                  chain_name=excluded.chain_name,loan_token=excluded.loan_token,
                  collateral_token=excluded.collateral_token,oracle_address=excluded.oracle_address,
                  irm_address=excluded.irm_address,lltv_wad=excluded.lltv_wad,
                  creation_block_number=excluded.creation_block_number,
                  creation_timestamp=excluded.creation_timestamp,source_url=excluded.source_url,
                  retrieved_at=excluded.retrieved_at,raw_json=excluded.raw_json""",
                  tuple(rec[k] for k in ["chain_id","market_id","chain_name","loan_token","collateral_token","oracle_address","irm_address","lltv_wad","creation_block_number","creation_timestamp","source_url","retrieved_at","raw_json"]))
            cursor=body.get("cursor")
            if not cursor: break
            if page >= 100:
                chain_errors.append({"chain_id":chain_id,"endpoint":"markets","error":"pagination safety cap reached","occurred_at":now()}); break
            time.sleep(0.15)
        # Enrich a deterministic bounded sample; this is explicitly not full state coverage.
        priority_ids=PRIORITY_MARKETS.get(chain_id, [])
        by_id={m["market_id"].lower():m for m in chain_markets}
        priority=[by_id[mid.lower()] for mid in priority_ids if mid.lower() in by_id]
        remaining=sorted([m for m in chain_markets if m["market_id"].lower() not in {x["market_id"].lower() for x in priority}],key=lambda x:x["market_id"])
        sample=(priority + remaining)[:max(0,args.sample_per_chain)]
        for m in sample:
            selector=f'{chain_id}:{m["market_id"]}'
            for endpoint,table in [("state","morpho_market_state"),("liquidity","morpho_market_liquidity")]:
                url=f"{BASE}/v0/blue/markets/{quote(selector,safe=':')}/{endpoint}"
                body, errs=get_json(session,url)
                for e in errs:
                    e.update({"chain_id":chain_id,"endpoint":endpoint,"occurred_at":now()})
                    failures.append(e); chain_errors.append(e)
                if body is None: continue
                d=body.get("data") or {}
                stamp=now()
                if endpoint=="state":
                    con.execute("""INSERT INTO morpho_market_state VALUES(?,?,?,?,?,?,?,?)
                      ON CONFLICT(chain_id,market_id) DO UPDATE SET
                      retrieved_at=excluded.retrieved_at,total_supply_assets=excluded.total_supply_assets,
                      total_borrow_assets=excluded.total_borrow_assets,total_supply_shares=excluded.total_supply_shares,
                      total_borrow_shares=excluded.total_borrow_shares,raw_json=excluded.raw_json""",
                      (chain_id,m["market_id"],stamp,d.get("total_supply_assets"),d.get("total_borrow_assets"),d.get("total_supply_shares"),d.get("total_borrow_shares"),json.dumps(d,separators=(",",":"))))
                else:
                    con.execute("""INSERT INTO morpho_market_liquidity VALUES(?,?,?,?,?,?,?)
                      ON CONFLICT(chain_id,market_id) DO UPDATE SET
                      retrieved_at=excluded.retrieved_at,market_liquidity=excluded.market_liquidity,
                      reallocatable_liquidity=excluded.reallocatable_liquidity,
                      borrow_amount_to_target_utilization=excluded.borrow_amount_to_target_utilization,
                      raw_json=excluded.raw_json""",
                      (chain_id,m["market_id"],stamp,d.get("market_liquidity"),d.get("reallocatable_liquidity"),d.get("borrow_amount_to_target_utilization"),json.dumps(d,separators=(",",":"))))
            enriched += 1
            time.sleep(0.12)
        chain_results[str(chain_id)]={"chain":chain_name,"markets_found":len(chain_markets),"pages":page,
          "sample_enriched":len(sample),"errors":len(chain_errors),
          "coverage_note":"All returned configuration rows paginated; dynamic state/liquidity enriched only for bounded deterministic sample."}
        con.commit()
    for e in failures:
        con.execute("INSERT INTO morpho_api_failures VALUES(?,?,?,?,?,?,?,?)",
          (run_id,e.get("chain_id"),e.get("endpoint"),e.get("attempt"),e.get("status"),e.get("occurred_at"),e.get("error"),e.get("url")))
    status="success" if all_markets and not failures else ("partial" if all_markets else "failed")
    completed=now()
    con.execute("INSERT INTO morpho_runs VALUES(?,?,?,?,?,?,?,?)",
      (run_id,started,completed,BASE,status,len(all_markets),enriched,json.dumps(chain_results)))
    con.commit(); con.close()
    fields=["chain_id","chain_name","market_id","loan_token","collateral_token","oracle_address","irm_address","lltv_wad","creation_block_number","creation_timestamp","retrieved_at","source_url"]
    with (out/"morpho_blue_markets.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows([{k:m.get(k) for k in fields} for m in all_markets])
    report={"run_id":run_id,"started_at":started,"completed_at":completed,"api_base":BASE,
      "status":status,"total_markets":len(all_markets),"sample_enriched":enriched,
      "sample_per_chain":args.sample_per_chain,"priority_market_ids":PRIORITY_MARKETS,"chains":chain_results,"failures":failures,
      "scope_note":"Morpho Blue only. This API does not cover BNB Chain or Solana in its documented supported-chain list; attempted chain filters and failures are retained. Directory/API indexed markets are candidates until independently verified on-chain.",
      "liquidity_note":"Only sampled markets have liquidity endpoint observations. No unqueried liquidity is imputed as zero.",
      "amount_note":"Raw amount strings are retained exactly; decimals and USD conversion require token metadata and are not inferred here.",
      "references":["https://docs.morpho.org/api/","https://docs.morpho.org/api/blue/list-markets/","https://docs.morpho.org/api/blue/get-market/"]}
    (out/"morpho_discovery_run.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if all_markets else 2

if __name__=="__main__": sys.exit(main())
