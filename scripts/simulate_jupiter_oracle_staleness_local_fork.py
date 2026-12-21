#!/usr/bin/env python3
"""Verify Jupiter Chainlink operate-vs-liquidation freshness windows on local fork."""
import argparse,base64,json,struct,time,sys
from pathlib import Path
import requests
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.instruction import AccountMeta,Instruction
from solders.transaction import Transaction
from solders.hash import Hash

PROGRAM="jupnw4B6Eqs7ft6rxpzYLJZYSnrpRgPcr589n5Kv4oc"
ORACLE="6uU9EvKL1rSTyw3ZqKz4hMNEB4NBCo3D3rg3n13fymHm"
CHAINLINK="CH31Xns5z3M1cTAbKW34jcxPPciazARpijcHj9rxtemt"
NONCE=66
DISCS={"operate":bytes([153,76,17,194,170,215,89,142]),
       "liquidate":bytes([228,169,73,39,91,82,27,5]),
       "both":bytes([92,88,161,46,230,193,46,237])}
def rpc(s,url,method,params):
 r=s.post(url,json={"jsonrpc":"2.0","id":1,"method":method,"params":params},timeout=(8,45));r.raise_for_status()
 j=r.json()
 if j.get("error"):raise RuntimeError(j["error"])
 return j.get("result")
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--local-rpc",default="http://127.0.0.1:8899")
 ap.add_argument("--out",default="artifacts/round8/jupiter/jupiter_oracle_staleness.json")
 ap.add_argument("--age-slots",type=int,default=2000)
 a=ap.parse_args()
 if not a.local_rpc.startswith(("http://127.0.0.1","http://localhost")):
  raise SystemExit("Refusing to simulate anywhere except local test-validator")
 s=requests.Session();payer=Keypair()
 rpc(s,a.local_rpc,"requestAirdrop",[str(payer.pubkey()),2_000_000_000])
 for _ in range(60):
  bal=rpc(s,a.local_rpc,"getBalance",[str(payer.pubkey()),{"commitment":"confirmed"}])["value"]
  if bal>=1_000_000_000:break
  time.sleep(1)
 if bal<1_000_000_000:raise RuntimeError("Local-only fee payer airdrop failed")
 clock_slot=rpc(s,a.local_rpc,"getSlot",[{"commitment":"confirmed"}])
 feed_info=rpc(s,a.local_rpc,"getAccountInfo",[CHAINLINK,{"encoding":"base64","commitment":"confirmed"}])["value"]
 feed_raw=base64.b64decode(feed_info["data"][0])
 live_length=int.from_bytes(feed_raw[148:152],"little")
 live_cursor=int.from_bytes(feed_raw[152:156],"little")
 latest_index=(live_cursor+live_length-1)%live_length
 feed_slot=int.from_bytes(feed_raw[200+latest_index*48:208+latest_index*48],"little")
 feed_age_slots=clock_slot-feed_slot
 results=[]
 metas=[AccountMeta(Pubkey.from_string(ORACLE),False,False),AccountMeta(Pubkey.from_string(CHAINLINK),False,False)]
 for mode,disc in DISCS.items():
  bh=rpc(s,a.local_rpc,"getLatestBlockhash",[{"commitment":"confirmed"}])["value"]["blockhash"]
  ix=Instruction(Pubkey.from_string(PROGRAM),disc+struct.pack("<H",NONCE),metas)
  tx=Transaction.new_signed_with_payer([ix],payer.pubkey(),[payer],Hash.from_string(bh))
  encoded=base64.b64encode(bytes(tx)).decode()
  sim=rpc(s,a.local_rpc,"simulateTransaction",[encoded,{"encoding":"base64","sigVerify":True,"commitment":"confirmed"}])
  v=sim.get("value",{})
  results.append({"mode":mode,"error":v.get("err"),"return_data":v.get("returnData"),
    "logs":v.get("logs",[]),"units_consumed":v.get("unitsConsumed"),"context_slot":sim.get("context",{}).get("slot")})
 report={"scope":"local Solana test-validator fork only; simulateTransaction; no transaction submitted",
  "program_id":PROGRAM,"oracle":ORACLE,"chainlink_feed":CHAINLINK,"nonce":NONCE,"local_clock_slot":clock_slot,"local_feed_latest_slot":feed_slot,"local_feed_age_slots":feed_age_slots,
  "requested_age_slots":a.age_slots,"expected_behavior":({"operate":"rejects >600s old feed","liquidate":"accepts <=7200s old feed","both":"fails if either path fails"} if a.age_slots<18000 else {"operate":"rejects >600s old feed","liquidate":"rejects >7200s old feed","both":"fails if either path fails"}),
  "results":results}
 Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(json.dumps(report,indent=2))
 print(json.dumps({"out":a.out,"results":[{"mode":x["mode"],"error":x["error"],"return_data":x["return_data"],"units":x["units_consumed"],"logs_tail":x["logs"][-5:]} for x in results]},indent=2))
 operate=next(x for x in results if x["mode"]=="operate")
 liquidate=next(x for x in results if x["mode"]=="liquidate")
 both=next(x for x in results if x["mode"]=="both")
 # Require the exact intended asymmetry; fail closed if live account timing differs.
 if feed_age_slots < a.age_slots - 10:
  return 1
 if a.age_slots < 18000:
  if operate["error"] is None or liquidate["error"] is not None or both["error"] is None:
   return 1
 else:
  if operate["error"] is None or liquidate["error"] is None or both["error"] is None:
   return 1
 return 0
if __name__=="__main__":sys.exit(main())
