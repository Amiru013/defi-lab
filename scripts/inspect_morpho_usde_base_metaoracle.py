#!/usr/bin/env python3
"""Read-only Base inspection of Morpho USDe/USDC MetaOracle market.

Only eth_call, eth_getCode, eth_getStorageAt, eth_getBlockByNumber and
eth_getLogs are used. No transactions are signed or submitted.
"""
import csv
import hashlib
import json
import sqlite3
import time
from datetime import datetime, timezone
from decimal import Decimal, getcontext
from pathlib import Path

import requests

getcontext().prec = 70
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "morpho"
REPORTS = ROOT / "reports"
DB = ROOT / "database" / "defi_intelligence.sqlite"
OUT.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

RPCS = [
    "https://base-rpc.publicnode.com",
    "https://1rpc.io/base",
    "https://mainnet.base.org",
]
CHAIN_ID = 8453
MORPHO = "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb"
MARKET_ID = "0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354"
EXPECTED_ORACLE = "0xf4b17c79492d68775e22e8dd0a2bb22854a39a47"
EXPECTED_IMPLEMENTATION = "0x846e726a1bf5fd5cbe08c179ee491b085b1cac3e"
EXPECTED_PRIMARY = "0xf243538bc89634b0abb5686a5b72e21282a54695"
EXPECTED_BACKUP = "0x995aed0fa3dbe02fa1efa50f65ea57dc0b3dcf6a"
EXPECTED_USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
EXPECTED_USDE = "0x5d3a1ff2b6bab83b63cd9ad0787074081a52ef34"
MARKET_CREATED_BLOCK = 51477448
WAD = 10**18

SEL = {
    "idToMarketParams":"2c3c9157", "market":"5c60e39a", "price":"a035b1fe",
    "primaryOracle":"bd8f238e", "backupOracle":"836efd31", "currentOracle":"2289445e",
    "deviationThreshold":"d94ad837", "challengeTimelockDuration":"498e8b6e",
    "healingTimelockDuration":"d83ed440", "challengeExpiresAt":"ccc1b9cd",
    "healingExpiresAt":"f9e34447", "getDeviation":"89ab3532",
    "primaryPrice":"362a07ae", "backupPrice":"ad891006",
    "isPrimary":"3682152b", "isBackup":"03c01e68", "isChallenged":"9df4d0fe",
    "isHealing":"f8f8b5f0", "isDeviant":"de1a6975",
    "canAcceptChallenge":"1fc08644", "canAcceptHealing":"7ad6d6d5",
    "hasChallengeExpired":"2f0a577b", "hasHealingExpired":"c2ee5df9",
    "BASE_VAULT":"eaa2d7b4", "BASE_VAULT_CONVERSION_SAMPLE":"054f7ac0",
    "QUOTE_VAULT":"2e6f20a6", "QUOTE_VAULT_CONVERSION_SAMPLE":"461739d2",
    "BASE_FEED_1":"f50a4718", "BASE_FEED_2":"dc53858c",
    "QUOTE_FEED_1":"56095e11", "QUOTE_FEED_2":"acfbd39e",
    "SCALE_FACTOR":"ce4b5bbe", "decimals":"313ce567",
    "latestRoundData":"feaf968c", "description":"7284e416",
}

EVENTS = {
    "ChallengeStarted":"0xa895da4b794aeba8d8082db237265459db7b7ffdb5aa7c2332a7c5eafbfae735",
    "ChallengeAccepted":"0x235d3c92abef402ad8969f43056a1212760efee2e4357b1e165a93aed19329e3",
    "ChallengeRevoked":"0x50b374cefefbe966ce88eecb3ec50723325b080e27f17d311661c9c079095788",
    "HealingStarted":"0xb36d2484c6d35cccf36d46eafe82aa81628f80b9c4e6d1828f5837236a0641bd",
    "HealingAccepted":"0x184591035d84fab784c414962589ca8bf109c62ce76e7b318ca83c16c7c63b64",
    "HealingRevoked":"0xf5decdb337f3f69eb4a1610788fd6d8325897945c0f070fef7218c25b84ea908",
}
failures=[]
rpc_url=None
rpc_id=0
BLOCK_TAG="latest"
BLOCK_TIMESTAMP=int(time.time())

def rpc(method,params):
    global rpc_url,rpc_id
    candidates=([rpc_url] if rpc_url else [])+[u for u in RPCS if u!=rpc_url]
    last=None
    for url in candidates:
        try:
            rpc_id+=1
            r=requests.post(url,json={"jsonrpc":"2.0","id":rpc_id,"method":method,"params":params},timeout=25)
            r.raise_for_status()
            body=r.json()
            if "error" in body: raise RuntimeError(str(body["error"]))
            rpc_url=url
            return body["result"]
        except Exception as e:
            last=f"{url}: {type(e).__name__}: {e}"
    raise RuntimeError(last or f"RPC failure: {method}")

def call(addr,selector,args=""):
    return rpc("eth_call",[{"to":addr,"data":"0x"+SEL[selector]+args},BLOCK_TAG])

def uint(addr,name):
    return int(call(addr,name)[2:66],16)

def address(addr,name):
    return "0x"+call(addr,name)[-40:]

def word(v):
    return f"{int(v):064x}"

def words(raw):
    h=raw[2:] if raw.startswith("0x") else raw
    return [int(h[i:i+64],16) for i in range(0,len(h),64) if len(h[i:i+64])==64]

def code_info(addr):
    raw=rpc("eth_getCode",[addr,BLOCK_TAG])
    b=bytes.fromhex(raw[2:]) if raw and raw!="0x" else b""
    result={"address":addr,"code_bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),"has_code":bool(b)}
    if len(b)==45 and b[:10].hex()=="363d3d373d3d3d363d73" and b[-15:].hex()=="5af43d82803e903d91602b57fd5bf3":
        result["eip1167_implementation"]="0x"+b[10:30].hex()
    return result

def feed_info(addr):
    if not addr or int(addr,16)==0: return None
    r={"address":addr}
    try:
        r["decimals"]=uint(addr,"decimals")
    except Exception as e: r["decimals_error"]=str(e)
    try:
        raw=call(addr,"latestRoundData")
        w=words(raw)
        if len(w)>=5:
            answer=w[1] if w[1]<2**255 else w[1]-2**256
            r.update({"round_id":str(w[0]),"answer_raw":str(answer),"started_at":w[2],
                      "updated_at":w[3],"answered_in_round":str(w[4]),
                      "age_seconds":max(0,BLOCK_TIMESTAMP-w[3]) if w[3] else None,
                      "round_complete":w[4]>=w[0],"answer_positive":answer>0})
    except Exception as e: r["latest_round_data_error"]=str(e)
    try: r.update(code_info(addr))
    except Exception as e: r["code_error"]=str(e)
    return r

def inspect_oracle_components(addr):
    out={"address":addr}
    try: out["code"]=code_info(addr)
    except Exception as e: out["code_error"]=str(e)
    try: out["price_raw"]=str(uint(addr,"price"))
    except Exception as e: out["price_error"]=str(e)
    for name in ("BASE_VAULT","QUOTE_VAULT","BASE_FEED_1","BASE_FEED_2","QUOTE_FEED_1","QUOTE_FEED_2"):
        try:
            a=address(addr,name)
            out[name.lower()]=a
            if name.endswith("FEED_1") or name.endswith("FEED_2"):
                out[name.lower()+"_data"]=feed_info(a)
        except Exception as e:
            out[name.lower()+"_error"]=str(e)
    for name in ("BASE_VAULT_CONVERSION_SAMPLE","QUOTE_VAULT_CONVERSION_SAMPLE","SCALE_FACTOR"):
        try: out[name.lower()]=str(uint(addr,name))
        except Exception as e: out[name.lower()+"_error"]=str(e)
    return out

def sourcify_status(addr):
    result={"address":addr}
    for match in ("full_match","partial_match"):
        url=f"https://repo.sourcify.dev/contracts/{match}/{CHAIN_ID}/{addr}/metadata.json"
        try:
            r=requests.get(url,timeout=15)
            if r.status_code==200:
                meta=r.json()
                result.update({"match":match,"compiler":meta.get("compiler",{}).get("version"),
                               "source_files":list(meta.get("sources",{}).keys())})
                return result
            result[match+"_http_status"]=r.status_code
        except Exception as e:
            result[match+"_error"]=str(e)
    return result

def morpho_api_json(url):
    response=requests.get(url,timeout=25)
    response.raise_for_status()
    return response.json()

def inspect_market_collateral_history(market_id, collateral_token, collateral_decimals, current_block_number):
    result={"market_state_history_url":
        f"https://api.morpho.org/v0/blue/markets/{CHAIN_ID}:{market_id}/state/history?lookback=one_day"}
    try:
        payload=morpho_api_json(result["market_state_history_url"])
        points=payload.get("data",[])
        if isinstance(points,dict):
            points=points.get("data",[])
        if not isinstance(points,list) or not points:
            result["history_error"]="No market state history points returned"
            return result
        latest=max(points,key=lambda x:int(x.get("timestamp",0)))
        last_indexed_block=int(payload["last_indexed_block"]) if payload.get("last_indexed_block") is not None else None
        amount=Decimal(str(latest.get("total_collateral_assets","0")))
        price_url=f"https://api.morpho.org/v0/tokens/{CHAIN_ID}:{collateral_token}/price"
        price_payload=morpho_api_json(price_url)
        price_data=price_payload.get("data") or {}
        price=Decimal(str(price_data["price"])) if price_data.get("price") is not None else None
        human=amount/(Decimal(10)**collateral_decimals)
        result.update({
            "latest_history_point":latest,
            "last_indexed_block":last_indexed_block,
            "history_index_lag_blocks":(
                current_block_number-last_indexed_block if last_indexed_block is not None else None
            ),
            "collateral_token":collateral_token,
            "collateral_token_decimals":collateral_decimals,
            "collateral_token_price_url":price_url,
            "collateral_token_price":str(price) if price is not None else None,
            "collateral_token_price_timestamp":price_data.get("timestamp"),
            "collateral_token_price_provider":price_data.get("provider"),
            "total_collateral_assets_human":str(human),
            "total_collateral_usd_estimate":str(human*price) if price is not None else None,
            "valuation_note":"Latest sampled market-history collateral amount multiplied by the current token price; not a block-atomic historical USD value. The latest history point may lag current state."
        })
    except Exception as e:
        result["api_error"]=f"{type(e).__name__}: {e}"
    return result

def main():
    global BLOCK_TAG,BLOCK_TIMESTAMP
    started=datetime.now(timezone.utc).isoformat()
    result={"started_at":started,"chain_id":None,"rpc_endpoint":None,"market_id":MARKET_ID,
      "morpho_blue":MORPHO,"expected_oracle":EXPECTED_ORACLE,"failures":failures,
      "source_history":{
        "pre_audit_commit":"b14f2c689ecb4497271c9b1d87112997feb609b5",
        "pre_audit_formula":"abs(primary-backup)*1e18/backupPrice",
        "post_audit_feedback_commit":"36385342274f71999b66c79c4475234a39ba9a01",
        "post_audit_formula":"abs(primary-backup)*1e18/average(primary,backup)",
        "note":"The source-history distinction is tested against the live getDeviation() output below; source similarity alone is not treated as bytecode proof."
      }}
    try:
        cid=int(rpc("eth_chainId",[]),16)
        result["chain_id"]=cid
        if cid!=CHAIN_ID: raise RuntimeError(f"unexpected chain id {cid}")
        block_hex=rpc("eth_blockNumber",[])
        block=rpc("eth_getBlockByNumber",[block_hex,False])
        BLOCK_TAG=block_hex
        BLOCK_TIMESTAMP=int(block["timestamp"],16)
        result.update({"block_number":int(block_hex,16),"block_timestamp":BLOCK_TIMESTAMP,
          "block_time_utc":datetime.fromtimestamp(BLOCK_TIMESTAMP,timezone.utc).isoformat(),"rpc_endpoint":rpc_url})

        p=words(call(MORPHO,"idToMarketParams",MARKET_ID[2:]))
        if len(p)<5: raise RuntimeError("idToMarketParams returned <5 words")
        params={"loan_token":"0x"+f"{p[0]:064x}"[-40:],"collateral_token":"0x"+f"{p[1]:064x}"[-40:],
          "oracle":"0x"+f"{p[2]:064x}"[-40:],"irm":"0x"+f"{p[3]:064x}"[-40:],
          "lltv_raw":str(p[4]),"lltv_pct":str(Decimal(p[4])/Decimal(WAD)*100)}
        result["market_params_onchain"]=params
        result["market_params_match_expected"]=(params["oracle"].lower()==EXPECTED_ORACLE.lower()
          and params["loan_token"].lower()==EXPECTED_USDC.lower() and params["collateral_token"].lower()==EXPECTED_USDE.lower())

        st=words(call(MORPHO,"market",MARKET_ID[2:]))
        if len(st)>=6:
            ld=uint(params["loan_token"],"decimals")
            supply,shares,borrow,borrow_shares,last_update,fee=st[:6]
            supply_h=Decimal(supply)/(Decimal(10)**ld)
            borrow_h=Decimal(borrow)/(Decimal(10)**ld)
            result["market_state_onchain"]={"total_supply_assets":str(supply_h),"total_borrow_assets":str(borrow_h),
              "available_cash":str(max(Decimal(0),supply_h-borrow_h)),
              "utilization_pct":str(borrow_h/supply_h*100 if supply_h else Decimal(0)),
              "total_supply_assets_raw":str(supply),"total_borrow_assets_raw":str(borrow),
              "total_supply_shares_raw":str(shares),"total_borrow_shares_raw":str(borrow_shares),
              "last_update":last_update,"fee_raw":str(fee),"loan_token_decimals":ld}
        else: result["market_state_error"]="market(bytes32) returned fewer than six words"

        try:
            collateral_decimals=uint(params["collateral_token"],"decimals")
            result["market_collateral_history"]=inspect_market_collateral_history(
                MARKET_ID,params["collateral_token"],collateral_decimals,int(block_hex,16)
            )
        except Exception as e:
            result["market_collateral_history"]={"error":f"{type(e).__name__}: {e}"}

        oracle=params["oracle"]
        result["oracle_code"]=code_info(oracle)
        getters=("primaryOracle","backupOracle","currentOracle")
        for name in getters:
            result[name]=address(oracle,name)
        for name in ("deviationThreshold","challengeTimelockDuration","healingTimelockDuration",
          "challengeExpiresAt","healingExpiresAt","getDeviation","price","primaryPrice","backupPrice"):
            result[name]=str(uint(oracle,name))
        for name in ("isPrimary","isBackup","isChallenged","isHealing","isDeviant","canAcceptChallenge","canAcceptHealing","hasChallengeExpired","hasHealingExpired"):
            result[name]=bool(uint(oracle,name))
        primary=int(result["primaryPrice"])
        backup=int(result["backupPrice"])
        diff=abs(primary-backup)
        result["deviation_reconstruction"]={
          "onchain_getDeviation":result["getDeviation"],
          "backup_denominator":str((diff*WAD)//backup) if backup else ("0" if primary==0 else str(2**256-1)),
          "average_denominator":str((diff*WAD)//((primary+backup)//2)) if (primary+backup)>0 else "0",
          "matches_backup_denominator":(backup>0 and int(result["getDeviation"])==(diff*WAD)//backup) or (backup==0 and primary>0 and int(result["getDeviation"])==2**256-1),
          "matches_average_denominator":((primary+backup)>0 and int(result["getDeviation"])==(diff*WAD)//((primary+backup)//2)) or (primary==0 and backup==0 and int(result["getDeviation"])==0),
          "deviation_pct":str(Decimal(result["getDeviation"])/Decimal(WAD)*100),
          "threshold_pct":str(Decimal(result["deviationThreshold"])/Decimal(WAD)*100)
        }
        result["implementation"]=EXPECTED_IMPLEMENTATION
        result["implementation_code"]=code_info(EXPECTED_IMPLEMENTATION)
        result["implementation_sourcify"]=sourcify_status(EXPECTED_IMPLEMENTATION)
        result["primary_oracle"]=inspect_oracle_components(result["primaryOracle"])
        result["backup_oracle"]=inspect_oracle_components(result["backupOracle"])
        result["primary_sourcify"]=sourcify_status(result["primaryOracle"])
        result["backup_sourcify"]=sourcify_status(result["backupOracle"])

        # Read event history for the clone only; no transaction is submitted.
        topics=list(EVENTS.values())
        event_rows=[]
        start=MARKET_CREATED_BLOCK
        end=int(block_hex,16)
        chunk=100000
        while start<=end:
            stop=min(end,start+chunk-1)
            try:
                logs=rpc("eth_getLogs",[{"address":oracle,"fromBlock":hex(start),"toBlock":hex(stop),"topics":[topics]}])
                for log in logs:
                    topic=log.get("topics",[""])[0].lower()
                    name=next((k for k,v in EVENTS.items() if v.lower()==topic),"unknown")
                    event_rows.append({"event":name,"block_number":int(log["blockNumber"],16),
                      "transaction_hash":log["transactionHash"],"log_index":int(log["logIndex"],16),
                      "topics":log.get("topics"),"data":log.get("data")})
            except Exception as e:
                failures.append({"component":"event_logs","from_block":start,"to_block":stop,"error":str(e)})
            start=stop+1
        result["event_history"]={"from_block":MARKET_CREATED_BLOCK,"to_block":end,"events":event_rows,
          "challenge_or_healing_event_count":len(event_rows)}

        result["source_assessment"]={
          "clone_expected_implementation_matches_eip1167":result["oracle_code"].get("eip1167_implementation","").lower()==EXPECTED_IMPLEMENTATION.lower(),
          "pre_audit_vs_post_audit_formula_resolved_by_live_getDeviation":result["deviation_reconstruction"]["matches_backup_denominator"] != result["deviation_reconstruction"]["matches_average_denominator"],
          "primary_backup_denomination_warning":"The live backup getter graph identifies a USDe/USD feed and no USDC/USD feed; the primary is fixed at 1.0. Both installed legs therefore omit the USDC/USD denominator.",
          "no_state_changes":"All operations are read-only."
        }
        result["completed_at"]=datetime.now(timezone.utc).isoformat()
        result["status"]="completed_with_warnings" if failures else "completed"
    except Exception as e:
        failures.append({"component":"fatal","error":f"{type(e).__name__}: {e}"})
        result["completed_at"]=datetime.now(timezone.utc).isoformat()
        result["status"]="failed"
    result["failures"]=failures

    out_json=OUT/"usde_usdc_base_metaoracle_inspection.json"
    out_csv=OUT/"usde_usdc_base_metaoracle_inspection.csv"
    report=REPORTS/"latest_morpho_usde_usdc_base_metaoracle_inspection.json"
    for path in (out_json,report):
        path.write_text(json.dumps(result,indent=2,sort_keys=True),encoding="utf-8")
    flat={"status":result.get("status"),"block_number":result.get("block_number"),
      "market_id":MARKET_ID,"oracle":result.get("market_params_onchain",{}).get("oracle"),
      "lltv_pct":result.get("market_params_onchain",{}).get("lltv_pct"),
      "borrow_usd":result.get("market_state_onchain",{}).get("total_borrow_assets"),
      "cash_usd":result.get("market_state_onchain",{}).get("available_cash"),
      "collateral_assets":result.get("market_collateral_history",{}).get("total_collateral_assets_human"),
      "collateral_usd_estimate":result.get("market_collateral_history",{}).get("total_collateral_usd_estimate"),
      "collateral_history_timestamp":result.get("market_collateral_history",{}).get("latest_history_point",{}).get("timestamp"),
      "collateral_history_index_lag_blocks":result.get("market_collateral_history",{}).get("history_index_lag_blocks"),
      "primary":result.get("primaryOracle"),"backup":result.get("backupOracle"),
      "current":result.get("currentOracle"),"primary_price":result.get("primaryPrice"),
      "backup_price":result.get("backupPrice"),"price":result.get("price"),
      "deviation":result.get("getDeviation"),"matches_backup":result.get("deviation_reconstruction",{}).get("matches_backup_denominator"),
      "matches_average":result.get("deviation_reconstruction",{}).get("matches_average_denominator")}
    with out_csv.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(flat));w.writeheader();w.writerow(flat)
    if DB.exists():
        con=sqlite3.connect(DB)
        con.execute("""CREATE TABLE IF NOT EXISTS morpho_metaoracle_inspections(
          market_id TEXT PRIMARY KEY,chain_id INTEGER,oracle_address TEXT,block_number INTEGER,
          status TEXT,inspected_at TEXT,report_json TEXT)""")
        con.execute("""INSERT INTO morpho_metaoracle_inspections VALUES(?,?,?,?,?,?,?)
          ON CONFLICT(market_id) DO UPDATE SET chain_id=excluded.chain_id,oracle_address=excluded.oracle_address,
          block_number=excluded.block_number,status=excluded.status,inspected_at=excluded.inspected_at,
          report_json=excluded.report_json""",
          (MARKET_ID,CHAIN_ID,oracle,result.get("block_number"),result.get("status"),
           result.get("completed_at"),json.dumps(result,sort_keys=True)))
        con.commit();con.close()
    print(json.dumps({"status":result.get("status"),"block":result.get("block_number"),
      "market":result.get("market_params_onchain"),"market_state":result.get("market_state_onchain"),
      "oracle_state":{k:result.get(k) for k in ["primaryOracle","backupOracle","currentOracle","deviationThreshold",
        "challengeTimelockDuration","healingTimelockDuration","getDeviation","price","primaryPrice","backupPrice",
        "isPrimary","isBackup","isChallenged","isHealing","isDeviant"]},
      "deviation_reconstruction":result.get("deviation_reconstruction"),
      "market_collateral_history":result.get("market_collateral_history"),
      "primary":result.get("primary_oracle"),"backup":result.get("backup_oracle"),
      "event_history":result.get("event_history"),"failures":failures},indent=2))

if __name__=="__main__":
    main()
