#!/usr/bin/env python3
"""Round 5 read-only local-fork smoke checks. No signing or transaction submission."""
import argparse, hashlib, json, os, sys
from datetime import datetime, timezone
from urllib.request import Request, urlopen
TARGETS = {
 "morpho-base-usde-usdc":{"chain_id":8453,"contracts":{"Morpho Blue":"0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb","USDC":"0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"}},
 "morpho-susds-usdt":{"chain_id":1,"contracts":{"Morpho Blue":"0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb","sUSDS oracle":"0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C","sUSDS vault":"0xa3931d71877c0e7a3148cb7eb4463524fec27fbd","USDS":"0xdc035d45d973e3ec169d2276ddab16f1e407384f"}},
 "aave-v3-svr":{"chain_id":1,"contracts":{"Aave V3 Ethereum PoolAddressesProvider":"0x2f39d218133AFaB8F2B819B1066c7E434Ad94E9e"}},
 "compound-v3-usdc":{"chain_id":1,"contracts":{"Compound V3 USDC Comet":"0xc3d688B66703497DAA19211EEdff47f25384cdc3"}},
}
def rpc(url, method, params):
 body=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
 req=Request(url,data=body,headers={"Content-Type":"application/json"})
 with urlopen(req,timeout=25) as response: payload=json.loads(response.read())
 if payload.get("error"): raise RuntimeError(f"{method}: {payload['error']}")
 return payload["result"]
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--rpc",default="http://127.0.0.1:8545")
 ap.add_argument("--target",choices=TARGETS,required=True)
 ap.add_argument("--out",required=True)
 args=ap.parse_args()
 cfg=TARGETS[args.target]
 chain_id=int(rpc(args.rpc,"eth_chainId",[]),16)
 if chain_id!=cfg["chain_id"]: raise RuntimeError(f"Wrong chain id: expected {cfg['chain_id']}, got {chain_id}")
 block_hex=rpc(args.rpc,"eth_blockNumber",[])
 block=int(block_hex,16)
 block_obj=rpc(args.rpc,"eth_getBlockByNumber",[block_hex,False])
 records=[]; failures=[]
 for label,address in cfg["contracts"].items():
  code=rpc(args.rpc,"eth_getCode",[address,"latest"])
  bytecode=code[2:] if code.startswith("0x") else code
  item={"label":label,"address":address,"has_code":len(bytecode)>0,"runtime_bytecode_bytes":len(bytecode)//2,"runtime_bytecode_sha256":hashlib.sha256(bytes.fromhex(bytecode)).hexdigest() if bytecode else None}
  records.append(item)
  if not item["has_code"]: failures.append(f"No contract bytecode for {label} at {address}")
 result={"schema":"round5-local-fork-smoke-v1","target":args.target,"network_chain_id":chain_id,"fork_block_number":block,"fork_block_hash":block_obj.get("hash"),"fork_block_timestamp":int(block_obj.get("timestamp","0x0"),16),"checked_at_utc":datetime.now(timezone.utc).isoformat(),"rpc_endpoint":"local-anvil","transactions_submitted":0,"signers_used":0,"contracts":records,"failures":failures,"verdict":"FORK_SMOKE_PASS" if not failures else "FORK_SMOKE_FAIL","limitations":["Read-only fork smoke check only; no exploitability or economic scenario tested.","Synthetic upstream price/feed manipulation is not demonstrated.","Kamino/Solana is outside this EVM workflow."]}
 os.makedirs(os.path.dirname(args.out) or ".",exist_ok=True)
 with open(args.out,"w") as f: json.dump(result,f,indent=2)
 print(json.dumps(result,indent=2))
 if failures: sys.exit(2)
if __name__=="__main__": main()
