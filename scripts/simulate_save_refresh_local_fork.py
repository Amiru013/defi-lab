#!/usr/bin/env python3
"""Read-only local-fork simulation of Save/Solend RefreshReserve on cloned Mainnet accounts."""
import argparse, base64, json, os, sys, time
from pathlib import Path
import requests
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.instruction import AccountMeta, Instruction
from solders.message import Message
from solders.transaction import Transaction
from solders.hash import Hash

PROGRAM="So1endDq2YkqhipRh3WViPa8hdiSpxWy6z3Z6tMCpAo"
RESERVES={
 "SOL":{"reserve":"8PbodeaosQP19SjYFx855UMqWxH2HynZLdBXmsrbac36","pyth":"7UVimffxr9ow1uXYxsr4LHAcV58mLzhmwaeKvJ1pjLiE","switchboard":"GvDMxPzN1sCj7L26YDK2HnMRXEQmQ2aemov8YBtPS7vR"},
 "USDT":{"reserve":"8K9WC8xoh2rtQNY7iEGXtPvfbDCi563SdWhCAhuMP2xE","pyth":"HT2PLQBcG5EiCcNSaMHAjSgd9F98ecpATbk4Sk5oYuM","switchboard":"ETAaeeuQBwsh9mC2gCov9WdhJENZuffRMXY2HgjCcSL9"},
 "USDC":{"reserve":"BgxfHJDzm44T7XG68MYKx7YisTjZu73tVovyZSjJMpmw","pyth":"Dpw1EAVrSB1ibxiDQyTAW6Zip3J4Btk2x4SgApQCeFbX","switchboard":"nu11111111111111111111111111111111111111111"},
 "ETH":{"reserve":"CPDiKagfozERtJ33p7HHhEfJERjvfk1VAjMXAFLrvrKP","pyth":"42amVS4KgzR9rA28tkVYqVXjq9Qa8dcZQMbH5EYFX6XC","switchboard":"HNStfhaLnqwF2ZtJUizaA9uHDAVB976r2AgTUx9LrdEo"}
}
B58="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
def rpc(s,url,method,params):
 r=s.post(url,json={"jsonrpc":"2.0","id":1,"method":method,"params":params},timeout=(8,45));r.raise_for_status()
 j=r.json()
 if j.get("error"): raise RuntimeError(j["error"])
 return j.get("result")
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--local-rpc",default="http://127.0.0.1:8899")
 ap.add_argument("--out",default="artifacts/round8/save/save_refresh_simulation.json")
 a=ap.parse_args()
 if not a.local_rpc.startswith(("http://127.0.0.1","http://localhost")):
  raise SystemExit("Refusing to simulate anywhere except local test-validator")
 s=requests.Session()
 payer=Keypair()
 rpc(s,a.local_rpc,"requestAirdrop",[str(payer.pubkey()),2_000_000_000])
 for _ in range(60):
  bal=rpc(s,a.local_rpc,"getBalance",[str(payer.pubkey()),{"commitment":"confirmed"}])["value"]
  if bal>=1_000_000_000: break
  time.sleep(1)
 if bal<1_000_000_000: raise RuntimeError("Local-only fee payer airdrop did not confirm")
 bh=rpc(s,a.local_rpc,"getLatestBlockhash",[{"commitment":"confirmed"}])["value"]["blockhash"]
 blockhash=Hash.from_string(bh)
 results=[]
 for name,cfg in RESERVES.items():
  reserve=Pubkey.from_string(cfg["reserve"]);pyth=Pubkey.from_string(cfg["pyth"]);sb=Pubkey.from_string(cfg["switchboard"])
  accounts=[AccountMeta(reserve,False,True),AccountMeta(pyth,False,False),AccountMeta(sb,False,False)]
  ix=Instruction(Pubkey.from_string(PROGRAM),bytes([3]),accounts)
  msg=Message.new_with_blockhash([ix],payer.pubkey(),blockhash)
  tx=Transaction.new_signed_with_payer([ix],payer.pubkey(),[payer],blockhash)
  encoded=base64.b64encode(bytes(tx)).decode()
  sim=rpc(s,a.local_rpc,"simulateTransaction",[encoded,{"encoding":"base64","sigVerify":True,"commitment":"confirmed","accounts":{"encoding":"base64","addresses":[cfg["reserve"]]}}])
  v=sim.get("value",{})
  results.append({"reserve_label":name,**cfg,"simulation_error":v.get("err"),"logs":v.get("logs",[]),
    "units_consumed":v.get("unitsConsumed"),"post_reserve_account":v.get("accounts",[None])[0] if v.get("accounts") else None})
 report={"scope":"local Solana test-validator fork only; simulateTransaction; no transaction submitted",
  "program_id":PROGRAM,"local_rpc":a.local_rpc,"fee_payer_local_balance":bal,"results":results}
 Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(json.dumps(report,indent=2))
 print(json.dumps({"out":a.out,"results":[{"reserve":x["reserve_label"],"error":x["simulation_error"],"units":x["units_consumed"],"logs_tail":x["logs"][-8:]} for x in results]},indent=2))
 return 0 if all(x["simulation_error"] is None for x in results) else 1
if __name__=="__main__":sys.exit(main())
