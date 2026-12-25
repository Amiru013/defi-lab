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
       "morpho_flashloan_covers_repay":str(r.get("morpho_flashloan_covers_repay")).lower()=="true"}
  try:
   if not chain_name: raise ValueError(f"Unsupported chain {cid}")
   if cid not in w3_cache: w3_cache[cid]=connect_all(cid)
   providers=w3_cache[cid]
   w3,rpc=providers[0]
   block=int(blocks[str(cid)]["block_number"])
   loan_addr=r["loan_token"]; coll_addr=r["collateral_token"]
   loan_price=best_pair(loan_addr,chain_name,dex_cache)
   coll_price=best_pair(coll_addr,chain_name,dex_cache)
   coll_amount_raw=int(r["onchain_collateral_assets"])
   coll_decimals=int(r["collateral_decimals"])
   underlying=None; conversion_rate=1.0; exit_token=coll_addr
   if coll_price is None and str(r.get("collateral_symbol","")).upper().startswith("PT-"):
    row.update({"exit_route_error":"Pendle PT redemption path is not yet inspected"})
    coll_amount_human=coll_amount_raw/(10**coll_decimals)
   elif coll_price is None:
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
      row.update({"exit_token":underlying,"exit_token_symbol":underlying_symbol,
                  "erc4626_conversion_rate":conversion_rate,"exit_amount":coll_amount_human,
                  "exit_rpc":candidate_rpc})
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
    row.update({"exit_token":coll_addr,"exit_amount":coll_amount_human})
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
    decision=classify_candidate(market_value,repay_usd,oracle_value,row["morpho_flashloan_covers_repay"],max_deviation_pct)
    row.update(decision)
    reasons={
     "NO_FLASHLOAN_CAPACITY":"Morpho token balance is below estimated repayment",
     "NO_COLLATERAL_EXIT_VALUE":"Collateral exit value is zero",
     "ORACLE_MARKET_DEVIATION_HOLD":"Oracle mark materially exceeds current DEX-derived collateral value",
     "UNPROFITABLE_BEFORE_GAS":"Market-derived collateral proceeds do not cover repayment",
     "POSITIVE_BEFORE_GAS_NEEDS_FORK":"Positive indicative margin; gas and exact route still need fork simulation"}
    row["reason"]=reasons[decision["status"]]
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
