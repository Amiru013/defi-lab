#!/usr/bin/env python3
"""Paginate Morpho Blue borrower index and verify every discovered address on a pinned local fork.

The Morpho API is weakly consistent and latest-state indexed. This tool therefore
reports indexer coverage and pinned-fork verification separately; it never claims
a historical, snapshot-complete borrower census. It performs eth_call only.
"""
import argparse, json, os, sys, hashlib
from datetime import datetime, timezone
from decimal import Decimal, getcontext
import requests
from Crypto.Hash import keccak

getcontext().prec = 70
MORPHO = "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb"
MARKETS = {
 "morpho-base-usde-usdc": {"chain_id":8453,"market_id":"0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354","loan_symbol":"USDC"},
 "morpho-susds-usdt": {"chain_id":1,"market_id":"0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96","loan_symbol":"USDT"}
}
def sel(s):
 h=keccak.new(digest_bits=256); h.update(s.encode()); return h.hexdigest()[:8]
def aw(a): return a.lower().replace("0x","").rjust(64,"0")
def words(raw):
 h=raw[2:] if raw.startswith("0x") else raw
 return [int(h[i:i+64],16) for i in range(0,len(h),64) if len(h[i:i+64])==64]
def addr(n): return "0x"+f"{n:064x}"[-40:]
class RPC:
 def __init__(self,url): self.url=url; self.i=0
 def call(self,m,p):
  self.i+=1; q=requests.post(self.url,json={"jsonrpc":"2.0","id":self.i,"method":m,"params":p},timeout=30); q.raise_for_status(); j=q.json()
  if j.get("error"): raise RuntimeError(f"{m}: {j['error']}")
  return j["result"]
 def eth_call(self,to,data): return self.call("eth_call",[{"to":to,"data":data},"latest"])
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--rpc",required=True); ap.add_argument("--target",choices=MARKETS,required=True)
 ap.add_argument("--out",required=True); ap.add_argument("--page-size",type=int,default=1000)
 ap.add_argument("--max-pages",type=int,default=1000)
 a=ap.parse_args(); cfg=MARKETS[a.target]; r=RPC(a.rpc)
 chain=int(r.call("eth_chainId",[]),16)
 if chain!=cfg["chain_id"]: raise RuntimeError(f"wrong chain: expected {cfg['chain_id']}, got {chain}")
 bh=r.call("eth_blockNumber",[]); block=int(bh,16); b=r.call("eth_getBlockByNumber",[bh,False])
 market=cfg["market_id"]; params=words(r.eth_call(MORPHO,"0x"+sel("idToMarketParams(bytes32)")+market[2:]))
 if len(params)<5: raise RuntimeError("market params decode failed")
 loan,collateral,oracle,irm,lltv=addr(params[0]),addr(params[1]),addr(params[2]),addr(params[3]),params[4]
 state=words(r.eth_call(MORPHO,"0x"+sel("market(bytes32)")+market[2:]))
 if len(state)<6: raise RuntimeError("market state decode failed")
 price=words(r.eth_call(oracle,"0x"+sel("price()")))[0]
 api_url=f"https://api.morpho.org/v0/blue/markets/{chain}:{market}/borrow-positions"
 cursor=None; rows=[]; cursors=set(); pages=0; indexed_blocks=[]; errors=[]
 while True:
  if pages>=a.max_pages: errors.append("max_pages_reached"); break
  query={"limit":a.page_size}
  if cursor: query["cursor"]=cursor
  resp=requests.get(api_url,params=query,timeout=45); resp.raise_for_status(); payload=resp.json()
  pages+=1
  if payload.get("last_indexed_block") is not None: indexed_blocks.append(str(payload["last_indexed_block"]))
  batch=payload.get("data",[])
  rows.extend(batch)
  nxt=payload.get("cursor")
  if not nxt: break
  if nxt in cursors: errors.append("cursor_cycle_detected"); break
  cursors.add(nxt); cursor=nxt
 unique={}
 for row in rows:
  who=(row.get("borrower_address") or "").lower()
  if who: unique[who]=row
 total_borrow_assets,total_borrow_shares=int(state[2]),int(state[3])
 denom=total_borrow_shares+10**6; numer=total_borrow_assets+1
 verified=[]; read_errors=[]
 for who,row in unique.items():
  try:
   p=words(r.eth_call(MORPHO,"0x"+sel("position(bytes32,address)")+market[2:]+aw(who)))
   if len(p)<3: raise RuntimeError("position decode short")
   borrow_shares,collateral_assets=int(p[1]),int(p[2])
   if borrow_shares==0: continue
   debt=(borrow_shares*numer+denom-1)//denom
   collateral_value=collateral_assets*price//10**36
   capacity=collateral_value*lltv//10**18
   hf=capacity*10**18//debt if debt else 0
   verified.append({"borrower":who,"borrow_shares_raw":str(borrow_shares),"debt_assets_raw":str(debt),"collateral_assets_raw":str(collateral_assets),"health_factor_wad":str(hf),"below_hf_1":hf<10**18,"debt_capacity_raw":str(capacity),"indexer_borrow_assets_raw":row.get("borrow_assets")})
  except Exception as e: read_errors.append({"borrower":who,"error":str(e)})
 verified.sort(key=lambda x:int(x["health_factor_wad"]))
 sum_shares=sum(int(x["borrow_shares_raw"]) for x in verified)
 shocks=[]
 for bps in [-100,-500,-1000,-2000]:
  affected=0; deficit=0
  for x in verified:
   stressed=int(x["debt_capacity_raw"])*(10000+bps)//10000
   debt=int(x["debt_assets_raw"])
   if stressed<debt: affected+=1; deficit+=debt-stressed
  shocks.append({"synthetic_collateral_price_shock_bps":bps,"positions_below_hf1":affected,"debt_capacity_deficit_raw":str(deficit)})
 result={"schema":"round6-morpho-full-borrower-scan-v1","target":a.target,"checked_at_utc":datetime.now(timezone.utc).isoformat(),"chain_id":chain,"fork_block":block,"fork_block_hash":b.get("hash"),"fork_block_timestamp":int(b.get("timestamp","0x0"),16),"market_id":market,"market_params":{"loan_token":loan,"collateral_token":collateral,"oracle":oracle,"irm":irm,"lltv_wad":str(lltv)},"market_state":{"total_supply_assets_raw":str(state[0]),"total_supply_shares_raw":str(state[1]),"total_borrow_assets_raw":str(total_borrow_assets),"total_borrow_shares_raw":str(total_borrow_shares),"available_cash_raw":str(max(0,int(state[0])-int(state[2]))),"last_update":str(state[4]),"fee_wad":str(state[5]),"oracle_price_raw":str(price)},"indexer":{"endpoint":api_url,"pages_read":pages,"raw_rows":len(rows),"unique_borrowers":len(unique),"last_indexed_block_values":sorted(set(indexed_blocks)),"pagination_complete":not errors and bool(rows or not cursor),"errors":errors,"consistency_warning":"Morpho documents this endpoint as weakly consistent latest-indexed data, not a historical snapshot. Every returned address is re-read at the pinned fork block; borrowers absent from the latest index may be missing from the historical set."},"pinned_fork_verification":{"nonzero_borrow_positions":len(verified),"read_errors":len(read_errors),"sum_verified_borrow_shares_raw":str(sum_shares),"market_total_borrow_shares_raw":str(total_borrow_shares),"share_coverage_ratio":str(Decimal(sum_shares)/Decimal(total_borrow_shares)) if total_borrow_shares else None,"minimum_health_factor_wad":verified[0]["health_factor_wad"] if verified else None,"positions_below_hf1":sum(1 for x in verified if x["below_hf_1"]),"positions":verified,"read_errors_detail":read_errors},"synthetic_sensitivity_only":shocks,"safety":{"rpc_methods":["eth_chainId","eth_blockNumber","eth_getBlockByNumber","eth_call"],"transactions_submitted":0,"signers_used":0,"state_mutations":0,"pnl_claimed":False},"verdict":"FULL_INDEX_PAGINATION_AND_PINNED_ADDRESS_RECHECK_COMPLETE" if not errors and not read_errors else "PARTIAL_SCAN_REQUIRES_REVIEW"}
 os.makedirs(os.path.dirname(a.out) or ".",exist_ok=True)
 with open(a.out,"w") as f: json.dump(result,f,indent=2)
 summary={"indexed_addresses":len(unique),"verified_nonzero_positions":len(verified),"read_errors":len(read_errors),"pages":pages,"market_total_borrow_shares_raw":str(total_borrow_shares),"verified_borrow_share_coverage":str(Decimal(sum_shares)/Decimal(total_borrow_shares)) if total_borrow_shares else None,"minimum_health_factor_wad":verified[0]["health_factor_wad"] if verified else None,"positions_below_hf1_at_pinned_price":sum(1 for x in verified if x["below_hf_1"]),"synthetic_sensitivity_only":shocks}
 print(json.dumps({"scan_summary":summary,"indexer":result["indexer"],"market_state":result["market_state"],"safety":result["safety"],"verdict":result["verdict"]},indent=2))
 if errors or read_errors: sys.exit(2)
if __name__=="__main__":
 try: main()
 except Exception as e: print(json.dumps({"status":"SCAN_ERROR","error":str(e)},indent=2),file=sys.stderr); sys.exit(2)
