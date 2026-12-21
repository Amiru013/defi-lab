#!/usr/bin/env python3
"""Read-only MetaOracle state probe with per-call RPC failover."""
import json, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path
from eth_hash.auto import keccak

TARGETS = {
 "ethereum": {
  "rpcs": ["https://ethereum-rpc.publicnode.com","https://eth.drpc.org","https://1rpc.io/eth"],
  "chain_id": 1,
  "meta": "0x938d2edb20425cf80f008e7ec314eb456940da15",
  "backup": "0xa38dc080a6617cf0fd985aff3189397861d8a47d",
  "primary": "0x03dfca9a320ca88fa6a0a132f34822e4b13d6fa0",
 },
 "monad": {
  "rpcs": ["https://rpc.monad.xyz","https://rpc1.monad.xyz","https://rpc2.monad.xyz","https://monad.drpc.org","https://rpc-mainnet.monadinfra.com","https://monad-mainnet.public.blastapi.io"],
  "chain_id": 143,
  "meta": "0x597921a5b5AD74A0Bf573fD7B58F80c383DCdAB2",
  "backup": "0x313c14e7262b59a9366b59692a4e0b140427a723",
  "primary": "0x67cd0fc83d3eb39808bd3e686d18324dd269ed6c",
 },
}
READS = [
 "primaryOracle()","backupOracle()","currentOracle()","deviationThreshold()",
 "challengeTimelockDuration()","healingTimelockDuration()","primaryPrice()",
 "backupPrice()","getDeviation()","price()","challengeExpiresAt()",
 "healingExpiresAt()","isPrimary()","isBackup()","isChallenged()",
 "isHealing()","isDeviant()","canAcceptChallenge()","canAcceptHealing()",
]
ADDRESS_RETURNS={"primaryOracle()","backupOracle()","currentOracle()"}
def raw_rpc(url, method, params):
 data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
 req=urllib.request.Request(url,data=data,headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-audit/1.0"})
 with urllib.request.urlopen(req,timeout=18) as r: out=json.loads(r.read())
 if "error" in out: raise RuntimeError(out["error"])
 return out["result"]
def sel(sig): return "0x"+keccak(sig.encode())[:4].hex()
def call_with_failover(cfg,to,sig):
 errors=[]
 for url in cfg["rpcs"]:
  try:
   raw=raw_rpc(url,"eth_call",[{"to":to,"data":sel(sig)},"latest"])
   body=raw[2:]
   if len(body)<64: return {"raw":raw,"rpc":url}
   word=body[:64]
   value=("0x"+word[-40:]) if sig in ADDRESS_RETURNS else int(word,16)
   return {"value":value,"rpc":url}
  except Exception as e: errors.append(url+": "+str(e)[:180])
 return {"error":"all RPCs failed","details":errors}
def rpc_with_failover(cfg,method,params):
 errors=[]
 for url in cfg["rpcs"]:
  try: return raw_rpc(url,method,params),url
  except Exception as e: errors.append(url+": "+str(e)[:180])
 raise RuntimeError("all RPCs failed: "+" | ".join(errors))
def unwrap(x): return x.get("value") if isinstance(x,dict) and "value" in x else x
def main():
 out={"checked_at":datetime.now(timezone.utc).isoformat(),"purpose":"read-only eth_call / eth_blockNumber; no state changes"}
 for chain,cfg in TARGETS.items():
  row={"chain":chain,"meta":cfg["meta"],"reads":{}}
  try:
   blockhex,url=rpc_with_failover(cfg,"eth_blockNumber",[])
   cid,_=rpc_with_failover(cfg,"eth_chainId",[])
   row.update(block=int(blockhex,16),chain_id=int(cid,16),rpc=url)
   if row["chain_id"]!=cfg["chain_id"]: raise RuntimeError("unexpected chain id")
   for sig in READS: row["reads"][sig]=call_with_failover(cfg,cfg["meta"],sig)
   for label,address in [("primary_price",cfg["primary"]),("backup_price",cfg["backup"])]:
    row[label]=call_with_failover(cfg,address,"price()")
   row["is_primary_active"]=unwrap(row["reads"].get("isPrimary()"))==1
   row["is_backup_active"]=unwrap(row["reads"].get("isBackup()"))==1
   row["challenge_expiry"]=unwrap(row["reads"].get("challengeExpiresAt()"))
   row["healing_expiry"]=unwrap(row["reads"].get("healingExpiresAt()"))
   out[chain]=row
   print(json.dumps(row,sort_keys=True),flush=True)
  except Exception as e:
   row["fatal_error"]=str(e); out[chain]=row; print(json.dumps(row,sort_keys=True),flush=True)
 Path("artifacts/metaoracle-state.json").parent.mkdir(exist_ok=True)
 Path("artifacts/metaoracle-state.json").write_text(json.dumps(out,indent=2)+"\n")
if __name__=="__main__": main()
