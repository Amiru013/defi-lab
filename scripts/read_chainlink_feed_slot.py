#!/usr/bin/env python3
"""Read the latest Chainlink Solana v2 transmission slot from a live feed account."""
import argparse,base64,json,requests,sys
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--rpc",default="https://api.mainnet-beta.solana.com")
 ap.add_argument("--feed",default="CH31Xns5z3M1cTAbKW34jcxPPciazARpijcHj9rxtemt")
 a=ap.parse_args()
 r=requests.post(a.rpc,json={"jsonrpc":"2.0","id":1,"method":"getAccountInfo","params":[a.feed,{"encoding":"base64","commitment":"finalized"}]},timeout=(8,45))
 r.raise_for_status(); j=r.json()
 if j.get("error"):raise RuntimeError(j["error"])
 v=j["result"]["value"]
 if not v:raise RuntimeError("Chainlink feed account not found")
 raw=base64.b64decode(v["data"][0])
 if len(raw)<248:raise RuntimeError(f"Unexpected Chainlink feed length {len(raw)}")
 live_length=int.from_bytes(raw[148:152],"little")
 live_cursor=int.from_bytes(raw[152:156],"little")
 if live_length<1 or 200+live_length*48>len(raw):raise RuntimeError("Invalid Chainlink live ring buffer bounds")
 index=(live_cursor+live_length-1)%live_length
 off=200+index*48
 latest_slot=int.from_bytes(raw[off:off+8],"little")
 timestamp=int.from_bytes(raw[off+8:off+12],"little")
 answer=int.from_bytes(raw[off+16:off+32],"little",signed=True)
 print(json.dumps({"feed":a.feed,"account_owner":v["owner"],"account_data_length":len(raw),
  "live_length":live_length,"live_cursor":live_cursor,"latest_round_slot":latest_slot,
  "latest_round_timestamp":timestamp,"latest_round_answer":str(answer)},indent=2))
 print(latest_slot)
if __name__=="__main__":main()
