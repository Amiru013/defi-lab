#!/usr/bin/env python3
"""Read-only RPC verification of Aave V3 Pool deployments and reserve lists."""
from __future__ import annotations
import argparse, csv, json, sqlite3, time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import requests

RPCS={
  1:["https://ethereum-rpc.publicnode.com","https://eth.llamarpc.com"],
  42161:["https://arbitrum-one-rpc.publicnode.com","https://arb1.arbitrum.io/rpc"],
  8453:["https://base-rpc.publicnode.com","https://mainnet.base.org"],
  10:["https://optimism-rpc.publicnode.com","https://mainnet.optimism.io"],
  56:["https://bsc-rpc.publicnode.com","https://bsc-dataseed.binance.org"],
  137:["https://polygon-bor-rpc.publicnode.com","https://polygon-rpc.com"],
}
SELECTOR="0xd1946dbc" # getReservesList(), selector cross-checked against published Aave V3 ABI bindings.
HEADERS={"User-Agent":"defi-lab-readonly-research/1.0","Content-Type":"application/json"}

def now(): return datetime.now(timezone.utc).isoformat()

def rpc(session,url,method,params):
    r=session.post(url,headers=HEADERS,json={"jsonrpc":"2.0","id":1,"method":method,"params":params},timeout=(10,35))
    r.raise_for_status(); b=r.json()
    if b.get("error"): raise ValueError(json.dumps(b["error"]))
    return b.get("result")

def decode_address_array(data):
    if not isinstance(data,str) or not data.startswith("0x"): raise ValueError("invalid eth_call hex result")
    h=data[2:]
    if len(h)<128: raise ValueError("return data too short for dynamic address array")
    offset=int(h[:64],16)
    if offset*2+64>len(h): raise ValueError("dynamic array offset out of bounds")
    n=int(h[offset*2:offset*2+64],16)
    start=offset*2+64
    if start+n*64>len(h): raise ValueError("dynamic array payload truncated")
    return ["0x"+h[start+i*64+24:start+(i+1)*64].lower() for i in range(n)]

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--market-csv",default="artifacts/aave/aave_v3_markets.csv")
    ap.add_argument("--reserve-csv",default="artifacts/aave/aave_v3_reserves.csv")
    ap.add_argument("--db",default="database/defi_intelligence.sqlite")
    ap.add_argument("--out-dir",default="artifacts/aave")
    a=ap.parse_args(); started=now()
    out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    with open(a.market_csv,encoding="utf-8",newline="") as f: markets=list(csv.DictReader(f))
    api_reserves=defaultdict(set)
    try:
        with open(a.reserve_csv,encoding="utf-8",newline="") as f:
            for r in csv.DictReader(f):
                if r.get("token_address"): api_reserves[(int(r["chain_id"]),r["market_address"].lower())].add(r["token_address"].lower())
    except FileNotFoundError: pass
    session=requests.Session(); results=[]; reserve_rows=[]; failures=[]
    for m in markets:
        cid=int(m["chain_id"]); addr=m["market_address"]; rpc_errors=[]; verified=False
        for endpoint in RPCS.get(cid,[]):
            try:
                block=rpc(session,endpoint,"eth_blockNumber",[])
                code=rpc(session,endpoint,"eth_getCode",[addr,"latest"])
                if not code or code=="0x": raise ValueError("Pool address has no runtime code")
                raw=rpc(session,endpoint,"eth_call",[{"to":addr,"data":SELECTOR},"latest"])
                reserves=decode_address_array(raw)
                expected=api_reserves.get((cid,addr.lower()),set())
                observed=set(reserves)
                matches=expected & observed
                api_only=sorted(expected-observed); chain_only=sorted(observed-expected)
                rec={"chain_id":cid,"chain_name":m.get("chain_name"),"market_name":m.get("market_name"),
                  "market_address":addr,"rpc":endpoint,"block_number":int(block,16),
                  "code_present":True,"reserve_count_onchain":len(reserves),"reserve_count_api":len(expected),
                  "reserve_matches":len(matches),"api_only_count":len(api_only),"chain_only_count":len(chain_only),
                  "api_only_addresses":";".join(api_only),"chain_only_addresses":";".join(chain_only),
                  "verification_status":"POOL_AND_RESERVE_LIST_MATCH" if not api_only and not chain_only and expected else "POOL_CODE_PRESENT_RESERVE_LIST_MISMATCH_OR_EMPTY",
                  "retrieved_at":now(),"error":""}
                results.append(rec); verified=True
                for token in reserves:
                    reserve_rows.append({"chain_id":cid,"market_address":addr,"token_address":token,
                      "in_aavekit_reserve_set":token in expected,"block_number":rec["block_number"],"rpc":endpoint})
                break
            except Exception as e:
                rpc_errors.append({"rpc":endpoint,"error":str(e),"time":now()})
        if not verified:
            results.append({"chain_id":cid,"chain_name":m.get("chain_name"),"market_name":m.get("market_name"),
              "market_address":addr,"rpc":None,"block_number":None,"code_present":None,
              "reserve_count_onchain":None,"reserve_count_api":len(api_reserves.get((cid,addr.lower()),set())),
              "reserve_matches":None,"api_only_count":None,"chain_only_count":None,
              "api_only_addresses":"","chain_only_addresses":"","verification_status":"RPC_VERIFICATION_FAILED",
              "retrieved_at":now(),"error":json.dumps(rpc_errors)})
            failures.append({"chain_id":cid,"market_address":addr,"errors":rpc_errors})
        time.sleep(0.1)
    cols=list(results[0].keys()) if results else ["chain_id","market_address","verification_status"]
    with (out/"aave_onchain_pool_verification.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows(results)
    with (out/"aave_onchain_reserve_verification.csv").open("w",newline="",encoding="utf-8") as f:
        cols2=["chain_id","market_address","token_address","in_aavekit_reserve_set","block_number","rpc"]
        w=csv.DictWriter(f,fieldnames=cols2); w.writeheader(); w.writerows(reserve_rows)
    db=Path(a.db); db.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(db)
    con.execute("""CREATE TABLE IF NOT EXISTS aave_v3_onchain_verification(
      chain_id INTEGER,market_address TEXT,block_number INTEGER,rpc TEXT,code_present INTEGER,
      reserve_count_onchain INTEGER,reserve_count_api INTEGER,reserve_matches INTEGER,
      api_only_count INTEGER,chain_only_count INTEGER,verification_status TEXT,retrieved_at TEXT,error TEXT,
      PRIMARY KEY(chain_id,market_address))""")
    for x in results:
        con.execute("""INSERT INTO aave_v3_onchain_verification VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(chain_id,market_address) DO UPDATE SET block_number=excluded.block_number,
          rpc=excluded.rpc,code_present=excluded.code_present,reserve_count_onchain=excluded.reserve_count_onchain,
          reserve_count_api=excluded.reserve_count_api,reserve_matches=excluded.reserve_matches,
          api_only_count=excluded.api_only_count,chain_only_count=excluded.chain_only_count,
          verification_status=excluded.verification_status,retrieved_at=excluded.retrieved_at,error=excluded.error""",
          (x["chain_id"],x["market_address"],x["block_number"],x["rpc"],x["code_present"],x["reserve_count_onchain"],
           x["reserve_count_api"],x["reserve_matches"],x["api_only_count"],x["chain_only_count"],x["verification_status"],x["retrieved_at"],x["error"]))
    con.commit(); con.close()
    completed=now()
    report={"started_at":started,"completed_at":completed,"markets_checked":len(markets),
      "pool_and_reserve_list_match":sum(x["verification_status"]=="POOL_AND_RESERVE_LIST_MATCH" for x in results),
      "pool_code_present_but_mismatch_or_empty":sum(x["verification_status"]=="POOL_CODE_PRESENT_RESERVE_LIST_MISMATCH_OR_EMPTY" for x in results),
      "rpc_verification_failed":sum(x["verification_status"]=="RPC_VERIFICATION_FAILED" for x in results),
      "failures":failures,"method":"eth_getCode + eth_call getReservesList() at latest; compare reserve addresses with AaveKit snapshot.",
      "verification_limit":"This verifies Pool deployment and reserve-list consistency only. It does not yet verify PoolAddressesProvider, oracle getter, individual reserve configuration, or oracle feed freshness."}
    (out/"aave_onchain_verification_run.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if report["pool_and_reserve_list_match"] else 1

if __name__=="__main__": main()
