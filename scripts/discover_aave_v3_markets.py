#!/usr/bin/env python3
"""Read-only Aave V3 market/reserve discovery through the official AaveKit GraphQL API."""
from __future__ import annotations
import argparse, csv, json, sqlite3, sys, time
from datetime import datetime, timezone
from pathlib import Path
import requests

URL="https://api.v3.aave.com/graphql"
CHAINS={1:"Ethereum",42161:"Arbitrum",8453:"Base",10:"Optimism",56:"BNB Chain",137:"Polygon"}
HEADERS={"User-Agent":"defi-lab-readonly-research/1.0","Content-Type":"application/json","Accept":"application/json"}
QUERY="""
query Markets($chainIds: [ChainId!]!) {
  markets(request: {chainIds: $chainIds}) {
    name
    chain { name chainId }
    address
    icon
    totalMarketSize
    totalAvailableLiquidity
    supplyReserves: reserves(request: {reserveType: SUPPLY}) {
      underlyingToken { address name symbol decimals }
      aToken { address symbol }
      usdOracleAddress
      usdExchangeRate
      size { usd usdPerToken amount { raw decimals value } }
      isFrozen
      isPaused
      flashLoanEnabled
      supplyInfo {
        apy { value formatted }
        total { raw decimals value }
        maxLTV { value formatted }
        liquidationThreshold { value formatted }
        liquidationBonus { value formatted }
        canBeCollateral
        supplyCap { usd amount { value } }
        supplyCapReached
      }
    }
    borrowReserves: reserves(request: {reserveType: BORROW}) {
      underlyingToken { address name symbol decimals }
      aToken { address symbol }
      vToken { address symbol }
      usdOracleAddress
      usdExchangeRate
      size { usd usdPerToken amount { raw decimals value } }
      isFrozen
      isPaused
      borrowInfo {
        apy { value formatted }
        total { usd amount { value } }
        borrowCap { usd amount { value } }
        availableLiquidity { usd amount { value } }
        utilizationRate { value formatted }
        borrowingState
        borrowCapReached
      }
    }
  }
}
"""

def now(): return datetime.now(timezone.utc).isoformat()

def init_db(c):
    c.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS aave_v3_runs(
      run_id TEXT PRIMARY KEY, started_at TEXT, completed_at TEXT,
      endpoint TEXT, status TEXT, market_count INTEGER, reserve_count INTEGER,
      chain_results_json TEXT);
    CREATE TABLE IF NOT EXISTS aave_v3_markets(
      chain_id INTEGER NOT NULL, market_address TEXT NOT NULL, market_name TEXT,
      total_market_size_usd TEXT, total_available_liquidity_usd TEXT,
      retrieved_at TEXT, source_url TEXT, raw_json TEXT,
      PRIMARY KEY(chain_id,market_address));
    CREATE TABLE IF NOT EXISTS aave_v3_reserves(
      chain_id INTEGER NOT NULL, market_address TEXT NOT NULL, token_address TEXT NOT NULL,
      symbol TEXT, decimals INTEGER, oracle_address TEXT, a_token TEXT, v_token TEXT,
      supplied_amount TEXT, supplied_usd TEXT, borrow_amount TEXT, borrow_usd TEXT,
      available_liquidity TEXT, available_liquidity_usd TEXT, utilization TEXT,
      max_ltv TEXT, liquidation_threshold TEXT, liquidation_bonus TEXT,
      supply_cap TEXT, borrow_cap TEXT, can_be_collateral INTEGER,
      is_frozen INTEGER, is_paused INTEGER, flash_loan_enabled INTEGER,
      retrieved_at TEXT, raw_json TEXT, borrowing_state TEXT,
      borrow_cap_reached INTEGER, supply_cap_reached INTEGER,
      PRIMARY KEY(chain_id,market_address,token_address));
    CREATE TABLE IF NOT EXISTS aave_v3_failures(
      run_id TEXT, chain_id INTEGER, occurred_at TEXT, status_code INTEGER, error TEXT);
    """)
    existing={row[1] for row in c.execute("PRAGMA table_info(aave_v3_reserves)")}
    for name,kind in [("borrowing_state","TEXT"),("borrow_cap_reached","INTEGER"),("supply_cap_reached","INTEGER")]:
        if name not in existing:
            c.execute(f"ALTER TABLE aave_v3_reserves ADD COLUMN {name} {kind}")

def post(session, chain_id):
    errors=[]
    for attempt in range(1,4):
        try:
            r=session.post(URL,headers=HEADERS,json={"query":QUERY,"variables":{"chainIds":[chain_id]}},timeout=(10,60))
            if r.status_code==429:
                wait=min(int(r.headers.get("Retry-After","30")),120)
                errors.append({"attempt":attempt,"status_code":429,"error":"rate limited","retry_after":wait})
                if attempt<3: time.sleep(wait); continue
            r.raise_for_status()
            body=r.json()
            if body.get("errors"): raise ValueError(json.dumps(body["errors"])[:3000])
            if not isinstance(body.get("data",{}).get("markets"),list):
                raise ValueError("Unexpected GraphQL markets response")
            return body["data"]["markets"],errors
        except Exception as e:
            errors.append({"attempt":attempt,"status_code":getattr(getattr(e,"response",None),"status_code",None),"error":str(e)})
            if attempt<3: time.sleep(2**(attempt-1))
    return None,errors

def val(obj,*path):
    x=obj
    for p in path:
        if not isinstance(x,dict): return None
        x=x.get(p)
    return x

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--db",default="database/defi_intelligence.sqlite")
    ap.add_argument("--out-dir",default="artifacts/aave")
    a=ap.parse_args(); started=now()
    run_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    db=Path(a.db); db.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(db); init_db(con); s=requests.Session()
    all_markets=[]; all_reserves=[]; results={}; failures=[]
    for cid,cname in CHAINS.items():
        markets,errs=post(s,cid)
        for e in errs:
            e.update({"chain_id":cid,"occurred_at":now()}); failures.append(e)
            con.execute("INSERT INTO aave_v3_failures VALUES(?,?,?,?,?)",(run_id,cid,e["occurred_at"],e.get("status_code"),e["error"]))
        if markets is None:
            results[str(cid)]={"chain":cname,"status":"failed","market_count":None,"errors":len(errs)}
            continue
        stamp=now(); reserve_count=0
        for m in markets:
            chain=m.get("chain") or {}
            market={"chain_id":cid,"chain_name":chain.get("name",cname),"market_address":m.get("address"),
              "market_name":m.get("name"),"total_market_size_usd":m.get("totalMarketSize"),
              "total_available_liquidity_usd":m.get("totalAvailableLiquidity"),"retrieved_at":stamp,
              "source_url":URL,"raw_json":json.dumps(m,separators=(",",":"))}
            all_markets.append(market)
            con.execute("""INSERT INTO aave_v3_markets VALUES(?,?,?,?,?,?,?,?)
              ON CONFLICT(chain_id,market_address) DO UPDATE SET market_name=excluded.market_name,
              total_market_size_usd=excluded.total_market_size_usd,
              total_available_liquidity_usd=excluded.total_available_liquidity_usd,
              retrieved_at=excluded.retrieved_at,source_url=excluded.source_url,raw_json=excluded.raw_json""",
              tuple(market[k] for k in ["chain_id","market_address","market_name","total_market_size_usd","total_available_liquidity_usd","retrieved_at","source_url","raw_json"]))
            combined={}
            for typ in ("supplyReserves","borrowReserves"):
                for r in (m.get(typ) or []):
                    tok=r.get("underlyingToken") or {}; addr=(tok.get("address") or "").lower()
                    if not addr: continue
                    x=combined.setdefault(addr,{"token":tok,"raw":{}})
                    x["raw"][typ]=r
            for addr,x in combined.items():
                sr=x["raw"].get("supplyReserves") or {}; br=x["raw"].get("borrowReserves") or {}
                si=sr.get("supplyInfo") or {}; bi=br.get("borrowInfo") or {}
                t=x["token"]
                rec={"chain_id":cid,"market_address":m.get("address"),"token_address":t.get("address"),
                  "symbol":t.get("symbol"),"decimals":t.get("decimals"),
                  "oracle_address":sr.get("usdOracleAddress") or br.get("usdOracleAddress"),
                  "a_token":sr.get("aToken",{}).get("address") or br.get("aToken",{}).get("address"),
                  "v_token":br.get("vToken",{}).get("address"),
                  "supplied_amount":val(si,"total","value"),"supplied_usd":val(sr,"size","usd"),
                  "borrow_amount":val(bi,"total","amount","value"),"borrow_usd":val(bi,"total","usd"),
                  "available_liquidity":val(bi,"availableLiquidity","amount","value"),
                  "available_liquidity_usd":val(bi,"availableLiquidity","usd"),
                  "utilization":val(bi,"utilizationRate","value"),"max_ltv":val(si,"maxLTV","value"),
                  "liquidation_threshold":val(si,"liquidationThreshold","value"),
                  "liquidation_bonus":val(si,"liquidationBonus","value"),
                  "supply_cap":val(si,"supplyCap","amount","value"),"borrow_cap":val(bi,"borrowCap","amount","value"),
                  "can_be_collateral":si.get("canBeCollateral"),"is_frozen":sr.get("isFrozen") if sr else br.get("isFrozen"),
                  "is_paused":sr.get("isPaused") if sr else br.get("isPaused"),
                  "flash_loan_enabled":sr.get("flashLoanEnabled"),"retrieved_at":stamp,
                  "raw_json":json.dumps(x["raw"],separators=(",",":")),
                  "borrowing_state":bi.get("borrowingState"),
                  "borrow_cap_reached":bi.get("borrowCapReached"),
                  "supply_cap_reached":si.get("supplyCapReached") }
                all_reserves.append(rec); reserve_count+=1
                cols=list(rec.keys())
                con.execute(f"""INSERT INTO aave_v3_reserves VALUES({','.join('?' for _ in cols)})
                  ON CONFLICT(chain_id,market_address,token_address) DO UPDATE SET
                  {','.join(k+'=excluded.'+k for k in cols[3:])}""",tuple(rec[k] for k in cols))
        results[str(cid)]={"chain":cname,"status":"success","market_count":len(markets),"reserve_count":reserve_count,"errors":len(errs)}
        con.commit()
    completed=now()
    status="success" if all(x["status"]=="success" for x in results.values()) else ("partial" if all_markets else "failed")
    con.execute("INSERT INTO aave_v3_runs VALUES(?,?,?,?,?,?,?,?)",(run_id,started,completed,URL,status,len(all_markets),len(all_reserves),json.dumps(results)))
    con.commit(); con.close()
    with (out/"aave_v3_markets.csv").open("w",newline="",encoding="utf-8") as f:
        cols=["chain_id","chain_name","market_address","market_name","total_market_size_usd","total_available_liquidity_usd","retrieved_at","source_url"]
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows([{k:m.get(k) for k in cols} for m in all_markets])
    with (out/"aave_v3_reserves.csv").open("w",newline="",encoding="utf-8") as f:
        cols=list(all_reserves[0].keys()) if all_reserves else ["chain_id","market_address","token_address","symbol","oracle_address"]
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows(all_reserves)
    report={"run_id":run_id,"started_at":started,"completed_at":completed,"status":status,
      "endpoint":URL,"markets":len(all_markets),"reserve_rows":len(all_reserves),"chains":results,"failures":failures,
      "verification_note":"AaveKit is an official indexed market-data source. Results are not on-chain verified until pool/reserve/oracle addresses and selected values are independently read at a recorded block.",
      "liquidity_note":"totalAvailableLiquidity is market-level indexed liquidity; per-reserve borrowInfo.availableLiquidity is retained separately. Missing fields remain null.",
      "references":["https://aave.com/docs/aave-v3/getting-started/graphql","https://aave.com/docs/aave-v3/markets/data"]}
    (out/"aave_v3_discovery_run.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if all_markets else 2

if __name__=="__main__": sys.exit(main())
