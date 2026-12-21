#!/usr/bin/env python3
"""Read-only public RPC, Morpho market and oracle snapshot for wsrUSD and PT-USDat."""
import json, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from eth_hash.auto import keccak

ENDPOINTS = {
 "ethereum": ["https://ethereum-rpc.publicnode.com","https://eth.drpc.org","https://1rpc.io/eth","https://cloudflare-eth.com"],
 "monad": ["https://rpc.monad.xyz","https://rpc1.monad.xyz","https://rpc2.monad.xyz","https://monad.drpc.org","https://rpc-mainnet.monadinfra.com"],
}
MARKETS = {
 "ethereum": {
  "name":"wsrUSD/USDC",
  "morpho":"0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb",
  "market_id":"0x1590cb22d797e226df92ebc6e0153427e207299916e7e4e53461389ad68272fb",
  "oracle_expected":"0x938D2eDb20425cF80F008E7ec314Eb456940Da15",
 },
 "monad": {
  "name":"PT-USDat/USDC",
  "morpho":"0xd5D960E8C380B724a48AC59E2DfF1b2CB4a1eAee",
  "market_id":"0x093bd94086b08a013c96dc0776ebf663e9300e742a2c14479211cc35da6c3439",
  "oracle_expected":"0x597921a5b5AD74A0Bf573fD7B58F80c383DCdAB2",
 },
}
ORACLE_READS = {
 "primaryOracle()":"address","backupOracle()":"address","currentOracle()":"address",
 "deviationThreshold()":"uint","challengeTimelockDuration()":"uint",
 "healingTimelockDuration()":"uint","primaryPrice()":"uint","backupPrice()":"uint",
 "getDeviation()":"uint","price()":"uint","challengeExpiry()":"uint",
}

def rpc(url, method, params=None):
 payload=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params or []}).encode()
 req=urllib.request.Request(url,data=payload,headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-probe/2.0"})
 with urllib.request.urlopen(req,timeout=20) as response: body=json.loads(response.read().decode())
 if "error" in body: raise RuntimeError(str(body["error"]))
 return body.get("result")

def selector(signature): return "0x"+keccak(signature.encode())[:4].hex()
def words(data):
 raw=data[2:] if data.startswith("0x") else data
 return [raw[i:i+64] for i in range(0,len(raw),64) if len(raw[i:i+64])==64]
def as_int(word): return int(word,16)
def as_addr(word): return "0x"+word[-40:]
def eth_call(url,to,data): return rpc(url,"eth_call",[{"to":to,"data":data},"latest"])
def proxy_implementation(code):
 code=code.lower()
 if len(code)==92 and code.startswith("0x363d3d373d3d3d363d73") and code.endswith("5af43d82803e903d91602b57fd5bf3"):
  return "0x"+code[22:62]
 return None

def main():
 rows=[]; selected={}
 for chain,urls in ENDPOINTS.items():
  expected="0x1" if chain=="ethereum" else "0x8f"
  for url in urls:
   row={"chain":chain,"url":url,"ok":False}
   try:
    cid=rpc(url,"eth_chainId"); block=rpc(url,"eth_blockNumber")
    row.update(ok=True,chain_id=cid,latest_block=int(block,16),chain_id_match=cid.lower()==expected)
    if row["chain_id_match"] and chain not in selected: selected[chain]=url
   except Exception as exc: row["error"]=f"{type(exc).__name__}: {exc}"
   rows.append(row); print(json.dumps(row,sort_keys=True),flush=True)

 snapshots=[]
 for chain,cfg in MARKETS.items():
  url=selected.get(chain); snap={"chain":chain,"market":cfg["name"],"market_id":cfg["market_id"],"morpho":cfg["morpho"],"oracle_expected":cfg["oracle_expected"]}
  if not url: snap["error"]="No verified public RPC endpoint"; snapshots.append(snap); continue
  try:
   blockhex=rpc(url,"eth_blockNumber"); blocknum=int(blockhex,16)
   block=rpc(url,"eth_getBlockByNumber",[blockhex,False])
   snap.update(rpc=url,block_number=blocknum,block_timestamp=int(block["timestamp"],16),block_hash=block["hash"])
   snap["morpho_code_bytes"]=max(0,(len(rpc(url,"eth_getCode",[cfg["morpho"],blockhex]))-2)//2)
   mid=cfg["market_id"][2:]
   params_data=selector("idToMarketParams(bytes32)")+mid
   market_data=selector("market(bytes32)")+mid
   pwords=words(eth_call(url,cfg["morpho"],params_data))
   mwords=words(eth_call(url,cfg["morpho"],market_data))
   if len(pwords)>=5:
    snap["market_params"]={"loan_token":as_addr(pwords[0]),"collateral_token":as_addr(pwords[1]),"oracle":as_addr(pwords[2]),"irm":as_addr(pwords[3]),"lltv":as_int(pwords[4])}
   else: snap["market_params_error"]="unexpected idToMarketParams return shape"
   if len(mwords)>=6:
    snap["market_state"]={"total_supply_assets":as_int(mwords[0]),"total_supply_shares":as_int(mwords[1]),"total_borrow_assets":as_int(mwords[2]),"total_borrow_shares":as_int(mwords[3]),"last_update":as_int(mwords[4]),"fee":as_int(mwords[5])}
   else: snap["market_state_error"]="unexpected market return shape"
   oracle=(snap.get("market_params") or {}).get("oracle",cfg["oracle_expected"])
   snap["oracle_code_bytes"]=max(0,(len(rpc(url,"eth_getCode",[oracle,blockhex]))-2)//2)
   reads={}
   for signature,kind in ORACLE_READS.items():
    try:
     result=eth_call(url,oracle,selector(signature))
     ws=words(result)
     if not ws: reads[signature]={"raw":result}
     elif kind=="address": reads[signature]=as_addr(ws[0])
     else: reads[signature]=as_int(ws[0])
    except Exception as exc: reads[signature]={"error":f"{type(exc).__name__}: {exc}"}
   snap["oracle_reads"]=reads
   token_decimals={}
   for label,token in [("loan_token",(snap.get("market_params") or {}).get("loan_token")),("collateral_token",(snap.get("market_params") or {}).get("collateral_token"))]:
    if token:
     try: token_decimals[label]=as_int(words(eth_call(url,token,selector("decimals()")))[0])
     except Exception as exc: token_decimals[label]={"error":f"{type(exc).__name__}: {exc}"}
   snap["token_decimals"]=token_decimals
   source_oracles={}
   for label in ["primaryOracle()","backupOracle()"]:
    source=reads.get(label)
    if isinstance(source,str) and source.startswith("0x"):
     detail={"address":source}
     try:
      code=rpc(url,"eth_getCode",[source,blockhex])
      detail["code_bytes"]=max(0,(len(code)-2)//2)
      implementation=proxy_implementation(code)
      if implementation:
       detail["minimal_proxy_implementation"]=implementation
       impl_code=rpc(url,"eth_getCode",[implementation,blockhex])
       detail["implementation_code_bytes"]=max(0,(len(impl_code)-2)//2)
      try: detail["price"]=as_int(words(eth_call(url,source,selector("price()")))[0])
      except Exception as exc: detail["price_error"]=f"{type(exc).__name__}: {exc}"
     except Exception as exc: detail["error"]=f"{type(exc).__name__}: {exc}"
     source_oracles[label]=detail
   snap["source_oracles"]=source_oracles
  except Exception as exc: snap["error"]=f"{type(exc).__name__}: {exc}"
  snapshots.append(snap); print(json.dumps(snap,sort_keys=True),flush=True)

 out={"checked_at":datetime.now(timezone.utc).isoformat(),"purpose":"read-only eth_call and eth_getCode; no transactions or state changes","rpc_endpoints":rows,"market_snapshots":snapshots}
 Path("artifacts/target_market_rpc_probe.json").parent.mkdir(parents=True,exist_ok=True)
 Path("artifacts/target_market_rpc_probe.json").write_text(json.dumps(out,indent=2)+"\n")
 print("SNAPSHOT_SUMMARY")
 print(json.dumps([{"chain":x["chain"],"market":x["market"],"block":x.get("block_number"),"oracle":(x.get("market_params") or {}).get("oracle"),"borrow_assets":(x.get("market_state") or {}).get("total_borrow_assets"),"supply_assets":(x.get("market_state") or {}).get("total_supply_assets"),"error":x.get("error")} for x in snapshots],indent=2))
 if not selected: raise SystemExit("No public RPC endpoint returned the expected chain ID.")

if __name__=="__main__": main()
