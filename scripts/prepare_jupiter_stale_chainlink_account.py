#!/usr/bin/env python3
"""Create a local-only Chainlink feed fixture whose transmission is older than operate but newer than liquidation limits."""
import argparse,base64,json,sys
from pathlib import Path
import requests

FEED="CH31Xns5z3M1cTAbKW34jcxPPciazARpijcHj9rxtemt"
def rpc(s,url,method,params):
 r=s.post(url,json={"jsonrpc":"2.0","id":1,"method":method,"params":params},timeout=(8,45));r.raise_for_status()
 j=r.json()
 if j.get("error"):raise RuntimeError(j["error"])
 return j["result"]
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--rpc",default="https://api.mainnet-beta.solana.com")
 ap.add_argument("--out",default="artifacts/round8/jupiter/chainlink_stale_account.json")
 ap.add_argument("--slot-out",default="artifacts/round8/jupiter/local_base_slot.txt")
 ap.add_argument("--age-slots",type=int,default=2000)
 a=ap.parse_args()
 if a.age_slots<1503:raise SystemExit("age-slots must exceed 600s at 400ms/slot")
 s=requests.Session()
 info=rpc(s,a.rpc,"getAccountInfo",[FEED,{"encoding":"base64","commitment":"finalized"}])["value"]
 if not info:raise RuntimeError("Chainlink feed account not found")
 raw=bytearray(base64.b64decode(info["data"][0]))
 if len(raw)<248:raise RuntimeError(f"Unexpected Chainlink account length {len(raw)}")
 live_length=int.from_bytes(raw[148:152],"little")
 live_cursor=int.from_bytes(raw[152:156],"little")
 if live_length<1 or 200+live_length*48>len(raw):raise RuntimeError("Invalid live ring buffer bounds")
 index=(live_cursor+live_length-1)%live_length
 offset=200+index*48
 original_slot=int.from_bytes(raw[offset:offset+8],"little")
 finalized_slot=rpc(s,a.rpc,"getSlot",[{"commitment":"finalized"}])
 base_slot=max(original_slot,finalized_slot)
 modified_slot=base_slot-a.age_slots
 raw[offset:offset+8]=modified_slot.to_bytes(8,"little")
 modified_timestamp=1
 raw[offset+8:offset+12]=modified_timestamp.to_bytes(4,"little")
 value=dict(info)
 value["data"]=[base64.b64encode(raw).decode(),"base64"]
 out={"pubkey":FEED,"account":value}
 Path(a.out).parent.mkdir(parents=True,exist_ok=True)
 Path(a.out).write_text(json.dumps(out,indent=2))
 Path(a.slot_out).write_text(str(base_slot))
 print(json.dumps({"feed":FEED,"account_owner":info["owner"],"data_length":len(raw),
  "original_transmission_slot":original_slot,"finalized_slot":finalized_slot,
  "base_slot":base_slot,"modified_local_only_transmission_slot":modified_slot,"modified_local_only_timestamp":modified_timestamp,
  "age_slots":a.age_slots,"age_seconds":a.age_slots*0.4,
  "out":a.out,"slot_out":a.slot_out},indent=2))
if __name__=="__main__":main()
