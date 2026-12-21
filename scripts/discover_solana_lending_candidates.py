#!/usr/bin/env python3
"""Read-only Solana lending discovery seeds: Kamino API + Save/Marginfi RPC probes.

This is a candidate-discovery pass. Program existence or a public API record is
not an independently verified lending market. No transactions are submitted.
"""
from __future__ import annotations
import argparse, base64, csv, json, sqlite3, sys, time
from datetime import datetime, timezone
from pathlib import Path
import requests

KAMINO_URL="https://api.kamino.finance/v2/kamino-market"
RPCS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"]
PROGRAMS={
  "Kamino KLend": {"program_id":"KLend2g3cP87fffoy8q1mQqGKjrxjC8boSyAYavgmjD","known_market":"7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF"},
  "Save (Solend)": {"program_id":"So1endDq2YkqhipRh3WViPa8hdiSpxWy6z3Z6tMCpAo","known_market":"4UpD2fh7xH3VP9QQaXtsS1YY3bxzWhtfpks7FatyKvdY",
    "known_reserves":["8PbodeaosQP19SjYFx855UMqWxH2HynZLdBXmsrbac36","BgxfHJDzm44T7XG68MYKx7YisTjZu73tVovyZSjJMpmw","3PArRsZQ6SLkr1WERZWyC6AqsajtALMq4C66ZMYz4dKQ","GYzjMCXTDue12eUGKKWAqtF5jcBYNmewr6Db6LaguEaX","5suXmvdbKQ98VonxGCXqViuWRu8k4zgZRxndYKsH2fJg","8K9WC8xoh2rtQNY7iEGXtPvfbDCi563SdWhCAhuMP2xE","2dC4V23zJxuv521iYQj8c471jrxYLNQFaGS6YPwtTHMd","9n2exoMQwMTzfw6NFoFFujxYPndWVLtKREJePssrKb36","Hthrt4Lab21Yz1Dx9Q4sFW4WVihdBUTtWRQBjPsYHCor","5Sb6wDpweg6mtYksPJ2pfGbSyikrhR8Ut8GszcULQ83A","CCpirWrgNuBVLdkP2haxLTbD6XqEgaYuVXixbbpxUB6","CPDiKagfozERtJ33p7HHhEfJERjvfk1VAjMXAFLrvrKP","CviGNzD2C9ZCMmjDt5DKCce5cLV4Emrcm3NFvwudBFKA","DUExYJG5sc1SQdMMdq6LdUYW9ULXbo2fFFTbedywgjNN","5sjkv6HD8wycocJ4tC4U36HHbvgcXYqcyiPRUkncnwWs","Ab48bKsiEzdm481mGaNVmv9m9DmXsWWxcYHM588M59Yd","8bDyV3N7ctLKoaSVqUoEwUzw6msS2F65yyNPgAVUisKm","9mZsd1b9cN7JyqJvkbqhVuTfg8PAuKjuhPxpcsVNjYoC","6ve8XyELbecPdbzSTsyhYKiWr7wg3JpjfxE1cqoN9qhN"],
    "market_owner":"5pHk2TmnqQzRF9L6egy5FfiyBgS7G9cMZ5RFaJAvghzw","vault":"DdZR6zRFiUt4S5mg7AV1uKB2z1f1WzcNYCaTEEWPAuby"},
  "Project 0 / marginfi v2": {"program_id":"MFv2hWf31Z9kbCa1snEPYctwafyhdvnV7FZnsebVacA","known_market":None,"known_group":"4qp6Fx6tnZkY5Wropq9wUYgtFxXKwE6viZxFHg3rdAG8"},
  "Drift / Velocity cross-margin": {"program_id":"dRiftyHA39MWEi3m9aunc5MzRF1JYuBsbn6VPcn33UH","known_market":None},
  "Jupiter Lend Earn": {"program_id":"jup3YeL8QhtSx1e253b2FDvsMNC87fDrgQZivbrndc9","known_market":None},
  "Jupiter Lend Liquidity": {"program_id":"jupeiUmn818Jg1ekPURTpr4mFo29p46vygyykFJ3wZC","known_market":None},
  "Jupiter Lend Vaults": {"program_id":"jupr81YtYssSyPt8jbnGuiWon5f6x9TcDEFxYe3Bdzi","known_market":None},
  "Jupiter Lend Oracle": {"program_id":"jupnw4B6Eqs7ft6rxpzYLJZYSnrpRgPcr589n5Kv4oc","known_market":None},
  "Jupiter Lend Flashloan": {"program_id":"jupgfSgfuAXv4B6R2Uxu85Z1qdzgju79s6MfZekN6XS","known_market":None},
  "Jupiter Lend DEX": {"program_id":"jupZ4m2GqUCJ5iueMfzQf8khFfH31d4XAQt3RzCT9Vd","known_market":None},
  "Jupiter Lend Reward Rate Model": {"program_id":"jup7TthsMgcR9Y3L277b8Eo9uboVSmu1utkuXHNUKar","known_market":None},
  "Loopscale lending": {"program_id":"1oopBoJG58DgkUVKkEzKgyG9dvRmpgeEm1AVjoHkF78","known_market":None},
  "Loopscale BEAM oracle": {"program_id":"beamVVkNmKeXcuZ6zLpC9eM5YgVyAn4Z9xdPrz3gCW2","known_market":None},
  "Jet Protocol legacy": {"program_id":"JPv1rCqrhagNNmJVM5J1he7msQ5ybtvE1nNuHpDHMNU","known_market":None},
}
HEADERS={"User-Agent":"defi-lab-readonly-research/1.0","Accept":"application/json","Content-Type":"application/json"}
B58="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
UPGRADEABLE_LOADER="BPFLoaderUpgradeab1e11111111111111111111111"

def now(): return datetime.now(timezone.utc).isoformat()
def b58encode(raw):
    n=int.from_bytes(raw,"big"); out=""
    while n:
        n,rem=divmod(n,58); out=B58[rem]+out
    zeros=len(raw)-len(raw.lstrip(b"\x00"))
    return "1"*zeros+(out or ("" if zeros else "1"))

def get_json(session,url,params=None):
    errors=[]
    for attempt in range(1,4):
        try:
            r=session.get(url,params=params,headers=HEADERS,timeout=(10,45))
            r.raise_for_status()
            return r.json(),errors
        except Exception as e:
            errors.append({"attempt":attempt,"url":url,"status":getattr(getattr(e,"response",None),"status_code",None),"error":str(e),"time":now()})
            if attempt<3: time.sleep(2**(attempt-1))
    return None,errors

def rpc_probe(session, address):
    errors=[]
    for endpoint in RPCS:
        try:
            payload={"jsonrpc":"2.0","id":1,"method":"getAccountInfo","params":[address,{"encoding":"base64","commitment":"finalized"}]}
            r=session.post(endpoint,headers=HEADERS,json=payload,timeout=(10,35))
            r.raise_for_status(); body=r.json()
            if body.get("error"): raise ValueError(json.dumps(body["error"]))
            value=(body.get("result") or {}).get("value")
            return {"address":address,"rpc":endpoint,"status":"account_found" if value else "account_not_found",
              "slot":(body.get("result") or {}).get("context",{}).get("slot"),
              "owner":value.get("owner") if value else None,"executable":value.get("executable") if value else None,
              "lamports":value.get("lamports") if value else None,
              "data_length":len(base64.b64decode(value.get("data",[None])[0])) if value and value.get("data") else None,
              "retrieved_at":now(),"raw_json":json.dumps(body,separators=(",",":"))},errors
        except Exception as e:
            errors.append({"rpc":endpoint,"address":address,"time":now(),"error":str(e)})
    return {"address":address,"status":"rpc_unavailable","retrieved_at":now()},errors

def extract_rows(body):
    if isinstance(body,list): return body
    if isinstance(body,dict):
        for k in ("markets","data","items","results"):
            if isinstance(body.get(k),list): return body[k]
        if isinstance(body.get("data"),dict):
            for k in ("markets","items","results"):
                if isinstance(body["data"].get(k),list): return body["data"][k]
    return None

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--db",default="database/defi_intelligence.sqlite")
    ap.add_argument("--out-dir",default="artifacts/solana")
    a=ap.parse_args(); started=now()
    run_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    db=Path(a.db); db.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(db)
    con.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS solana_discovery_runs(
      run_id TEXT PRIMARY KEY,started_at TEXT,completed_at TEXT,kamino_status TEXT,
      kamino_record_count INTEGER,kamino_keyed_count INTEGER,program_probe_count INTEGER,failures_json TEXT);
    CREATE TABLE IF NOT EXISTS solana_kamino_markets(
      market_key TEXT PRIMARY KEY,market_index INTEGER,source_url TEXT,retrieved_at TEXT,raw_json TEXT);
    CREATE TABLE IF NOT EXISTS solana_program_probes(
      label TEXT,address TEXT,probe_type TEXT,rpc TEXT,status TEXT,slot INTEGER,
      owner TEXT,executable INTEGER,lamports INTEGER,data_length INTEGER,retrieved_at TEXT,raw_json TEXT,
      PRIMARY KEY(label,address,probe_type));
    CREATE TABLE IF NOT EXISTS solana_program_upgrade_controls(
      label TEXT,program_id TEXT,programdata_address TEXT,deployment_slot INTEGER,
      upgrade_authority TEXT,immutable INTEGER,programdata_owner TEXT,programdata_slot INTEGER,
      retrieved_at TEXT,raw_json TEXT,PRIMARY KEY(label,program_id));
    CREATE TABLE IF NOT EXISTS solana_discovery_failures(
      run_id TEXT,source TEXT,occurred_at TEXT,error TEXT);
    """)
    session=requests.Session(); failures=[]; records=[]; keyed=0
    body,errs=get_json(session,KAMINO_URL,{"env":"mainnet-beta"})
    failures.extend([{"source":"kamino","error":json.dumps(e)} for e in errs])
    kamino_status="failed"
    if body is not None:
        rows=extract_rows(body)
        if rows is not None:
            kamino_status="success"; records=[x for x in rows if isinstance(x,dict)]
            for i,item in enumerate(records):
                key=next((str(item.get(k)) for k in ("pubkey","marketPubkey","address","lendingMarket") if item.get(k)),None)
                if key: keyed+=1
                con.execute("""INSERT INTO solana_kamino_markets VALUES(?,?,?,?,?)
                  ON CONFLICT(market_key) DO UPDATE SET market_index=excluded.market_index,
                  source_url=excluded.source_url,retrieved_at=excluded.retrieved_at,raw_json=excluded.raw_json""",
                  (key or f"unkeyed:{run_id}:{i}",i,KAMINO_URL,now(),json.dumps(item,separators=(",",":"))))
        else:
            failures.append({"source":"kamino","error":"Unexpected response shape; raw response retained"})
    (out/"kamino_markets_raw.json").write_text(json.dumps(body,indent=2),encoding="utf-8")
    probes=[]
    for label,info in PROGRAMS.items():
        for typ,address in [("program",info["program_id"]),("known_market",info.get("known_market")),("known_group",info.get("known_group")),("market_owner",info.get("market_owner")),("vault",info.get("vault"))] + [("known_reserve",x) for x in info.get("known_reserves",[])]:
            if not address: continue
            result,errs=rpc_probe(session,address); result.update({"label":label,"probe_type":typ})
            for e in errs: failures.append({"source":"solana_rpc","error":json.dumps(e)})
            if typ=="program" and result.get("status")=="account_found" and result.get("owner")==UPGRADEABLE_LOADER:
                try:
                    account=json.loads(result["raw_json"])["result"]["value"]
                    program_bytes=base64.b64decode(account["data"][0])
                    state=int.from_bytes(program_bytes[:4],"little")
                    if state==2 and len(program_bytes)>=36:
                        pd_address=b58encode(program_bytes[4:36])
                        pd_probe,pd_errs=rpc_probe(session,pd_address)
                        for e in pd_errs: failures.append({"source":"solana_rpc","error":json.dumps(e)})
                        pd_info={"programdata_address":pd_address,"deployment_slot":None,"upgrade_authority":None,
                          "immutable":None,"programdata_owner":pd_probe.get("owner"),"programdata_slot":pd_probe.get("slot"),
                          "programdata_status":pd_probe.get("status"),"programdata_state":None,"programdata_data_sha256":None}
                        if pd_probe.get("status")=="account_found":
                            pd_body=json.loads(pd_probe["raw_json"])["result"]["value"]
                            pd_bytes=base64.b64decode(pd_body["data"][0])
                            pd_info["programdata_state"]=int.from_bytes(pd_bytes[:4],"little") if len(pd_bytes)>=4 else None
                            pd_info["deployment_slot"]=int.from_bytes(pd_bytes[4:12],"little") if len(pd_bytes)>=12 else None
                            if len(pd_bytes)>=13:
                                option=pd_bytes[12]
                                pd_info["immutable"]=(option==0) if option in (0,1) else None
                                if option==1 and len(pd_bytes)>=45: pd_info["upgrade_authority"]=b58encode(pd_bytes[13:45])
                            import hashlib
                            pd_info["programdata_data_sha256"]=hashlib.sha256(pd_bytes).hexdigest()
                            pd_probe["raw_json"]=json.dumps({"owner":pd_probe.get("owner"),"data_length":pd_probe.get("data_length"),
                              "state":pd_info["programdata_state"],"deployment_slot":pd_info["deployment_slot"],
                              "upgrade_authority":pd_info["upgrade_authority"],"immutable":pd_info["immutable"],
                              "data_sha256":pd_info["programdata_data_sha256"]},separators=(",",":"))
                        result.update(pd_info)
                        pd_probe.update({"label":label,"probe_type":"programdata"})
                        probes.append(pd_probe)
                        con.execute("""INSERT INTO solana_program_probes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                          ON CONFLICT(label,address,probe_type) DO UPDATE SET rpc=excluded.rpc,status=excluded.status,
                          slot=excluded.slot,owner=excluded.owner,executable=excluded.executable,lamports=excluded.lamports,
                          data_length=excluded.data_length,retrieved_at=excluded.retrieved_at,raw_json=excluded.raw_json""",
                          (label,pd_address,"programdata",pd_probe.get("rpc"),pd_probe.get("status"),pd_probe.get("slot"),
                           pd_probe.get("owner"),pd_probe.get("executable"),pd_probe.get("lamports"),pd_probe.get("data_length"),
                           pd_probe.get("retrieved_at"),pd_probe.get("raw_json")))
                        con.execute("INSERT OR REPLACE INTO solana_program_upgrade_controls VALUES(?,?,?,?,?,?,?,?,?,?)",
                          (label,address,pd_address,pd_info["deployment_slot"],pd_info["upgrade_authority"],
                           int(pd_info["immutable"]) if pd_info["immutable"] is not None else None,
                           pd_info["programdata_owner"],pd_info["programdata_slot"],now(),json.dumps(pd_info,separators=(",",":"))))
                except Exception as e:
                    result["programdata_decode_error"]=str(e)
            if typ=="known_reserve" and result.get("status")=="account_found":
                try:
                    account=json.loads(result["raw_json"])
                    raw=base64.b64decode(account["result"]["value"]["data"][0])
                    if len(raw)!=619:
                        raise ValueError(f"Unexpected reserve account length: {len(raw)}")
                    decimals=raw[74]
                    available=int.from_bytes(raw[171:179],"little")
                    borrowed_wads=int.from_bytes(raw[179:195],"little")
                    accrued_fees_wads=int.from_bytes(raw[373:389],"little")
                    total_wads=available*(10**18)+borrowed_wads-accrued_fees_wads
                    reserve={
                      "layout":"p2p-org/solend token-lending Reserve::unpack_from_slice; 619-byte account",
                      "version":raw[0],"last_update_slot":int.from_bytes(raw[1:9],"little"),
                      "last_update_stale":bool(raw[9]),
                      "lending_market":b58encode(raw[10:42]),
                      "liquidity_mint":b58encode(raw[42:74]),"liquidity_decimals":decimals,
                      "pyth_oracle":b58encode(raw[107:139]),
                      "switchboard_oracle":b58encode(raw[139:171]),
                      "available_amount_raw":str(available),
                      "available_amount":available/(10**decimals),
                      "borrowed_amount_wads":str(borrowed_wads),
                      "borrowed_amount":borrowed_wads/(10**18)/(10**decimals),
                      "accumulated_protocol_fees_wads":str(accrued_fees_wads),
                      "utilization_pct":(borrowed_wads/(total_wads)*100) if total_wads>0 else 0,
                      "market_price_wads":str(int.from_bytes(raw[211:227],"little")),
                      "market_price":int.from_bytes(raw[211:227],"little")/(10**18),
                      "collateral_mint":b58encode(raw[227:259]),
                      "ltv_pct":raw[300],"liquidation_bonus_pct":raw[301],
                      "liquidation_threshold_pct":raw[302],
                      "flash_loan_fee_pct":int.from_bytes(raw[314:322],"little")/(10**18)*100,
                      "deposit_limit_raw":str(int.from_bytes(raw[323:331],"little")),
                      "borrow_limit_raw":str(int.from_bytes(raw[331:339],"little"))
                    }
                    result["reserve_decoded"]=reserve
                except Exception as e:
                    result["reserve_decode_error"]=str(e)
            probes.append(result)
            con.execute("""INSERT INTO solana_program_probes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
              ON CONFLICT(label,address,probe_type) DO UPDATE SET rpc=excluded.rpc,status=excluded.status,
              slot=excluded.slot,owner=excluded.owner,executable=excluded.executable,lamports=excluded.lamports,
              data_length=excluded.data_length,retrieved_at=excluded.retrieved_at,raw_json=excluded.raw_json""",
              (label,address,typ,result.get("rpc"),result.get("status"),result.get("slot"),result.get("owner"),
               result.get("executable"),result.get("lamports"),result.get("data_length"),result.get("retrieved_at"),result.get("raw_json")))
    for e in failures: con.execute("INSERT INTO solana_discovery_failures VALUES(?,?,?,?)",(run_id,e["source"],now(),e["error"]))
    completed=now()
    con.execute("INSERT INTO solana_discovery_runs VALUES(?,?,?,?,?,?,?,?)",
      (run_id,started,completed,kamino_status,len(records),keyed,len(probes),json.dumps(failures)))
    con.commit(); con.close()
    with (out/"solana_program_probes.csv").open("w",newline="",encoding="utf-8") as f:
        cols=["label","address","probe_type","rpc","status","slot","owner","executable","lamports","data_length",
          "programdata_address","deployment_slot","upgrade_authority","immutable","programdata_owner","programdata_slot",
          "programdata_state","programdata_data_sha256","reserve_decoded","reserve_decode_error","retrieved_at"]
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows([{k:p.get(k) for k in cols} for p in probes])
    report={"run_id":run_id,"started_at":started,"completed_at":completed,"network":"Solana Mainnet",
      "kamino_endpoint":KAMINO_URL,"kamino_status":kamino_status,"kamino_records":len(records),
      "kamino_records_with_recognized_market_key":keyed,"program_account_probes":probes,"failures":failures,
      "verification_note":"Kamino API rows and account existence probes are discovery evidence only. Decode and independently verify market/reserve accounts, program ownership, oracle accounts, liquidity, debt and risk parameters before market-level confirmation.",
      "upgrade_authority_note":"For executable accounts owned by the Solana upgradeable loader, the ProgramData PDA is decoded read-only to record deployment slot, upgrade authority and immutable status. This identifies administrative control but does not assess multisig policy or timelocks.",
      "coverage_note":"This pass probes program/account existence for Kamino, Save including the documented Main-pool reserve list, Project 0/marginfi, Drift/Velocity, Jupiter Lend Earn/Liquidity/Vaults/Oracle/Flashloan/DEX/Reward Rate Model, Loopscale core/BEAM oracle and legacy Jet. Account existence is not market activity, reserve decoding, or economic verification.",
      "references":["https://api.kamino.finance/documentation/","https://docs.marginfi.com/protocol-overview/program-addresses","https://docs.marginfi.com/protocol-overview/architecture","https://docs.save.finance/architecture/addresses/mainnet/main-pools","https://docs.save.finance/access-controls","https://github.com/jup-ag/jupiter-lend","https://github.com/LoopscaleLabs/loopscale-program-library","https://docs.loopscale.com/using-loopscale/advanced-lend"]}
    (out/"solana_discovery_run.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if kamino_status=="success" or any(p.get("status")=="account_found" for p in probes) else 2

if __name__=="__main__": sys.exit(main())
