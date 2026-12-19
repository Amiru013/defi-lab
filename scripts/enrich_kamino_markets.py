#!/usr/bin/env python3
"""Full Kamino market/reserve enrichment: cap-aware liquidity, collateral pairs, Scope oracle chains and RPC owner checks."""
from __future__ import annotations
import argparse, csv, json, sqlite3, time
from collections import defaultdict, Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
import requests

BASE="https://api.kamino.finance"
PROGRAM_ID="KLend2g3cP87fffoy8q1mQqGKjrxjC8boSyAYavgmjD"
RPCS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"]
HEADERS={"User-Agent":"defi-lab-readonly-research/1.0","Accept":"application/json","Content-Type":"application/json"}
PAIR_SAMPLE=15

def now(): return datetime.now(timezone.utc).isoformat()

def get_json(s,path,params=None):
    errors=[]
    for attempt in range(1,4):
        try:
            r=s.get(BASE+path,params=params,headers=HEADERS,timeout=(10,60))
            if r.status_code==429:
                wait=min(int(r.headers.get("Retry-After","30")),120)
                errors.append({"attempt":attempt,"status":429,"error":"rate limited","retry_after":wait,"url":r.url})
                if attempt<3: time.sleep(wait); continue
            r.raise_for_status()
            return r.json(),errors
        except Exception as e:
            errors.append({"attempt":attempt,"status":getattr(getattr(e,"response",None),"status_code",None),"error":str(e),"path":path})
            if attempt<3: time.sleep(2**(attempt-1))
    return None,errors

def rpc_multiple(s,addresses):
    errors=[]
    for endpoint in RPCS:
        try:
            payload={"jsonrpc":"2.0","id":1,"method":"getMultipleAccounts",
              "params":[addresses,{"encoding":"base64","commitment":"finalized"}]}
            r=s.post(endpoint,headers=HEADERS,json=payload,timeout=(10,60)); r.raise_for_status()
            b=r.json()
            if b.get("error"): raise ValueError(json.dumps(b["error"]))
            return endpoint,(b.get("result") or {}).get("context",{}).get("slot"),(b.get("result") or {}).get("value") or [],errors
        except Exception as e:
            errors.append({"rpc":endpoint,"error":str(e),"time":now()})
    return None,None,[],errors

def flatten_oracle(reserve,kind,chain):
    out=[]
    for i,x in enumerate(chain or []):
        nested=x.get("nested") or {}
        providers=[x.get("provider")]
        providers.extend(y.get("provider") for y in (nested.get("sources") or []) if y.get("provider"))
        if nested.get("source") and nested["source"].get("provider"): providers.append(nested["source"]["provider"])
        if nested.get("cap") and nested["cap"].get("provider"): providers.append(nested["cap"]["provider"])
        if nested.get("floor") and nested["floor"].get("provider"): providers.append(nested["floor"]["provider"])
        out.append({"reserve":reserve,"chain_kind":kind,"chain_index":i,"name":x.get("name"),
          "oracle_type":x.get("oracleType"),"provider":x.get("provider"),"price_id":x.get("priceId"),
          "nested_type":nested.get("type"),"nested_providers":";".join(sorted(set(providers)))})
    return out

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--input",default="artifacts/solana/kamino_markets_raw.json")
    ap.add_argument("--db",default="database/defi_intelligence.sqlite")
    ap.add_argument("--out-dir",default="artifacts/solana")
    ap.add_argument("--pair-sample",type=int,default=PAIR_SAMPLE)
    a=ap.parse_args(); started=now()
    out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    markets=json.loads(Path(a.input).read_text(encoding="utf-8"))
    market_ids=[m.get("lendingMarket") for m in markets if m.get("lendingMarket")]
    s=requests.Session(); failures=[]
    repeated=[("market",m) for m in market_ids]
    metadata,errs=get_json(s,"/markets/batch/metadata",repeated)
    failures.extend([{"source":"market_metadata","error":json.dumps(e)} for e in errs])
    stats,errs=get_json(s,"/reserves/batch/stats",repeated)
    failures.extend([{"source":"reserve_batch_stats","error":json.dumps(e)} for e in errs])
    oracle_prices,errs=get_json(s,"/oracles/prices",{"markets":"all"})
    failures.extend([{"source":"oracle_prices","error":json.dumps(e)} for e in errs])
    account_data,errs=get_json(s,"/kamino-market/reserves/account-data",[("markets",m) for m in market_ids])
    failures.extend([{"source":"reserve_account_data","error":json.dumps(e)} for e in errs])
    (out/"kamino_markets_batch_metadata.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
    (out/"kamino_reserves_batch_stats.json").write_text(json.dumps(stats,indent=2),encoding="utf-8")
    (out/"kamino_oracle_prices_all.json").write_text(json.dumps(oracle_prices,indent=2),encoding="utf-8")
    (out/"kamino_reserve_account_data.json").write_text(json.dumps(account_data,indent=2),encoding="utf-8")

    reserve_to_market={}
    for market,meta in (metadata or {}).items():
        for reserve in meta.get("reserves",[]) or []: reserve_to_market[reserve]=market
    reserve_rows=[]; oracle_rows=[]; provider_counts=Counter()
    for reserve,st in (stats or {}).items():
        oracle=st.get("oracle") or {}
        price_chain=oracle.get("priceChain") or []; twap_chain=oracle.get("twapChain") or []
        for kind,chain in [("price",price_chain),("twap",twap_chain)]:
            for row in flatten_oracle(reserve,kind,chain):
                oracle_rows.append(row)
                if row.get("provider"): provider_counts[(kind,row["provider"],row.get("oracle_type"))]+=1
        reserve_rows.append({"market":reserve_to_market.get(reserve),"reserve":reserve,
          "token":st.get("token"),"collateral_mint":st.get("collateralMintAddress"),
          "rate_type":st.get("rateType"),"status":st.get("status"),
          "total_supply_usd":st.get("totalSupplyUsd"),"total_borrow_usd":st.get("totalBorrowUsd"),
          "liquidity_available_usd":st.get("liquidityAvailableUsd"),
          "actual_available_liquidity_usd":st.get("actualAvailableLiquidityUsd"),
          "max_ltv":st.get("maxLTV"),"liquidation_ltv":st.get("liqLTV"),
          "borrow_factor":st.get("borrowFactor"),"borrow_limit":st.get("borrowLimit"),
          "deposit_limit":st.get("depositLimit"),"utilization_limit_block_borrowing_above_pct":st.get("utilizationLimitBlockBorrowingAbovePct"),
          "proof_of_reserves_verified":(st.get("proofOfReserves") or {}).get("verified"),
          "price_chain_count":len(price_chain),"twap_chain_count":len(twap_chain),
          "oracle_json":json.dumps(oracle,separators=(",",":")),"raw_json":json.dumps(st,separators=(",",":"))})
    market_totals=[]
    for market,meta in (metadata or {}).items():
        rows=[r for r in reserve_rows if r["market"]==market]
        def sm(k):
            vals=[Decimal(str(r[k])) for r in rows if r.get(k) not in (None,"")]
            return str(sum(vals,Decimal("0"))) if vals else None
        market_totals.append({"market":market,"name":meta.get("name"),"description":meta.get("description"),
          "is_curated":meta.get("isCurated"),"reserve_count":len(meta.get("reserves") or []),
          "reserve_stats_count":len(rows),"supply_usd_sum":sm("total_supply_usd"),
          "borrow_usd_sum":sm("total_borrow_usd"),"raw_liquidity_usd_sum":sm("liquidity_available_usd"),
          "cap_aware_borrowable_usd_sum":sm("actual_available_liquidity_usd")})

    pair_rows=[]; multiply_rows=[]
    def market_debt_usd(m):
        keys=(metadata or {}).get(m.get("lendingMarket"),{}).get("reserves") or []
        return sum((Decimal(str((stats or {}).get(k,{}).get("totalBorrowUsd") or "0")) for k in keys),Decimal("0"))
    def market_cap_liquidity_usd(m):
        keys=(metadata or {}).get(m.get("lendingMarket"),{}).get("reserves") or []
        return sum((Decimal(str((stats or {}).get(k,{}).get("actualAvailableLiquidityUsd") or "0")) for k in keys),Decimal("0"))
    # Pair-rule enrichment prioritizes economically material markets, not alphabetical names.
    sample=sorted(markets,key=lambda m:(-market_debt_usd(m),-market_cap_liquidity_usd(m),0 if m.get("isPrimary") else 1,m.get("name","")))[:max(0,a.pair_sample)]
    for m in sample:
        market=m["lendingMarket"]
        body,errs=get_json(s,"/markets/collateral-reserves",{"market":market})
        failures.extend([{"source":"collateral_pairs","market":market,"error":json.dumps(e)} for e in errs])
        if body is not None:
            rows=body.get("collateralReserves",[]) if isinstance(body,dict) else []
            for x in rows:
                pair_rows.append({"market":market,"market_name":m.get("name"),"collateral_reserve":x.get("collateralReserve"),
                  "collateral_mint":x.get("collateralMint"),"borrow_reserves":";".join(x.get("borrowReserves") or []),
                  "borrow_reserve_terms_json":json.dumps(x.get("borrowReserveTerms"),separators=(",",":")),
                  "collateral_category":x.get("collateralCategory"),"debt_category":x.get("debtCategory"),
                  "size_usd":x.get("sizeUsd"),"raw_json":json.dumps(x,separators=(",",":"))})
        body,errs=get_json(s,"/markets/multiply-pairs",{"market":market})
        failures.extend([{"source":"multiply_pairs","market":market,"error":json.dumps(e)} for e in errs])
        if body is not None:
            for x in (body.get("multiplyPairs",[]) if isinstance(body,dict) else []):
                multiply_rows.append({"market":market,"collateral_reserve":x.get("collateralReserve"),
                  "borrow_reserve":x.get("borrowReserve"),"max_ltv":x.get("maxLtv"),
                  "liquidation_ltv":x.get("liquidationLtv"),"max_leverage":x.get("maxLeverage"),
                  "raw_json":json.dumps(x,separators=(",",":"))})
        time.sleep(0.15)

    # Independently check all reserve account owners in bounded getMultipleAccounts batches.
    reserve_keys=sorted(reserve_to_market.keys()); reserve_owner_rows=[]
    for i in range(0,len(reserve_keys),100):
        batch=reserve_keys[i:i+100]
        endpoint,slot,values,errs=rpc_multiple(s,batch)
        for e in errs: failures.append({"source":"reserve_rpc","error":json.dumps(e)})
        for j,key in enumerate(batch):
            v=values[j] if j<len(values) else None
            owner=v.get("owner") if v else None
            reserve_owner_rows.append({"reserve":key,"market":reserve_to_market.get(key),"rpc":endpoint,
              "slot":slot,"account_found":v is not None,"owner":owner,"expected_owner":PROGRAM_ID,
              "owner_match":(owner==PROGRAM_ID) if v else None,"data_space":v.get("space") if v else None})
        time.sleep(0.15)

    def write_csv(name,rows):
        if not rows:return
        with (out/name).open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    write_csv("kamino_reserve_full_stats.csv",reserve_rows)
    write_csv("kamino_oracle_chains.csv",oracle_rows)
    write_csv("kamino_market_aggregates.csv",market_totals)
    write_csv("kamino_collateral_borrow_pairs_sample.csv",pair_rows)
    write_csv("kamino_multiply_pairs_sample.csv",multiply_rows)
    write_csv("kamino_reserve_owner_verification.csv",reserve_owner_rows)

    db=Path(a.db); db.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS kamino_reserve_full_stats(
      reserve TEXT PRIMARY KEY,market TEXT,token TEXT,total_supply_usd TEXT,total_borrow_usd TEXT,
      liquidity_available_usd TEXT,actual_available_liquidity_usd TEXT,max_ltv TEXT,liquidation_ltv TEXT,
      borrow_factor TEXT,status TEXT,oracle_json TEXT,raw_json TEXT,retrieved_at TEXT);
    CREATE TABLE IF NOT EXISTS kamino_oracle_chains(
      reserve TEXT,chain_kind TEXT,chain_index INTEGER,name TEXT,oracle_type TEXT,provider TEXT,
      price_id INTEGER,nested_type TEXT,nested_providers TEXT,retrieved_at TEXT,
      PRIMARY KEY(reserve,chain_kind,chain_index));
    CREATE TABLE IF NOT EXISTS kamino_reserve_owner_verification(
      reserve TEXT PRIMARY KEY,market TEXT,slot INTEGER,owner TEXT,expected_owner TEXT,
      account_found INTEGER,owner_match INTEGER,rpc TEXT,data_space INTEGER,retrieved_at TEXT);
    """)
    for x in reserve_rows:
        con.execute("""INSERT INTO kamino_reserve_full_stats VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(reserve) DO UPDATE SET market=excluded.market,token=excluded.token,
          total_supply_usd=excluded.total_supply_usd,total_borrow_usd=excluded.total_borrow_usd,
          liquidity_available_usd=excluded.liquidity_available_usd,
          actual_available_liquidity_usd=excluded.actual_available_liquidity_usd,
          max_ltv=excluded.max_ltv,liquidation_ltv=excluded.liquidation_ltv,borrow_factor=excluded.borrow_factor,
          status=excluded.status,oracle_json=excluded.oracle_json,raw_json=excluded.raw_json,retrieved_at=excluded.retrieved_at""",
          (x["reserve"],x["market"],x["token"],x["total_supply_usd"],x["total_borrow_usd"],x["liquidity_available_usd"],
           x["actual_available_liquidity_usd"],x["max_ltv"],x["liquidation_ltv"],x["borrow_factor"],x["status"],x["oracle_json"],x["raw_json"],now()))
    for x in oracle_rows:
        con.execute("""INSERT INTO kamino_oracle_chains VALUES(?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(reserve,chain_kind,chain_index) DO UPDATE SET name=excluded.name,oracle_type=excluded.oracle_type,
          provider=excluded.provider,price_id=excluded.price_id,nested_type=excluded.nested_type,
          nested_providers=excluded.nested_providers,retrieved_at=excluded.retrieved_at""",
          (x["reserve"],x["chain_kind"],x["chain_index"],x["name"],x["oracle_type"],x["provider"],
           x["price_id"],x["nested_type"],x["nested_providers"],now()))
    for x in reserve_owner_rows:
        con.execute("""INSERT INTO kamino_reserve_owner_verification VALUES(?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(reserve) DO UPDATE SET market=excluded.market,slot=excluded.slot,owner=excluded.owner,
          expected_owner=excluded.expected_owner,account_found=excluded.account_found,owner_match=excluded.owner_match,
          rpc=excluded.rpc,data_space=excluded.data_space,retrieved_at=excluded.retrieved_at""",
          (x["reserve"],x["market"],x["slot"],x["owner"],x["expected_owner"],x["account_found"],x["owner_match"],x["rpc"],x["data_space"],now()))
    con.commit(); con.close()

    completed=now()
    report={"started_at":started,"completed_at":completed,"market_count":len(markets),
      "metadata_market_count":len(metadata or {}),"reserve_stats_count":len(reserve_rows),
      "reserve_accounts_checked":len(reserve_owner_rows),"reserve_owner_matches":sum(x["owner_match"] is True for x in reserve_owner_rows),
      "reserve_owner_mismatches":sum(x["owner_match"] is False for x in reserve_owner_rows),
      "reserve_owner_missing":sum(x["account_found"] is False for x in reserve_owner_rows),
      "price_oracle_chain_rows":sum(x["chain_kind"]=="price" for x in oracle_rows),
      "twap_oracle_chain_rows":sum(x["chain_kind"]=="twap" for x in oracle_rows),
      "oracle_provider_counts":[{"chain_kind":k[0],"provider":k[1],"oracle_type":k[2],"count":v} for k,v in provider_counts.items()],
      "collateral_pair_rows_sample":len(pair_rows),"multiply_pair_rows_sample":len(multiply_rows),
      "market_aggregates":market_totals,"failures":failures,
      "liquidity_note":"actual_available_liquidity_usd is Kamino's documented cap-aware max liquidity for borrowing; it does not include obligation-specific collateral or LTV constraints.",
      "oracle_note":"Scope priceChain and twapChain are documented provider/type compositions, not yet independent verification of every underlying feed account. Raw stats and account-data snapshots are retained.",
      "verification_note":"All reserve account owners are checked via public Solana RPC. Account layout decoding and direct oracle-account linkage remain a separate step.",
      "references":["https://api.kamino.finance/openapi/json?openapi=3.0.0","https://api.kamino.finance/documentation/","https://github.com/Kamino-Finance/klend"]}
    (out/"kamino_full_enrichment_run.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if report["reserve_stats_count"] and report["reserve_owner_matches"] else 1

if __name__=="__main__": main()
