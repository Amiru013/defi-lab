#!/usr/bin/env python3
"""Read-only Compound III Comet collateral/feed inventory at a pinned local fork."""
import argparse, json, os, sys
from datetime import datetime, timezone
import requests
from Crypto.Hash import keccak
COMET="0xc3d688b66703497daa19211eedff47f25384cdc3"
def sel(s):
 h=keccak.new(digest_bits=256); h.update(s.encode()); return h.hexdigest()[:8]
def words(raw):
 h=raw[2:] if raw.startswith("0x") else raw
 return [int(h[i:i+64],16) for i in range(0,len(h),64) if len(h[i:i+64])==64]
def addr(n): return "0x"+f"{n:064x}"[-40:]
class RPC:
 def __init__(self,u): self.u=u; self.i=0
 def call(self,m,p):
  self.i+=1; q=requests.post(self.u,json={"jsonrpc":"2.0","id":self.i,"method":m,"params":p},timeout=30); q.raise_for_status(); j=q.json()
  if j.get("error"): raise RuntimeError(f"{m}: {j['error']}")
  return j["result"]
 def read(self,to,sig,args=""): return self.call("eth_call",[{"to":to,"data":"0x"+sel(sig)+args},"latest"])
def signed(x): return x-(1<<256) if x >= 1<<255 else x
def main():
 ap=argparse.ArgumentParser(); ap.add_argument("--rpc",required=True); ap.add_argument("--out",required=True); a=ap.parse_args()
 r=RPC(a.rpc); cid=int(r.call("eth_chainId",[]),16); bh=r.call("eth_blockNumber",[]); block=int(bh,16); b=r.call("eth_getBlockByNumber",[bh,False])
 if cid!=1: raise RuntimeError(f"expected Ethereum chain id 1, got {cid}")
 num=r.read(COMET,"numAssets()"); n=words(num)[0]
 base=addr(words(r.read(COMET,"baseToken()"))[0])
 base_feed=addr(words(r.read(COMET,"baseTokenPriceFeed()"))[0])
 assets=[]
 for i in range(n):
  vals=words(r.read(COMET,"getAssetInfo(uint8)",f"{i:064x}"))
  if len(vals)<8: raise RuntimeError(f"getAssetInfo({i}) returned {len(vals)} words")
  asset,feed=addr(vals[1]),addr(vals[2])
  price=words(r.read(COMET,"getPrice(address)",feed[2:].lower().rjust(64,"0")))[0]
  item={"index":i,"asset":asset,"price_feed":feed,"scale":str(vals[3]),"borrow_collateral_factor":str(vals[4]),"liquidate_collateral_factor":str(vals[5]),"liquidation_factor":str(vals[6]),"supply_cap":str(vals[7]),"comet_price_raw_8_decimals":str(price)}
  try:
   f=words(r.read(feed,"latestRoundData()"))
   decimals=words(r.read(feed,"decimals()"))[0]
   answer=signed(f[1]); updated=f[3]; answered=f[4]
   item["feed_metadata"]={"decimals":decimals,"round_id":str(f[0]),"answer_raw":str(answer),"updated_at":updated,"answered_in_round":str(answered),"complete_round":answered>=f[0],"age_seconds":max(0,int(b["timestamp"],16)-updated),"positive_answer":answer>0}
  except Exception as e: item["feed_metadata_error"]=str(e)
  assets.append(item)
 try:
  f=words(r.read(base_feed,"latestRoundData()")); d=words(r.read(base_feed,"decimals()"))[0]
  base_meta={"price_feed":base_feed,"decimals":d,"round_id":str(f[0]),"answer_raw":str(signed(f[1])),"updated_at":f[3],"answered_in_round":str(f[4]),"age_seconds":max(0,int(b["timestamp"],16)-f[3]),"complete_round":f[4]>=f[0]}
 except Exception as e: base_meta={"price_feed":base_feed,"error":str(e)}
 out={"schema":"round6-compound-comet-oracle-inventory-v1","checked_at_utc":datetime.now(timezone.utc).isoformat(),"chain_id":cid,"fork_block":block,"fork_block_hash":b.get("hash"),"fork_block_timestamp":int(b["timestamp"],16),"comet":COMET,"base_token":base,"base_token_price_feed":base_meta,"num_assets":n,"assets":assets,"interpretation":{"staleness":"Observed feed age only; this inventory does not assume Comet enforces a generic heartbeat or freshness limit.","price":"Comet getPrice(feed) is the protocol-consumed price; feed latestRoundData is supporting metadata.","scope":"Read-only inventory; no stale-feed injection, liquidation, or borrower mutation performed."},"safety":{"transactions_submitted":0,"signers_used":0,"state_mutations":0},"verdict":"READ_ONLY_COMET_FEED_INVENTORY_COMPLETE"}
 os.makedirs(os.path.dirname(a.out) or ".",exist_ok=True)
 with open(a.out,"w") as f: json.dump(out,f,indent=2)
 print(json.dumps(out,indent=2))
if __name__=="__main__":
 try: main()
 except Exception as e: print(json.dumps({"status":"INVENTORY_ERROR","error":str(e)},indent=2),file=sys.stderr); sys.exit(2)
