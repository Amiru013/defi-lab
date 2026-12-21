#!/usr/bin/env python3
"""Read-only live-state probe for PT-USDat / Morpho / Pendle on Monad.
No signing, transactions, or state mutation. All calls are eth_call at one pinned block.
"""
import json, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path
from eth_hash.auto import keccak

RPCS = [
 "https://rpc.monad.xyz", "https://rpc1.monad.xyz", "https://rpc2.monad.xyz",
 "https://monad.drpc.org", "https://rpc-mainnet.monadinfra.com",
 "https://monad-mainnet.public.blastapi.io",
]
ADDR = {
 "morpho":"0xd5D960E8C380B724a48AC59E2DfF1b2CB4a1eAee",
 "market_oracle":"0x597921a5b5AD74A0Bf573fD7B58F80c383DCdAB2",
 "primary":"0x67cd0fc83d3eb39808bd3e686d18324dd269ed6c",
 "backup_router":"0x313c14e7262b59a9366b59692a4e0b140427a723",
 "primary_feed":"0x5346c2c152e471daad390224491acd8f6b860977",
 "pendle_oracle":"0x5542be50420e88dd7d5b4a3d488fa6ed82f6dac2",
 "pendle_market":"0x88c5d8a908834e44b421cb67aec9a931782f9538",
 "pt":"0xa08a69ab9dd3b04d0992bc7afb2c0b907bbdc147",
 "usdc":"0x754704bc059f8c67012fed69bc8a327a5aafb603",
 "safe_historical":"0x9bec4dbade98251cc20d3c15c27bfdaa45434d4a",
}
def rpc(url, method, params):
 data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
 req=urllib.request.Request(url,data=data,headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-probe/1.0"})
 with urllib.request.urlopen(req,timeout=22) as r: out=json.loads(r.read())
 if "error" in out: raise RuntimeError(out["error"])
 return out["result"]
def selector(sig): return "0x"+keccak(sig.encode())[:4].hex()
def call(url,to,data,block,from_addr=None):
 try:
  tx={"to":to,"data":data}
  if from_addr: tx["from"]=from_addr
  raw=rpc(url,"eth_call",[tx,hex(block)])
  return {"ok":True,"raw":raw,"words":[raw[i:i+64] for i in range(2,len(raw),64)]}
 except Exception as e: return {"ok":False,"error":str(e)[:300]}
def wordint(x): return int(x,16)
def addrword(x): return "0x"+x[-40:]
def main():
 out={"checked_at":datetime.now(timezone.utc).isoformat(),"purpose":"read-only pinned-block eth_call; no transactions"}
 errors=[]
 for url in RPCS:
  try:
   cid=int(rpc(url,"eth_chainId",[]),16)
   if cid != 143: raise RuntimeError("wrong chain id "+str(cid))
   block=int(rpc(url,"eth_blockNumber",[]),16)
   out.update({"chain_id":cid,"block":block,"rpc":url})
   break
  except Exception as e: errors.append(url+": "+str(e)[:180])
 else: raise RuntimeError("all RPCs failed: "+" | ".join(errors))
 B=block
 # Bytecode identity and selected storage slots for the backup router.
 code={}
 for k,a in ADDR.items():
  try:
   b=rpc(url,"eth_getCode",[a,hex(B)])
   code[k]={"address":a,"code_bytes":max(0,(len(b)-2)//2),"code_hash":"0x"+keccak(bytes.fromhex(b[2:])).hex() if b!="0x" else None}
  except Exception as e: code[k]={"address":a,"error":str(e)[:180]}
 out["code"]=code
 router=ADDR["backup_router"]
 out["backup_router_storage"]={}
 for i in range(16):
  try: out["backup_router_storage"][str(i)]=rpc(url,"eth_getStorageAt",[router,hex(i),hex(B)])
  except Exception as e: out["backup_router_storage"][str(i)]={"error":str(e)[:180]}
 # Probe common getter signatures; raw ABI words are retained for independent decoding.
 signatures=["owner()","target()","oracle()","aggregator()","source()","getOracle()","getPrice()","price()","decimals()","description()","implementation()","getRoute()","getSource()","getOracleAddress()","getTarget()","getAsset()","router()","pendingOwner()"]
 out["backup_router_getters"]={s:call(url,router,selector(s),B) for s in signatures}
 # Safe read-only introspection (Safe singleton ABI).
 safe=ADDR["safe_historical"]
 safe_sigs=["getThreshold()","getOwners()","getModulesPaginated(address,uint256)","nonce()"]
 out["historical_safe_getters"]={s:call(url,safe,selector(s),B) for s in safe_sigs}
 # Market, MetaOracle and Morpho getters.
 probes={
  "metaoracle":(ADDR["market_oracle"],["primaryOracle()","backupOracle()","currentOracle()","price()","primaryPrice()","backupPrice()","getDeviation()","deviationThreshold()","challengeExpiresAt()","healingExpiresAt()"]),
  "pendle_market":(ADDR["pendle_market"],["expiry()","readTokens()","getPtToAssetRate(uint32)","getPtToAssetRateRaw(uint32)","getOracleState(uint32)","getMarketState()","totalSupply()"]),
  "primary_feed":(ADDR["primary_feed"],["latestRoundData()","latestAnswer()","latestTimestamp()","decimals()","description()","version()","owner()","market()","pendleMarket()","twapDuration()","twapWindow()","asset()","base()","quote()","oracle()","aggregator()"]),
  "pendle_oracle":(ADDR["pendle_oracle"],["getPtToAssetRate(address,uint32)","getPtToSyRate(address,uint32)","getOracleState(address,uint32)"]),
  "morpho":(ADDR["morpho"],["idToMarket(bytes32)","market(bytes32)","idToMarketParams(bytes32)"]),
 }
 out["contracts"]={}
 for name,(a,sigs) in probes.items():
  out["contracts"][name]={"address":a,"calls":{}}
  for sig in sigs:
   arg=selector(sig)
   if sig=="getPtToAssetRate(uint32)": arg += (900).to_bytes(32,"big").hex()
   elif sig=="getPtToAssetRateRaw(uint32)": arg += (900).to_bytes(32,"big").hex()
   elif sig=="getOracleState(uint32)": arg += (900).to_bytes(32,"big").hex()
   elif sig in ["idToMarket(bytes32)","market(bytes32)","idToMarketParams(bytes32)"]: arg += bytes.fromhex("093bd94086b08a013c96dc0776ebf663e9300e742a2c14479211cc35da6c3439").hex()
   elif sig in ["getPtToAssetRate(address,uint32)","getPtToSyRate(address,uint32)","getOracleState(address,uint32)"]: arg += ADDR["pendle_market"][2:].lower().rjust(64,"0") + (900).to_bytes(32,"big").hex()
   out["contracts"][name]["calls"][sig]=call(url,a,arg,B)
 # Also direct ERC20 metadata and balances of pool tokens.
 for name in ["pt","usdc"]:
  a=ADDR[name]
  out.setdefault("tokens",{})[name]={"address":a,"calls":{}}
  for sig in ["name()","symbol()","decimals()","totalSupply()"]:
   out["tokens"][name]["calls"][sig]=call(url,a,selector(sig),B)
 # Simulated setter calls are eth_call only; all state changes are discarded.
 out["backup_router_admin_simulations"]={}
 for sig in ["setOracle(address)","setTarget(address)","transferOwnership(address)","renounceOwnership()"]:
  arg=selector(sig)
  if sig.endswith("(address)"): arg += ADDR["primary"][2:].lower().rjust(64,"0")
  out["backup_router_admin_simulations"][sig]={"attacker_sender":call(url,router,arg,B),"owner_safe_sender":call(url,router,arg,B,from_addr=safe)}
 Path("artifacts/pt_usdat_live_state.json").parent.mkdir(exist_ok=True)
 Path("artifacts/pt_usdat_live_state.json").write_text(json.dumps(out,indent=2)+"\n")
 print(json.dumps(out,sort_keys=True),flush=True)
if __name__=="__main__": main()
