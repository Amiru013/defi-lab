#!/usr/bin/env python3
"""Recent Aave V3 and Venus borrower discovery from on-chain Borrow logs, followed by pinned-block health checks."""
from __future__ import annotations
import argparse, csv, json, time
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from web3 import Web3

RPCS={
 1:["https://eth.drpc.org","https://1rpc.io/eth","https://ethereum-rpc.publicnode.com","https://eth.llamarpc.com"],
 10:["https://optimism.drpc.org","https://1rpc.io/op","https://optimism-rpc.publicnode.com","https://optimism.llamarpc.com"],
 137:["https://polygon.drpc.org","https://1rpc.io/matic","https://polygon-bor-rpc.publicnode.com","https://polygon.llamarpc.com"],
 8453:["https://base.drpc.org","https://1rpc.io/base","https://base-rpc.publicnode.com","https://base.llamarpc.com"],
 42161:["https://arbitrum.drpc.org","https://1rpc.io/arb","https://arbitrum-one-rpc.publicnode.com","https://arbitrum.llamarpc.com"],
 56:["https://bsc.drpc.org","https://1rpc.io/bnb","https://bsc-rpc.publicnode.com","https://bsc-dataseed1.binance.org","https://bsc-dataseed.binance.org"],
}
MULTICALL3="0xca11bde05977b3631167028862be2a173976ca11"
def event_topic(signature):
 value=Web3.keccak(text=signature).hex()
 return value if value.startswith("0x") else "0x"+value
AAVE_BORROW_TOPIC=event_topic("Borrow(address,address,address,uint256,uint8,uint256,uint16)")
VENUS_BORROW_TOPIC=event_topic("Borrow(address,uint256,uint256,uint256)")
AAVE_POOL_ABI=[{"type":"function","name":"getUserAccountData","stateMutability":"view",
 "inputs":[{"name":"user","type":"address"}],
 "outputs":[{"type":"uint256"},{"type":"uint256"},{"type":"uint256"},{"type":"uint256"},{"type":"uint256"},{"type":"uint256"}]}]
VENUS_COMPTROLLER_ABI=[{"type":"function","name":"getAccountLiquidity","stateMutability":"view",
 "inputs":[{"name":"account","type":"address"}],
 "outputs":[{"type":"uint256"},{"type":"uint256"},{"type":"uint256"}]}]
MULTICALL_ABI=[{"type":"function","name":"aggregate3","stateMutability":"payable",
 "inputs":[{"name":"calls","type":"tuple[]","components":[{"name":"target","type":"address"},{"name":"allowFailure","type":"bool"},{"name":"callData","type":"bytes"}]}],
 "outputs":[{"name":"returnData","type":"tuple[]","components":[{"name":"success","type":"bool"},{"name":"returnData","type":"bytes"}]}]}]

def topic_address(topic)->str:
 raw=bytes(topic)
 return Web3.to_checksum_address("0x"+raw[-20:].hex())

def decode_aave_borrower(data,codec):
 decoded=codec.decode(["address","uint256","uint8","uint256"],bytes(data))
 return Web3.to_checksum_address(decoded[0])

def aave_is_liquidatable(total_debt_base:int,health_factor:int)->bool:
 return int(total_debt_base)>0 and int(health_factor)<10**18

def venus_is_liquidatable(error_code:int,shortfall:int)->bool:
 return int(error_code)==0 and int(shortfall)>0

def connect_all(chain_id:int):
 providers=[]; errors=[]
 for url in RPCS.get(chain_id,[]):
  try:
   w=Web3(Web3.HTTPProvider(url,request_kwargs={"timeout":25}))
   if chain_id in (56,137):
    from web3.middleware import ExtraDataToPOAMiddleware
    w.middleware_onion.inject(ExtraDataToPOAMiddleware,layer=0)
   if w.is_connected() and int(w.eth.chain_id)==chain_id:
    latest=int(w.eth.block_number)
    w.eth.get_block(latest)
    providers.append((w,url))
  except Exception as e: errors.append(f"{url}: {e}")
 if not providers: raise RuntimeError(f"No RPC for chain {chain_id}: {errors}")
 return providers

def pinned_window(providers,target_timestamp):
 errors=[]
 for w3,url in providers:
  try:
   latest=int(w3.eth.block_number)
   latest_ts=int(w3.eth.get_block(latest)["timestamp"])
   start=find_start_block(w3,latest,target_timestamp)
   return w3,url,latest,latest_ts,start
  except Exception as e: errors.append(f"{url}: {e}")
 raise RuntimeError(f"Unable to pin window on any RPC: {errors}")

def find_start_block(w3,latest_block,target_timestamp):
 low,high=0,int(latest_block)
 while low<high:
  mid=(low+high)//2
  ts=int(w3.eth.get_block(mid)["timestamp"])
  if ts<target_timestamp: low=mid+1
  else: high=mid
 return low

def scan_logs(providers,addresses,topic,start_block,end_block):
 logs=[]; cursor=int(start_block); chunk=25_000; min_chunk=1_000
 while cursor<=end_block:
  stop=min(end_block,cursor+chunk-1)
  found=None; errors=[]
  for w3,url in providers:
   try:
    found=w3.eth.get_logs({"fromBlock":cursor,"toBlock":stop,"address":addresses,"topics":[topic]})
    break
   except Exception as e: errors.append(f"{url}: {e}")
  if found is None:
   if chunk>min_chunk:
    chunk=max(min_chunk,chunk//2); continue
   raise RuntimeError(f"eth_getLogs failed at {cursor}-{stop} with chunk {chunk}: {errors}")
  if len(found)>=9500 and chunk>min_chunk:
   chunk=max(min_chunk,chunk//2); continue
  logs.extend(found); cursor=stop+1
  if len(found)<500 and chunk<1_000_000: chunk=min(1_000_000,chunk*2)
  time.sleep(0.01)
 return logs

def batch_calls(providers,target,users,abi,fn_name,block,outputs):
 results={}; target=Web3.to_checksum_address(target); multi_addr=Web3.to_checksum_address(MULTICALL3)
 for offset in range(0,len(users),80):
  batch=users[offset:offset+80]; batch_done=False
  for w3,url in providers:
   try:
    multi_code=w3.eth.get_code(multi_addr,block_identifier=block)
    if not multi_code: continue
    contract=w3.eth.contract(address=target,abi=abi)
    multi=w3.eth.contract(address=multi_addr,abi=MULTICALL_ABI)
    calls=[]
    for user in batch:
     calldata=contract.functions[fn_name](Web3.to_checksum_address(user))._encode_transaction_data()
     calls.append((target,True,bytes.fromhex(calldata[2:])))
    returned=multi.functions.aggregate3(calls).call(block_identifier=block)
    for user,(ok,data) in zip(batch,returned):
     if ok:
      try: results[user]=w3.codec.decode(outputs,data)
      except Exception: pass
    batch_done=True
    break
   except Exception:
    continue
  if not batch_done:
   for user in batch:
    for w3,url in providers:
     try:
      contract=w3.eth.contract(address=target,abi=abi)
      results[user]=contract.functions[fn_name](Web3.to_checksum_address(user)).call(block_identifier=block)
      break
     except Exception:
      continue
 return results

def read_aave_markets(path):
 rows=list(csv.DictReader(open(path,newline="",encoding="utf-8-sig")))
 out=defaultdict(set)
 for r in rows:
  out[int(r["chain_id"])].add(r["market_address"])
 return {k:sorted(v) for k,v in out.items()}

def read_venus_pools(path):
 data=json.loads(Path(path).read_text(encoding="utf-8"))
 out=defaultdict(dict)
 for cid,entry in data.get("chains",{}).items():
  for pool in (entry.get("pools_response") or {}).get("result",[]):
   vtokens=[m.get("address") for m in pool.get("markets",[]) if m.get("address")]
   out[int(cid)][pool["address"]]={"name":pool.get("name",""),"vtokens":vtokens,
     "close_factor":pool.get("closeFactorMantissa"),"liquidation_incentive":pool.get("liquidationIncentiveMantissa")}
 return out

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument("--aave-markets-csv",default="artifacts/liquidation/aave/aave_v3_markets.csv")
 p.add_argument("--venus-json",default="artifacts/liquidation/venus/venus_market_discovery.json")
 p.add_argument("--out-dir",default="artifacts/liquidation/aave_venus")
 p.add_argument("--window-days",type=int,default=30)
 p.add_argument("--max-candidates-per-pool",type=int,default=500)
 a=p.parse_args()
 outdir=Path(a.out_dir); outdir.mkdir(parents=True,exist_ok=True)
 aave_pools=read_aave_markets(a.aave_markets_csv)
 venus_pools=read_venus_pools(a.venus_json)
 chain_ids=sorted(set(aave_pools)|set(venus_pools))
 target_ts=int(datetime.now(timezone.utc).timestamp())-a.window_days*86400
 report={"checked_at":datetime.now(timezone.utc).isoformat(),"mode":"READ_ONLY_RECENT_BORROW_EVENT_SCAN_AND_ONCHAIN_HEALTH",
  "window_days":a.window_days,"chains":{},"limitations":[
   "Only Borrow events inside the configured lookback window are scanned; older borrowers with unchanged debt may be missed.",
   "Borrow-event discovery is not a complete account index. Accounts are verified against on-chain health at the pinned latest block.",
   "Aave health factor < 1 and Venus shortfall > 0 are eligibility signals; liquidation profitability and executable swap routes are not assessed here.",
   "RPC providers may impose eth_getLogs range or result limits; adaptive chunks and provider fallbacks are used.",
   "Aave borrower address is decoded from the non-indexed user field in Borrow event data, not from indexed onBehalfOf."]}
 aave_rows=[]; venus_rows=[]; failures=[]
 for cid in chain_ids:
  try:
   providers=connect_all(cid)
   w3,rpc,latest,latest_ts,start=pinned_window(providers,target_ts)
   chain_report={"rpc":rpc,"latest_block":latest,"latest_timestamp":latest_ts,
    "start_block":start,"start_timestamp_target":target_ts,"aave_pools":{},"venus_pools":{}}
   report["chains"][str(cid)]=chain_report
   if cid in aave_pools:
    for pool_addr in aave_pools[cid]:
     chain_report["aave_pools"][pool_addr]={"status":"scanning","borrow_events":0,"unique_borrowers":0,"verified_accounts":0,"candidate_cap":a.max_candidates_per_pool,"healthy_accounts":0,"liquidatable_accounts":0,"liquidatable":[]}
     try:
      logs=scan_logs(providers,Web3.to_checksum_address(pool_addr),AAVE_BORROW_TOPIC,start,latest)
      users=defaultdict(lambda:{"event_count":0,"last_borrow_block":0})
      for log in logs:
       # Aave V3 Borrow indexes reserve, onBehalfOf and referralCode.
       # The actual user address is the first ABI word in event data.
       try:
        user=decode_aave_borrower(log["data"],w3.codec)
       except Exception:
        continue
       users[user]["event_count"]+=1
       users[user]["last_borrow_block"]=max(users[user]["last_borrow_block"],int(log["blockNumber"]))
      ordered=sorted(users,key=lambda u:users[u]["last_borrow_block"],reverse=True)[:a.max_candidates_per_pool]
      health=batch_calls(providers,pool_addr,ordered,AAVE_POOL_ABI,"getUserAccountData",latest,["uint256"]*6)
      pool_liq=[]
      healthy=0
      for user in ordered:
       if user not in health: continue
       collateral,debt,available,liq_threshold,ltv,hf=map(int,health[user])
       status="LIQUIDATABLE" if aave_is_liquidatable(debt,hf) else ("HEALTHY" if debt>0 else "NO_DEBT")
       healthy+=status=="HEALTHY"
       row={"chain_id":cid,"pool_address":pool_addr,"borrower_address":user,
        "borrow_event_count":users[user]["event_count"],"last_borrow_block":users[user]["last_borrow_block"],
        "verification_block":latest,"total_collateral_base_raw":str(collateral),"total_debt_base_raw":str(debt),
        "available_borrows_base_raw":str(available),"current_liquidation_threshold":str(liq_threshold),
        "ltv":str(ltv),"health_factor":str(hf),"status":status}
       aave_rows.append(row)
       if status=="LIQUIDATABLE": pool_liq.append(row)
      chain_report["aave_pools"][pool_addr]={"status":"success","borrow_events":len(logs),"unique_borrowers":len(users),
       "verified_accounts":sum(1 for u in ordered if u in health),"candidate_cap":a.max_candidates_per_pool,
       "healthy_accounts":healthy,"liquidatable_accounts":len(pool_liq),
       "liquidatable":pool_liq[:100]}
     except Exception as e:
      failures.append({"chain_id":cid,"protocol":"Aave","pool":pool_addr,"error":str(e)})
   if cid in venus_pools:
    vtoken_to_pool={}
    for pool_addr,meta in venus_pools[cid].items():
     for vt in meta["vtokens"]: vtoken_to_pool[vt.lower()]=pool_addr
    vtokens=[Web3.to_checksum_address(x) for x in vtoken_to_pool]
    if vtokens:
     for pool_addr,meta in venus_pools[cid].items():
      chain_report["venus_pools"][pool_addr]={"status":"scanning","pool_name":meta["name"],"vtoken_count":len(meta["vtokens"]),"borrow_events":0,"unique_borrowers":0,"verified_accounts":0,"candidate_cap":a.max_candidates_per_pool,"healthy_accounts":0,"liquidatable_accounts":0,"liquidatable":[]}
     try:
      logs=scan_logs(providers,vtokens,VENUS_BORROW_TOPIC,start,latest)
      users_by_pool=defaultdict(lambda:defaultdict(lambda:{"event_count":0,"last_borrow_block":0}))
      for log in logs:
       topics=log["topics"]
       if len(topics)<2: continue
       vt=log["address"].lower(); pool_addr=vtoken_to_pool.get(vt)
       if not pool_addr: continue
       user=topic_address(topics[1])
       users_by_pool[pool_addr][user]["event_count"]+=1
       users_by_pool[pool_addr][user]["last_borrow_block"]=max(users_by_pool[pool_addr][user]["last_borrow_block"],int(log["blockNumber"]))
      for pool_addr,users in users_by_pool.items():
       ordered=sorted(users,key=lambda u:users[u]["last_borrow_block"],reverse=True)[:a.max_candidates_per_pool]
       health=batch_calls(providers,pool_addr,ordered,VENUS_COMPTROLLER_ABI,"getAccountLiquidity",latest,["uint256"]*3)
       liquidatable=[]
       healthy=0
       for user in ordered:
        if user not in health: continue
        error_code,liquidity,shortfall=map(int,health[user])
        status="LIQUIDATABLE" if venus_is_liquidatable(error_code,shortfall) else ("HEALTHY" if error_code==0 else "ERROR")
        healthy+=status=="HEALTHY"
        row={"chain_id":cid,"pool_address":pool_addr,"pool_name":venus_pools[cid][pool_addr]["name"],
         "borrower_address":user,"borrow_event_count":users[user]["event_count"],
         "last_borrow_block":users[user]["last_borrow_block"],"verification_block":latest,
         "comptroller_error":str(error_code),"liquidity_raw":str(liquidity),
         "shortfall_raw":str(shortfall),"status":status}
        venus_rows.append(row)
        if status=="LIQUIDATABLE": liquidatable.append(row)
       chain_report["venus_pools"][pool_addr]={"status":"success","pool_name":venus_pools[cid][pool_addr]["name"],
        "vtoken_count":len(venus_pools[cid][pool_addr]["vtokens"]),
        "borrow_events":sum(users[u]["event_count"] for u in users),
        "unique_borrowers":len(users),"verified_accounts":sum(1 for u in ordered if u in health),
        "candidate_cap":a.max_candidates_per_pool,"healthy_accounts":healthy,
        "liquidatable_accounts":len(liquidatable),"liquidatable":liquidatable[:100]}
     except Exception as e:
      failures.append({"chain_id":cid,"protocol":"Venus","error":str(e)})
  except Exception as e:
   failures.append({"chain_id":cid,"protocol":"RPC","error":str(e)})
 report["failures"]=failures
 report["summary"]={"aave_borrower_candidates":len(aave_rows),
  "aave_liquidatable_accounts":sum(r["status"]=="LIQUIDATABLE" for r in aave_rows),
  "venus_borrower_candidates":len(venus_rows),
  "venus_liquidatable_accounts":sum(r["status"]=="LIQUIDATABLE" for r in venus_rows)}
 report["status"]="success" if not failures else ("partial" if aave_rows or venus_rows else "failed")
 for name,rows in [("aave_borrower_candidates.csv",aave_rows),("venus_borrower_candidates.csv",venus_rows)]:
  if rows:
   fields=sorted({k for r in rows for k in r})
   with (outdir/name).open("w",newline="",encoding="utf-8") as f:
    writer=csv.DictWriter(f,fieldnames=fields); writer.writeheader(); writer.writerows(rows)
 (outdir/"aave_venus_borrower_discovery.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
 print(json.dumps(report,indent=2))
 return 0

if __name__=="__main__": raise SystemExit(main())
