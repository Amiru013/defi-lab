#!/usr/bin/env python3
"""Read-only decode of live Jupiter Lend Oracle config accounts and source dependencies."""
import base64, hashlib, json, sys, time
from pathlib import Path
import requests
from solders.pubkey import Pubkey

ORACLE_PROGRAM="jupnw4B6Eqs7ft6rxpzYLJZYSnrpRgPcr589n5Kv4oc"
ORACLES=[
 "6uU9EvKL1rSTyw3ZqKz4hMNEB4NBCo3D3rg3n13fymHm",
 "4Bd5Dd4uyYexbDPTNwAh6nbJiPjApRYDn8xyWRTTtgMc",
 "GaDTdKQ4ccNvGpJDifQPftrjGwmdnQdSnDifhNdhf9tF",
]
SOURCE_NAMES=["Pyth","StakePool","MsolPool","Redstone","Chainlink","SinglePool","JupLend","ChainlinkDataStreams","PstPool","DexSmartColPegOracle","DexSmartDebtPegOracle","InfPool"]
URLS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"]
def rpc(session,method,params):
 errors=[]
 for url in URLS:
  try:
   r=session.post(url,json={"jsonrpc":"2.0","id":1,"method":method,"params":params},timeout=(8,35))
   r.raise_for_status(); j=r.json()
   if j.get("error"): raise RuntimeError(j["error"])
   return j["result"],url,errors
  except Exception as e: errors.append({"url":url,"error":str(e)})
 raise RuntimeError(json.dumps(errors))
def u128le(b): return int.from_bytes(b,"little")
def main():
 s=requests.Session(); s.headers.update({"User-Agent":"defi-lab-jupiter-oracle-probe/1.0"})
 slot,url,errs=rpc(s,"getSlot",[{"commitment":"finalized"}])
 result={"program_id":ORACLE_PROGRAM,"finalized_slot":slot,"rpc_used":url,"scope":"read-only account inspection; no transactions","oracles":[],"source_accounts":[],"errors":errs}
 values,used,errs=rpc(s,"getMultipleAccounts",[ORACLES,{"encoding":"base64","commitment":"finalized"}])
 result["rpc_used"]=used; result["errors"]+=errs
 source_keys=set()
 for address,info in zip(ORACLES,values["value"]):
  if not info:
   result["oracles"].append({"address":address,"exists":False}); continue
  raw=base64.b64decode(info["data"][0])
  row={"address":address,"exists":True,"owner":info["owner"],"data_length":len(raw),
       "data_sha256":hashlib.sha256(raw).hexdigest(),"lamports":info["lamports"]}
  if info["owner"]!=ORACLE_PROGRAM or len(raw)<279 or raw[:8]!=bytes([139,194,131,179,140,179,229,244]):
   row["decode_error"]="Owner, length or Anchor discriminator mismatch"
   result["oracles"].append(row); continue
  nonce=int.from_bytes(raw[8:10],"little"); count=int.from_bytes(raw[10:14],"little")
  if count>4 or 14+count*66+1>len(raw):
   row["decode_error"]="Invalid source vector length"; result["oracles"].append(row); continue
  sources=[]
  for i in range(count):
   o=14+i*66; source=str(Pubkey.from_bytes(raw[o:o+32]))
   multiplier=u128le(raw[o+33:o+49]); divisor=u128le(raw[o+49:o+65]); typ=raw[o+65]
   source_keys.add(source)
   sources.append({"source":source,"invert":raw[o+32]==1,"multiplier":str(multiplier),
                   "divisor":str(divisor),"source_type":typ,
                   "source_type_name":SOURCE_NAMES[typ] if typ<len(SOURCE_NAMES) else "Unknown"})
  row.update({"nonce":nonce,"source_count":count,"bump":raw[-1],"sources":sources})
  result["oracles"].append(row)
 if source_keys:
  keys=sorted(source_keys)
  vals,used,errs=rpc(s,"getMultipleAccounts",[keys,{"encoding":"base64","commitment":"finalized"}])
  result["rpc_used"]=used; result["errors"]+=errs
  for address,info in zip(keys,vals["value"]):
   if not info:
    result["source_accounts"].append({"address":address,"exists":False}); continue
   raw=base64.b64decode(info["data"][0])
   result["source_accounts"].append({"address":address,"exists":True,"owner":info["owner"],
     "executable":info["executable"],"data_length":len(raw),
     "data_sha256":hashlib.sha256(raw).hexdigest(),"lamports":info["lamports"]})
 result["completed_at"]=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
 Path("artifacts/round8/jupiter").mkdir(parents=True,exist_ok=True)
 Path("artifacts/round8/jupiter/jupiter_oracle_configs.json").write_text(json.dumps(result,indent=2))
 print(json.dumps({"finalized_slot":slot,"oracles":[{"address":x["address"],"count":x.get("source_count"),"types":[s["source_type_name"] for s in x.get("sources",[])],"error":x.get("decode_error")} for x in result["oracles"]],
 "source_accounts":result["source_accounts"],"errors":result["errors"]},indent=2))
 return 0 if all(x.get("source_count") is not None for x in result["oracles"]) else 1
if __name__=="__main__":sys.exit(main())
