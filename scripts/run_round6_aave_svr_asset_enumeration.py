#!/usr/bin/env python3
"""Enumerate Aave SVR Steward assets from on-chain config events and verify pinned state."""
import argparse,json,os,sys
from datetime import datetime,timezone
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from Crypto.Hash import keccak
STEWARD="0x8b493f416f5f7933cc146b1899c069f2361cad60"
PROVIDER="0x2f39d218133afabf2b819b1066c7e434ad94e9e"
DEPLOY_BLOCK=22036811
def h(s):
 k=keccak.new(digest_bits=256); k.update(s.encode()); return k.hexdigest()
def sel(s): return h(s)[:8]
def words(raw):
 x=raw[2:] if raw.startswith("0x") else raw
 return [int(x[i:i+64],16) for i in range(0,len(x),64) if len(x[i:i+64])==64]
def addr(n): return "0x"+f"{n:064x}"[-40:]
def aw(a):
 x=a.lower().removeprefix("0x")
 if len(x)!=40: raise ValueError(f"invalid address argument: {a!r} ({len(x)} hex chars)")
 return x.rjust(64,"0")
class RPC:
 def __init__(self,u): self.u=u; self.i=0
 def call(self,m,p):
  self.i+=1; q=requests.post(self.u,json={"jsonrpc":"2.0","id":self.i,"method":m,"params":p},timeout=60); q.raise_for_status(); j=q.json()
  if j.get("error"): raise RuntimeError(f"{m}: {j['error']}")
  return j["result"]
 def read(self,to,sig,args=""):
  data="0x"+sel(sig)+args
  if len(data[2:])%2: raise ValueError(f"odd calldata hex length for {sig}: {data}")
  if len(to.removeprefix("0x"))!=40: raise ValueError(f"invalid eth_call target for {sig}: {to!r}")
  try: return words(self.call("eth_call",[{"to":to,"data":data},"latest"]))
  except Exception as e: raise RuntimeError(f"eth_call failed target={to} signature={sig} args={args} calldata={data}: {e}") from e
def main():
 ap=argparse.ArgumentParser(); ap.add_argument("--rpc",required=True); ap.add_argument("--out",required=True); ap.add_argument("--chunk",type=int,default=250000); a=ap.parse_args()
 r=RPC(a.rpc); cid=int(r.call("eth_chainId",[]),16); bh=r.call("eth_blockNumber",[]); block=int(bh,16); b=r.call("eth_getBlockByNumber",[bh,False])
 if cid!=1: raise RuntimeError("expected Ethereum mainnet fork")
 topic="0x"+h("SvrOracleConfigChanged(address,address,address)")
 logs=[]; failed_ranges=[]
 pending=[(start,min(block,start+a.chunk-1)) for start in range(DEPLOY_BLOCK,block+1,a.chunk)]
 completed_ranges=0
 def fetch_log_range(bounds):
  lo,hi=bounds
  payload={"jsonrpc":"2.0","id":1,"method":"eth_getLogs","params":[{"address":STEWARD,"fromBlock":hex(lo),"toBlock":hex(hi),"topics":[topic]}]}
  response=requests.post(a.rpc,json=payload,timeout=120)
  response.raise_for_status()
  body=response.json()
  if body.get("error"): raise RuntimeError(str(body["error"]))
  return body["result"]
 with ThreadPoolExecutor(max_workers=4) as executor:
  while pending:
   batch_ranges=pending[:4]; pending=pending[4:]
   futures={executor.submit(fetch_log_range,bounds):bounds for bounds in batch_ranges}
   for future in as_completed(futures):
    lo,hi=futures[future].result if False else futures[future]
    try:
     logs.extend(future.result()); completed_ranges+=1
    except Exception as e:
     span=hi-lo+1
     if span>1000:
      mid=(lo+hi)//2
      pending.extend([(lo,mid),(mid+1,hi)])
     else:
      failed_ranges.append({"from":lo,"to":hi,"error":str(e)})
   print(json.dumps({"stage":"event_scan_progress","completed_ranges":completed_ranges,"pending_ranges":len(pending),"logs":len(logs)}),flush=True)
 latest={}
 for log in sorted(logs,key=lambda x:(int(x["blockNumber"],16),int(x["logIndex"],16))):
  asset=addr(int(log["topics"][1],16)).lower(); data=words(log["data"])
  latest[asset]={"asset":asset,"event_block":int(log["blockNumber"],16),"current_oracle_event":addr(data[0]),"svr_oracle_event":addr(data[1]),"tx_hash":log["transactionHash"]}
 print(json.dumps({"stage":"event_scan_complete","logs":len(logs),"unique_assets":len(latest),"failed_ranges":len(failed_ranges)}),flush=True)
 acl=addr(r.read(PROVIDER,"getACLManager()")[0]); oracle=addr(r.read(PROVIDER,"getPriceOracle()")[0])
 print(json.dumps({"stage":"core_addresses","acl":acl,"oracle":oracle}),flush=True)
 guardian=addr(r.read(STEWARD,"guardian()")[0]); owner=addr(r.read(STEWARD,"owner()")[0])
 listing=bool(r.read(acl,"isAssetListingAdmin(address)",aw(STEWARD))[0]); pool=bool(r.read(acl,"isPoolAdmin(address)",aw(STEWARD))[0])
 assets=[]
 for asset,event in latest.items():
  cfg=r.read(STEWARD,"getOracleConfig(address)",aw(asset))
  cached,svr=addr(cfg[0]),addr(cfg[1])
  current=addr(r.read(oracle,"getSourceOfAsset(address)",aw(asset))[0])
  active=svr!="0x"+"0"*40 and current.lower()==svr.lower()
  row={**event,"cached_oracle":cached,"configured_svr_oracle":svr,"current_oracle_source":current,"configuration_present":cached!="0x"+"0"*40 or svr!="0x"+"0"*40,"svr_active":active,"steward_has_rollback_acl":listing or pool}
  feed=svr if svr!="0x"+"0"*40 else current
  try:
   row["feed_decimals"]=r.read(feed,"decimals()")[0]
   row["feed_latest_answer_raw"]=str(r.read(feed,"latestAnswer()")[0])
  except Exception as e: row["feed_metadata_error"]=str(e)
  assets.append(row)
 assets.sort(key=lambda x:x["asset"])
 out={"schema":"round6-aave-svr-asset-enumeration-v1","checked_at_utc":datetime.now(timezone.utc).isoformat(),"chain_id":cid,"fork_block":block,"fork_block_hash":b.get("hash"),"steward":STEWARD,"deployment_block":DEPLOY_BLOCK,"event_topic":topic,"event_scan":{"from_block":DEPLOY_BLOCK,"to_block":block,"logs_found":len(logs),"unique_assets":len(latest),"failed_ranges":failed_ranges,"chunk_size_final":chunk},"roles":{"guardian":guardian,"owner":owner,"acl_manager":acl,"aave_oracle":oracle,"steward_is_asset_listing_admin":listing,"steward_is_pool_admin":pool,"rollback_acl_available":listing or pool},"assets":assets,"summary":{"configured_assets":sum(1 for x in assets if x["configuration_present"]),"svr_active_assets":sum(1 for x in assets if x["svr_active"]),"svr_inactive_or_removed_assets":sum(1 for x in assets if not x["svr_active"]),"assets_with_current_svr_source":sum(1 for x in assets if x["svr_active"])},"safety":{"methods":["eth_chainId","eth_blockNumber","eth_getBlockByNumber","eth_getLogs","eth_call"],"transactions_submitted":0,"signers_used":0,"state_mutations":0},"verdict":"EVENT_ENUMERATION_COMPLETE" if not failed_ranges else "PARTIAL_EVENT_ENUMERATION"}
 os.makedirs(os.path.dirname(a.out) or ".",exist_ok=True)
 with open(a.out,"w") as f: json.dump(out,f,indent=2)
 print(json.dumps({k:v for k,v in out.items() if k!="assets"},indent=2))
 for x in assets: print(x["asset"],"cached",x["cached_oracle"],"svr",x["configured_svr_oracle"],"current",x["current_oracle_source"],"active",x["svr_active"])
 if failed_ranges: sys.exit(2)
if __name__=="__main__":
 try: main()
 except Exception as e: print(json.dumps({"status":"ENUMERATION_ERROR","error":str(e)},indent=2),file=sys.stderr); sys.exit(2)
