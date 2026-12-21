#!/usr/bin/env python3
"""Read-only public RPC and target-contract code probe for wsrUSD and PT-USDat."""
import json, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ENDPOINTS = {
 "ethereum": ["https://ethereum-rpc.publicnode.com","https://eth.drpc.org","https://1rpc.io/eth","https://cloudflare-eth.com"],
 "monad": ["https://rpc.monad.xyz","https://rpc1.monad.xyz","https://rpc2.monad.xyz","https://monad.drpc.org","https://rpc-mainnet.monadinfra.com"],
}
CONTRACTS = {
 "ethereum": {
  "Morpho Blue": "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb",
  "wsrUSD MetaOracle": "0x938D2eDb20425cF80F008E7ec314Eb456940Da15",
 },
 "monad": {
  "Morpho Blue candidate (verify deployment)": "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb",
  "PT-USDat": "0xa08a69ab9dd3b04d0992bc7afb2c0b907bbdc147",
  "PT-USDat Oracle Router": "0x597921a5b5AD74A0Bf573fD7B58F80c383DCdAB2",
  "Pendle TWAP Oracle": "0x5346c2C152e471Daad390224491Acd8f6B860977",
  "Pendle AMM": "0x88C5D8A908834E44B421CB67aEc9A931782f9538",
 },
}

def rpc(url, method, params=None):
 payload=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params or []}).encode()
 req=urllib.request.Request(url,data=payload,headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-probe/1.1"})
 with urllib.request.urlopen(req,timeout=15) as response: body=json.loads(response.read().decode())
 if "error" in body: raise RuntimeError(str(body["error"]))
 return body.get("result")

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
 contracts=[]
 for chain,items in CONTRACTS.items():
  url=selected.get(chain)
  for label,address in items.items():
   row={"chain":chain,"label":label,"address":address,"rpc":url,"code_present":False}
   if url:
    try:
     code=rpc(url,"eth_getCode",[address,"latest"])
     row.update(code_present=bool(code and code!="0x"),code_bytes=max(0,(len(code)-2)//2),code_prefix=code[:18] if code and code!="0x" else code)
    except Exception as exc: row["error"]=f"{type(exc).__name__}: {exc}"
   else: row["error"]="No verified public RPC endpoint"
   contracts.append(row); print(json.dumps(row,sort_keys=True),flush=True)
 summary={c:{"working_rpc":selected.get(c),"tested":len(ENDPOINTS[c]),"contracts_with_code":sum(1 for x in contracts if x["chain"]==c and x["code_present"])} for c in ENDPOINTS}
 out={"checked_at":datetime.now(timezone.utc).isoformat(),"purpose":"read-only RPC reachability and eth_getCode; no transactions or state changes","summary":summary,"rpc_endpoints":rows,"contracts":contracts}
 Path("artifacts/target_market_rpc_probe.json").parent.mkdir(parents=True,exist_ok=True)
 Path("artifacts/target_market_rpc_probe.json").write_text(json.dumps(out,indent=2)+"\n")
 print("SUMMARY"); print(json.dumps(summary,indent=2))
 if not selected: raise SystemExit("No public RPC endpoint returned the expected chain ID.")

if __name__=="__main__": main()
