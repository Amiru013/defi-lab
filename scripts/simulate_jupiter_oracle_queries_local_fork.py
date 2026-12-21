#!/usr/bin/env python3
"""Simulate live Jupiter Oracle query instructions on an isolated local fork only."""
import argparse,base64,json,struct,time,sys
from pathlib import Path
import requests
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.instruction import AccountMeta,Instruction
from solders.message import Message
from solders.transaction import Transaction
from solders.hash import Hash

PROGRAM="jupnw4B6Eqs7ft6rxpzYLJZYSnrpRgPcr589n5Kv4oc"
ORACLES=[
 {"name":"SOL_USDC_vault_1","oracle":"6uU9EvKL1rSTyw3ZqKz4hMNEB4NBCo3D3rg3n13fymHm","nonce":66,
  "sources":["CH31Xns5z3M1cTAbKW34jcxPPciazARpijcHj9rxtemt"]},
 {"name":"SinglePool_vault_73","oracle":"4Bd5Dd4uyYexbDPTNwAh6nbJiPjApRYDn8xyWRTTtgMc","nonce":58,
  "sources":["JE7CsEaRLg9qe4Ny9j6DQeXKNA9xrpxRkXEE5y9JzVbb","BDsEuxFWznAP5cUCannnfjyjDtTwqN57CkGfDbjx2nNZ","Stake11111111111111111111111111111111111111"]},
 {"name":"StakePool_Chainlink_vault_113","oracle":"GaDTdKQ4ccNvGpJDifQPftrjGwmdnQdSnDifhNdhf9tF","nonce":49,
  "sources":["pyZMBjpWsVjKANAYK5mpNbKiws2krjRPZ2N2UYCSnbP","CH31Xns5z3M1cTAbKW34jcxPPciazARpijcHj9rxtemt"]}
]
DISCRIMINATORS={
 "operate":bytes([153,76,17,194,170,215,89,142]),
 "liquidate":bytes([228,169,73,39,91,82,27,5]),
 "both":bytes([92,88,161,46,230,193,46,237])
}
def rpc(s,url,method,params):
 r=s.post(url,json={"jsonrpc":"2.0","id":1,"method":method,"params":params},timeout=(8,45));r.raise_for_status()
 j=r.json()
 if j.get("error"):raise RuntimeError(j["error"])
 return j.get("result")
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--local-rpc",default="http://127.0.0.1:8899")
 ap.add_argument("--out",default="artifacts/round8/jupiter/jupiter_oracle_queries.json")
 a=ap.parse_args()
 if not a.local_rpc.startswith(("http://127.0.0.1","http://localhost")):
  raise SystemExit("Refusing to simulate anywhere except local test-validator")
 s=requests.Session(); payer=Keypair()
 rpc(s,a.local_rpc,"requestAirdrop",[str(payer.pubkey()),2_000_000_000])
 for _ in range(60):
  bal=rpc(s,a.local_rpc,"getBalance",[str(payer.pubkey()),{"commitment":"confirmed"}])["value"]
  if bal>=1_000_000_000:break
  time.sleep(1)
 if bal<1_000_000_000:raise RuntimeError("Local-only fee payer airdrop failed")
 results=[]
 for oracle in ORACLES:
  metas=[AccountMeta(Pubkey.from_string(oracle["oracle"]),False,False)]
  metas += [AccountMeta(Pubkey.from_string(x),False,False) for x in oracle["sources"]]
  for mode,disc in DISCRIMINATORS.items():
   bh=rpc(s,a.local_rpc,"getLatestBlockhash",[{"commitment":"confirmed"}])["value"]["blockhash"]
   data=disc+struct.pack("<H",oracle["nonce"])
   ix=Instruction(Pubkey.from_string(PROGRAM),data,metas)
   tx=Transaction.new_signed_with_payer([ix],payer.pubkey(),[payer],Hash.from_string(bh))
   encoded=base64.b64encode(bytes(tx)).decode()
   sim=rpc(s,a.local_rpc,"simulateTransaction",[encoded,{"encoding":"base64","sigVerify":True,"commitment":"confirmed"}])
   v=sim.get("value",{})
   rd=v.get("returnData")
   results.append({"oracle_name":oracle["name"],"oracle":oracle["oracle"],"nonce":oracle["nonce"],
     "mode":mode,"sources":oracle["sources"],"simulation_error":v.get("err"),
     "return_data":rd,"logs":v.get("logs",[]),"units_consumed":v.get("unitsConsumed"),
     "context_slot":sim.get("context",{}).get("slot")})
 report={"scope":"local Solana test-validator fork only; simulateTransaction; no transaction submitted",
  "program_id":PROGRAM,"local_rpc":a.local_rpc,"fee_payer_local_balance":bal,"results":results}
 Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(json.dumps(report,indent=2))
 print(json.dumps({"out":a.out,"results":[{"oracle":x["oracle_name"],"mode":x["mode"],"error":x["simulation_error"],"return_data":x["return_data"],"units":x["units_consumed"],"logs_tail":x["logs"][-5:]} for x in results]},indent=2))
 return 0 if all(x["simulation_error"] is None for x in results) else 1
if __name__=="__main__":sys.exit(main())
