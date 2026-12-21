#!/usr/bin/env python3
"""Read-only exact MetaOracle state probe for wsrUSD and PT-USDat."""
import json, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from eth_hash.auto import keccak

TARGETS = {
 "ethereum": {
  "rpc": "https://ethereum-rpc.publicnode.com",
  "meta": "0x938d2edb20425cf80f008e7ec314eb456940da15",
  "backup": "0xa38dc080a6617cf0fd985aff3189397861d8a47d",
  "primary": "0x03dfca9a320ca88fa6a0a132f34822e4b13d6fa0",
 },
 "monad": {
  "rpc": "https://rpc.monad.xyz",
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
def rpc(url, method, params):
 data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
 req=urllib.request.Request(url,data=data,headers={"Content-Type":"application/json"})
 with urllib.request.urlopen(req,timeout=25) as r: out=json.loads(r.read())
 if "error" in out: raise RuntimeError(out["error"])
 return out["result"]
def sel(sig): return "0x"+keccak(sig.encode())[:4].hex()
def call(url,to,sig):
 try:
  raw=rpc(url,"eth_call",[{"to":to,"data":sel(sig)},"latest"])
  body=raw[2:]
  if len(body)>=64:
   n=int(body[:64],16)
   if sig.endswith("()") and sig[:-2] in ("primaryOracle","backupOracle","currentOracle","owner","oracle","getOracle"):
    return "0x"+body[:64][-40:]
   return n
  return raw
 except Exception as e: return {"error":str(e)}
def main():
 out={"checked_at":datetime.now(timezone.utc).isoformat(),"purpose":"read-only eth_call only"}
 for chain,cfg in TARGETS.items():
  row={"chain":chain,"meta":cfg["meta"],"reads":{}}
  row["block"]=int(rpc(cfg["rpc"],"eth_blockNumber",[]),16)
  for sig in READS: row["reads"][sig]=call(cfg["rpc"],cfg["meta"],sig)
  row["backup_owner"]=call(cfg["rpc"],cfg["backup"],"owner()")
  row["backup_oracle_getter"]=call(cfg["rpc"],cfg["backup"],"oracle()")
  row["backup_get_oracle"]=call(cfg["rpc"],cfg["backup"],"getOracle()")
  row["backup_price"]=call(cfg["rpc"],cfg["backup"],"price()")
  row["primary_price"]=call(cfg["rpc"],cfg["primary"],"price()")
  out[chain]=row
  print(json.dumps(row,sort_keys=True),flush=True)
 Path("artifacts/metaoracle-state.json").parent.mkdir(exist_ok=True)
 Path("artifacts/metaoracle-state.json").write_text(json.dumps(out,indent=2)+"\n")
if __name__=="__main__": main()
