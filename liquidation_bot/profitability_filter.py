#!/usr/bin/env python3
"""Indicative, read-only liquidation profitability filter using public DEX token markets."""
from __future__ import annotations
import argparse, csv, json, time
from datetime import datetime, timezone
from pathlib import Path
import requests
from web3 import Web3

CHAIN_NAMES={1:"ethereum",10:"optimism",137:"polygon",8453:"base",42161:"arbitrum"}
RPCS={
  1:["https://ethereum-rpc.publicnode.com","https://eth.llamarpc.com"],
  42161:["https://arbitrum-one-rpc.publicnode.com","https://arbitrum.llamarpc.com","https://arb1.arbitrum.io/rpc","https://arbitrum.drpc.org"],
  8453:["https://base-rpc.publicnode.com","https://base.llamarpc.com"],
  10:["https://optimism-rpc.publicnode.com","https://optimism.llamarpc.com"],
  137:["https://polygon-bor-rpc.publicnode.com","https://polygon.llamarpc.com"],
}
VAULT_ABI=[
 {"type":"function","name":"asset","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"convertToAssets","stateMutability":"view","inputs":[{"name":"shares","type":"uint256"}],"outputs":[{"type":"uint256"}]},
]
ERC20_ABI=[
 {"type":"function","name":"symbol","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
 {"type":"function","name":"decimals","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]},
]
PT_ABI=[
 {"type":"function","name":"SY","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"YT","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"expiry","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]},
 {"type":"function","name":"isExpired","stateMutability":"view","inputs":[],"outputs":[{"type":"bool"}]},
]
YT_ABI=[
 {"type":"function","name":"getPostExpiryData","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"},{"type":"uint256"},{"type":"uint256[]"},{"type":"uint256[]"}]},
]
SY_ABI=[
 {"type":"function","name":"exchangeRate","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]},
 {"type":"function","name":"getTokensOut","stateMutability":"view","inputs":[],"outputs":[{"type":"address[]"}]},
 {"type":"function","name":"previewRedeem","stateMutability":"view","inputs":[{"name":"tokenOut","type":"address"},{"name":"amountSharesToRedeem","type":"uint256"}],"outputs":[{"type":"uint256"}]},
]

def get_json(url):
 try:
  r=requests.get(url,timeout=12,headers={"accept":"application/json","user-agent":"defi-lab-liquidation-bot/0.1"})
  if not r.ok: return {"error":f"HTTP {r.status_code}"}
  return r.json()
 except Exception as e: return {"error":str(e)}

def token_price_from_pair(pair:dict,token_address:str)->float|None:
 base=(pair.get("baseToken") or {}).get("address","").lower()
 quote=(pair.get("quoteToken") or {}).get("address","").lower()
 price_usd=float(pair.get("priceUsd") or 0)
 if base==token_address.lower(): return price_usd
 if quote==token_address.lower():
  price_native=float(pair.get("priceNative") or 0)
  return price_usd/price_native if price_native>0 else None
 return None

def best_pair(token_address:str,chain_name:str,cache:dict)->dict|None:
 key=f"{chain_name}:{token_address.lower()}"
 if key not in cache:
  cache[key]=get_json(f"https://api.dexscreener.com/latest/dex/tokens/{token_address}")
 data=cache[key]
 if not isinstance(data,dict) or data.get("error"): return None
 pairs=[p for p in (data.get("pairs") or []) if p.get("chainId")==chain_name and token_price_from_pair(p,token_address)]
 if not pairs: return None
 pairs.sort(key=lambda p:float((p.get("liquidity") or {}).get("usd") or 0),reverse=True)
 p=pairs[0]
 return {"dex":p.get("dexId"),"pair_address":p.get("pairAddress"),
         "price_usd":token_price_from_pair(p,token_address),
         "price_native":p.get("priceNative"),
         "token_is_base":(p.get("baseToken") or {}).get("address","").lower()==token_address.lower(),
         "liquidity_usd":float((p.get("liquidity") or {}).get("usd") or 0),
         "volume_24h_usd":float((p.get("volume") or {}).get("h24") or 0),
         "base_symbol":(p.get("baseToken") or {}).get("symbol"),
         "quote_symbol":(p.get("quoteToken") or {}).get("symbol")}

def connect_all(chain_id:int):
 providers=[]; errors=[]
 for url in RPCS.get(chain_id,[]):
  try:
   w=Web3(Web3.HTTPProvider(url,request_kwargs={"timeout":15}))
   if chain_id==137:
    from web3.middleware import ExtraDataToPOAMiddleware
    w.middleware_onion.inject(ExtraDataToPOAMiddleware,layer=0)
   if w.is_connected() and int(w.eth.chain_id)==chain_id:
    providers.append((w,url))
  except Exception as e: errors.append(f"{url}: {e}")
 if not providers: raise RuntimeError(f"No public RPC for chain {chain_id}: {errors}")
 return providers

def pendle_pt_to_sy(pt_amount:int,py_index:int)->int:
 if py_index<=0: raise ValueError("invalid Pendle PY index")
 return int(pt_amount)*10**18//int(py_index)

def paraswap_quote(src_token:str,dest_token:str,amount_raw:int,src_decimals:int,dest_decimals:int,chain_id:int)->dict:
 params={"srcToken":src_token,"destToken":dest_token,"amount":str(amount_raw),
         "srcDecimals":int(src_decimals),"destDecimals":int(dest_decimals),
         "side":"SELL","network":int(chain_id),"otherExchangePrices":"true"}
 try:
  response=requests.get("https://api.paraswap.io/prices",params=params,timeout=18,
                        headers={"accept":"application/json","user-agent":"defi-lab-liquidation-bot/0.1"})
  if not response.ok: return {"error":f"HTTP {response.status_code}: {response.text[:300]}"}
  data=response.json()
  route=data.get("priceRoute") or data
  if not route.get("destAmount"): return {"error":str(data)[:500]}
  return {"src_amount_raw":str(route.get("srcAmount",amount_raw)),
          "dest_amount_raw":str(route["destAmount"]),
          "gas_cost_usd":float(route.get("gasCostUSD") or 0),
          "gas_cost":str(route.get("gasCost") or ""),
          "block_number":route.get("blockNumber"),
          "max_impact_reached":route.get("maxImpactReached"),
          "best_route":route.get("bestRoute"),
          "src_usd":route.get("srcUSD"),"dest_usd":route.get("destUSD")}
 except Exception as e: return {"error":str(e)}

def classify_swap_quote(net_after_swap_gas_usd:float,oracle_deviation_pct:float|None,
                        flashloan_sufficient:bool,max_deviation_pct:float=10.0)->str:
 if not flashloan_sufficient: return "NO_FLASHLOAN_CAPACITY"
 if oracle_deviation_pct is not None and oracle_deviation_pct>max_deviation_pct:
  return "ORACLE_MARKET_DEVIATION_HOLD"
 if net_after_swap_gas_usd<=0: return "UNPROFITABLE_AFTER_SWAP_GAS"
 return "POSITIVE_AFTER_SWAP_GAS_NEEDS_FULL_FORK"

def classify_candidate(market_value_usd:float,repay_cost_usd:float,oracle_value_usd:float,
                      flashloan_sufficient:bool,max_deviation_pct:float=10.0)->dict:
 if not flashloan_sufficient:
  return {"status":"NO_FLASHLOAN_CAPACITY","net_before_gas_usd":market_value_usd-repay_cost_usd}
 if market_value_usd<=0:
  return {"status":"NO_COLLATERAL_EXIT_VALUE","net_before_gas_usd":None}
 deviation=((oracle_value_usd/market_value_usd)-1)*100
 net=market_value_usd-repay_cost_usd
 if deviation>max_deviation_pct:
  status="ORACLE_MARKET_DEVIATION_HOLD"
 elif net<=0:
  status="UNPROFITABLE_BEFORE_GAS"
 else:
  status="POSITIVE_BEFORE_GAS_NEEDS_FORK"
 return {"status":status,"oracle_overvaluation_pct":deviation,"net_before_gas_usd":net}

def run_filter(rows,blocks,max_deviation_pct=10.0):
 dex_cache={}; w3_cache={}; output=[]; errors=[]
 for r in rows:
  if r.get("status")!="ONCHAIN_LIQUIDATABLE": continue
  cid=int(r["chain_id"]); chain_name=CHAIN_NAMES.get(cid)
  row={"chain_id":cid,"market_id":r["market_id"],"borrower_address":r["borrower_address"],
       "verification_block":r.get("verification_block"),"health_factor":r.get("health_factor"),
       "loan_symbol":r.get("loan_symbol"),"collateral_symbol":r.get("collateral_symbol"),
       "oracle_debt_value_loan_raw":r.get("collateral_value_loan_assets_raw"),
       "repaid_assets":r.get("repaid_assets"),"morpho_flashloan_balance":r.get("morpho_flashloan_balance"),
       "morpho_flashloan_covers_repay":str(r.get("morpho_flashloan_covers_repay")).lower()=="true",
       "loan_token":r.get("loan_token")}
  try:
   if not chain_name: raise ValueError(f"Unsupported chain {cid}")
   block=int(blocks[str(cid)]["block_number"])
   loan_addr=r["loan_token"]; coll_addr=r["collateral_token"]
   loan_price=best_pair(loan_addr,chain_name,dex_cache)
   coll_price=best_pair(coll_addr,chain_name,dex_cache)
   coll_amount_raw=int(r["onchain_collateral_assets"])
   coll_decimals=int(r["collateral_decimals"])
   underlying=None; conversion_rate=1.0; exit_token=coll_addr; exit_decimals=coll_decimals
   if coll_price is None and str(r.get("collateral_symbol","")).upper().startswith("PT-"):
    if cid not in w3_cache: w3_cache[cid]=connect_all(cid)
    providers=w3_cache[cid]
    pt_result=None; pt_error=None
    for candidate_w3,candidate_rpc in providers:
     try:
      pt=candidate_w3.eth.contract(address=Web3.to_checksum_address(coll_addr),abi=PT_ABI)
      sy_addr=pt.functions.SY().call(block_identifier=block)
      yt_addr=pt.functions.YT().call(block_identifier=block)
      expiry=int(pt.functions.expiry().call(block_identifier=block))
      expired=bool(pt.functions.isExpired().call(block_identifier=block))
      if not expired: raise ValueError("Pendle PT has not expired at pinned block")
      yt=candidate_w3.eth.contract(address=Web3.to_checksum_address(yt_addr),abi=YT_ABI)
      index_source="post_expiry_snapshot"
      try:
       post=yt.functions.getPostExpiryData().call(block_identifier=block)
       py_index=int(post[0])
      except Exception:
       sy_tmp=candidate_w3.eth.contract(address=Web3.to_checksum_address(sy_addr),abi=SY_ABI)
       py_index=int(sy_tmp.functions.exchangeRate().call(block_identifier=block))
       index_source="current_sy_exchange_rate_fallback"
      sy_amount=pendle_pt_to_sy(coll_amount_raw,py_index)
      sy=candidate_w3.eth.contract(address=Web3.to_checksum_address(sy_addr),abi=SY_ABI)
      tokens_out=sy.functions.getTokensOut().call(block_identifier=block)
      priced=[]
      for token_out in tokens_out:
       try:
        token_out_amount=int(sy.functions.previewRedeem(token_out,sy_amount).call(block_identifier=block))
        if token_out_amount<=0: continue
        token_contract=candidate_w3.eth.contract(address=Web3.to_checksum_address(token_out),abi=ERC20_ABI)
        token_decimals=int(token_contract.functions.decimals().call(block_identifier=block))
        token_symbol=token_contract.functions.symbol().call(block_identifier=block)
        pair=best_pair(token_out,chain_name,dex_cache)
        if pair:
         priced.append({"token":token_out,"symbol":token_symbol,"decimals":token_decimals,
                        "amount_raw":token_out_amount,"amount":token_out_amount/(10**token_decimals),
                        "pair":pair,"rpc":candidate_rpc})
       except Exception:
        continue
      pt_result={"pt_sy":sy_addr,"pt_yt":yt_addr,"pt_expiry":expiry,"pt_is_expired":expired,
                 "py_index":py_index,"py_index_source":index_source,"sy_amount_raw":sy_amount,
                 "priced_outputs":priced}
      break
     except Exception as e:
      pt_error=e
      msg=str(e).lower()
      if any(x in msg for x in ["403","forbidden","429","timeout","connection"]): continue
      break
    if pt_result:
     row["pendle_redemption"]=pt_result
     if pt_result["priced_outputs"]:
      best=max(pt_result["priced_outputs"],key=lambda x:x["pair"]["liquidity_usd"])
      exit_token=best["token"]; coll_amount_human=best["amount"]; coll_price=best["pair"]
      exit_decimals=best["decimals"]
      row.update({"exit_token":exit_token,"exit_token_symbol":best["symbol"],
                  "exit_token_decimals":exit_decimals,"exit_amount":coll_amount_human,
                  "exit_route":"PT -> SY -> "+best["symbol"],"exit_rpc":best["rpc"]})
     else:
      coll_amount_human=0
      row.update({"exit_route_error":"PT redeemed to SY, but no SY output token has a DEX USD market"})
    else:
     coll_amount_human=0
     row.update({"exit_route_error":str(pt_error) if pt_error else "Pendle PT redemption inspection failed"})
   elif coll_price is None:
    if cid not in w3_cache: w3_cache[cid]=connect_all(cid)
    providers=w3_cache[cid]
    last_error=None; converted_ok=False
    for candidate_w3,candidate_rpc in providers:
     try:
      vault=candidate_w3.eth.contract(address=Web3.to_checksum_address(coll_addr),abi=VAULT_ABI)
      underlying=vault.functions.asset().call(block_identifier=block)
      underlying_amount=int(vault.functions.convertToAssets(coll_amount_raw).call(block_identifier=block))
      underlying_contract=candidate_w3.eth.contract(address=Web3.to_checksum_address(underlying),abi=ERC20_ABI)
      underlying_decimals=int(underlying_contract.functions.decimals().call(block_identifier=block))
      underlying_symbol=underlying_contract.functions.symbol().call(block_identifier=block)
      conversion_rate=underlying_amount/coll_amount_raw if coll_amount_raw else 0
      exit_token=underlying
      coll_amount_human=underlying_amount/(10**underlying_decimals)
      coll_price=best_pair(underlying,chain_name,dex_cache)
      exit_decimals=underlying_decimals
      row.update({"exit_token":underlying,"exit_token_symbol":underlying_symbol,
                  "exit_token_decimals":exit_decimals,"erc4626_conversion_rate":conversion_rate,
                  "exit_amount":coll_amount_human,"exit_rpc":candidate_rpc})
      converted_ok=True
      break
     except Exception as e:
      last_error=e
      msg=str(e).lower()
      if any(x in msg for x in ["403","forbidden","429","timeout","connection"]):
       continue
      break
    if not converted_ok:
     row.update({"exit_route_error":str(last_error)})
     coll_amount_human=coll_amount_raw/(10**coll_decimals)
   else:
    coll_amount_human=coll_amount_raw/(10**coll_decimals)
    row.update({"exit_token":coll_addr,"exit_token_decimals":exit_decimals,"exit_amount":coll_amount_human})
   row["collateral_market_pair"]=coll_price
   row["loan_market_pair"]=loan_price
   if coll_price is None:
    row.update({"status":"NO_COLLATERAL_EXIT_PRICE","reason":"No direct DEX price or recognized ERC4626 underlying price; token-specific redemption route remains unverified"})
   elif loan_price is None:
    row.update({"status":"NO_LOAN_TOKEN_USD_PRICE","reason":"No DEX USD reference for loan token"})
   else:
    market_value=coll_amount_human*float(coll_price["price_usd"])
    repay_usd=float(r["repaid_assets"])*float(loan_price["price_usd"])
    oracle_value=(int(r["collateral_value_loan_assets_raw"])/(10**int(r["loan_decimals"])))*float(loan_price["price_usd"])
    deviation=((oracle_value/market_value)-1)*100 if market_value>0 else None
    net_before_gas=market_value-repay_usd
    row.update({"market_collateral_value_usd":market_value,"repay_cost_usd":repay_usd,
                "oracle_collateral_value_usd":oracle_value,"oracle_overvaluation_pct":deviation,
                "net_before_gas_usd":net_before_gas,
                "flashloan_capacity_sufficient":row["morpho_flashloan_covers_repay"]})
    quote=paraswap_quote(exit_token,loan_addr,int(coll_amount_human*(10**exit_decimals)),
                         exit_decimals,int(r["loan_decimals"]),cid)
    row["paraswap_quote"]=quote
    if quote.get("dest_amount_raw"):
     swap_output_loan=float(quote["dest_amount_raw"])/(10**int(r["loan_decimals"]))
     swap_output_usd=swap_output_loan*float(loan_price["price_usd"])
     swap_gas_usd=float(quote.get("gas_cost_usd") or 0)
     net_after_swap_gas=swap_output_usd-repay_usd-swap_gas_usd
     row.update({"swap_output_loan_assets":swap_output_loan,"swap_output_usd":swap_output_usd,
                 "paraswap_gas_cost_usd":swap_gas_usd,"net_after_swap_gas_usd":net_after_swap_gas})
     final_status=classify_swap_quote(net_after_swap_gas,deviation,row["morpho_flashloan_covers_repay"],max_deviation_pct)
    else:
     final_status="ORACLE_MARKET_DEVIATION_HOLD" if deviation is not None and deviation>max_deviation_pct else "NO_AGGREGATOR_SWAP_ROUTE"
    row["status"]=final_status
    reasons={
     "NO_FLASHLOAN_CAPACITY":"Morpho token balance is below estimated repayment",
     "ORACLE_MARKET_DEVIATION_HOLD":"Oracle mark materially exceeds current DEX-derived collateral value",
     "UNPROFITABLE_AFTER_SWAP_GAS":"Aggregator swap output does not cover repayment plus swap gas",
     "POSITIVE_AFTER_SWAP_GAS_NEEDS_FULL_FORK":"Positive after swap quote gas only; liquidation and callback gas still require fork simulation",
     "NO_AGGREGATOR_SWAP_ROUTE":"ParaSwap did not return an executable price route for the collateral-to-loan-token swap"}
    row["reason"]=reasons[final_status]
  except Exception as e:
   row.update({"status":"FILTER_ERROR","error":str(e)})
   errors.append({"chain_id":cid,"market_id":r.get("market_id"),"error":str(e)})
  output.append(row)
 return output,errors

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument("--health-csv",default="artifacts/liquidation/morpho/morpho_onchain_health.csv")
 p.add_argument("--health-json",default="artifacts/liquidation/morpho/morpho_onchain_health.json")
 p.add_argument("--out-dir",default="artifacts/liquidation/profitability")
 p.add_argument("--max-oracle-deviation-pct",type=float,default=10.0)
 a=p.parse_args()
 with open(a.health_csv,newline="",encoding="utf-8-sig") as f: rows=list(csv.DictReader(f))
 report=json.loads(Path(a.health_json).read_text(encoding="utf-8"))
 results,errors=run_filter(rows,report["pinned_blocks"],a.max_oracle_deviation_pct)
 out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
 fields=sorted({k for x in results for k in x})
 with (out/"morpho_profitability_filter.csv").open("w",newline="",encoding="utf-8") as f:
  w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(results)
 summary={"checked_at":datetime.now(timezone.utc).isoformat(),"status":"partial" if errors else "success",
  "candidates":len(results),"statuses":{},"errors":errors,
  "limitations":["DexScreener token prices are indicative, not a firm execution quote.",
   "This stage does not include gas, swap fees, price impact from an exact route, or a forked liquidation call.",
   "ERC4626 conversion is read on-chain at the pinned block; the underlying DEX price is fetched live and is not block-aligned.",
   "A positive result is not executable until an exact swap quote and fork simulation pass."]}
 for x in results: summary["statuses"][x["status"]]=summary["statuses"].get(x["status"],0)+1
 (out/"morpho_profitability_filter.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
 print(json.dumps(summary,indent=2))
 for x in results: print(json.dumps(x,indent=2))
 return 0 if results else 2

if __name__=="__main__": raise SystemExit(main())
