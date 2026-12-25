#!/usr/bin/env python3
"""Read-only inspection of a Morpho market oracle, its ERC4626 conversion, and public market references."""
from __future__ import annotations
import argparse, json, hashlib
from datetime import datetime, timezone
from pathlib import Path
import requests
from web3 import Web3

RPC="https://ethereum-rpc.publicnode.com"
ORACLE="0xDdFF4aCd31d0e1D3943dD2C3F07cC3a2Aa899e74"
COLLATERAL="0x1202F5C7b4B9E47a1A484E8B270be34dbbC75055"
LOAN="0x00000000eFE302BEAA2b3e6e1b18d08D69a9012a"
USR="0x66a1E37c9b0eAddca17d3662D6c05F4DECf3e110"
ORACLE_ABI=[{"type":"function","name":"price","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]}]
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
  r=requests.get(url,timeout=12,headers={"accept":"application/json"})
  if r.ok:
   try: return {"status":r.status_code,"data":r.json()}
   except Exception: return {"status":r.status_code,"text":r.text[:1000]}
  return {"status":r.status_code,"error":r.text[:500]}
 except Exception as e: return {"error":str(e)}

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument("--block",type=int,default=26707394)
 p.add_argument("--out",default="artifacts/liquidation/morpho/morpho_oracle_inspection.json")
 a=p.parse_args()
 w3=Web3(Web3.HTTPProvider(RPC,request_kwargs={"timeout":20}))
 if not w3.is_connected() or int(w3.eth.chain_id)!=1: raise RuntimeError("Ethereum public RPC unavailable or wrong chain")
 block=a.block or max(0,int(w3.eth.block_number)-5)
 ts=int(w3.eth.get_block(block)["timestamp"])
 oracle_addr=Web3.to_checksum_address(ORACLE)
 code=w3.eth.get_code(oracle_addr,block_identifier=block)
 if not code: raise RuntimeError("Oracle contract has no code at pinned block")
 oracle=w3.eth.contract(address=oracle_addr,abi=ORACLE_ABI)
 price=int(oracle.functions.price().call(block_identifier=block))
 collateral=w3.eth.contract(address=Web3.to_checksum_address(COLLATERAL),abi=VAULT_ABI+ERC20_ABI)
 loan=w3.eth.contract(address=Web3.to_checksum_address(LOAN),abi=ERC20_ABI)
 underlying=collateral.functions.asset().call(block_identifier=block)
 sample=10**18
 converted=int(collateral.functions.convertToAssets(sample).call(block_identifier=block))
 collateral_decimals=int(collateral.functions.decimals().call(block_identifier=block))
 loan_decimals=int(loan.functions.decimals().call(block_identifier=block))
 collateral_symbol=collateral.functions.symbol().call(block_identifier=block)
 loan_symbol=loan.functions.symbol().call(block_identifier=block)
 underlying_token=w3.eth.contract(address=Web3.to_checksum_address(underlying),abi=ERC20_ABI)
 underlying_symbol=underlying_token.functions.symbol().call(block_identifier=block)
 underlying_decimals=int(underlying_token.functions.decimals().call(block_identifier=block))
 implied_rate=price/(10**(36+loan_decimals-collateral_decimals))
 wrapper_rate=converted/sample
 code_hash=Web3.keccak(code).hex()
 oracle_getters={}
 getter_abi=[
  ("BASE_VAULT","address"),("BASE_VAULT_CONVERSION_SAMPLE","uint256"),
  ("QUOTE_VAULT","address"),("QUOTE_VAULT_CONVERSION_SAMPLE","uint256"),
  ("BASE_FEED_1","address"),("BASE_FEED_2","address"),
  ("QUOTE_FEED_1","address"),("QUOTE_FEED_2","address"),("SCALE_FACTOR","uint256")]
 for name,typ in getter_abi:
  abi=[{"type":"function","name":name,"stateMutability":"view","inputs":[],"outputs":[{"type":typ}]}]
  try:
   c=w3.eth.contract(address=oracle_addr,abi=abi)
   oracle_getters[name]=c.functions[name]().call(block_identifier=block)
  except Exception as e: oracle_getters[name]={"error":str(e)}
 morpho_api=get_json(f"https://api.morpho.org/v0/oracles/1:{ORACLE}/state")
 sourcify_full=get_json(f"https://sourcify.dev/server/v2/contract/1/{ORACLE}?fields=sources,metadata,abi")
 sourcify_partial={"note":"Sourcify API v2 reports match type from the same contract lookup; there is no separate legacy partial-match endpoint."}
 blockscout=get_json(f"https://eth.blockscout.com/api/v2/smart-contracts/{ORACLE}")
 dex_usr=get_json(f"https://api.dexscreener.com/latest/dex/tokens/{USR}")
 dex_wstusr=get_json(f"https://api.dexscreener.com/latest/dex/tokens/{COLLATERAL}")
 def pair_summary(result):
  data=(result or {}).get("data") or result or {}
  pairs=data.get("pairs") or []
  selected=[]
  for x in pairs:
   if x.get("chainId")!="ethereum": continue
   selected.append({"dex":x.get("dexId"),"pair_address":x.get("pairAddress"),
    "base":x.get("baseToken"),"quote":x.get("quoteToken"),
    "price_usd":x.get("priceUsd"),"liquidity_usd":(x.get("liquidity") or {}).get("usd"),
    "volume_24h_usd":(x.get("volume") or {}).get("h24")})
  selected.sort(key=lambda x:float(x.get("liquidity_usd") or 0),reverse=True)
  return selected[:10]
 report={"checked_at":datetime.now(timezone.utc).isoformat(),"chain_id":1,"block_number":block,"block_timestamp":ts,
  "market_id":"0x010e577cd5d40210ae600cd877710c252a26afd7b50b1280642c76c4612bd6df",
  "oracle_address":ORACLE,"oracle_runtime_code_hash":code_hash,
  "oracle_price_raw":str(price),"oracle_price_human":implied_rate,
  "loan_token":{"address":LOAN,"symbol":loan_symbol,"decimals":loan_decimals},
  "collateral_token":{"address":COLLATERAL,"symbol":collateral_symbol,"decimals":collateral_decimals},
  "erc4626_underlying":{"address":underlying,"symbol":underlying_symbol,"decimals":underlying_decimals,
   "conversion_sample_shares_raw":str(sample),"conversion_sample_assets_raw":str(converted),
   "underlying_assets_per_wstusr":wrapper_rate},
  "oracle_implied_loan_units_per_collateral":implied_rate,
  "oracle_to_wrapper_rate_ratio":implied_rate/wrapper_rate if wrapper_rate else None,
  "oracle_v2_immutable_getters":oracle_getters,
  "source_discovery":{"morpho_api":morpho_api,"sourcify_full_match":sourcify_full,
   "sourcify_partial_match":sourcify_partial,"blockscout":blockscout},
  "dexscreener":{"usr_top_ethereum_pairs":pair_summary(dex_usr),"wstusr_top_ethereum_pairs":pair_summary(dex_wstusr)},
  "interpretation":"If the oracle price matches the ERC4626 share-to-underlying conversion while no underlying USD feed is present, the oracle may be treating USR as $1. Confirm this from oracle source/config and a live executable sell quote before using it for liquidation profitability."}
 out=Path(a.out); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(report,indent=2),encoding="utf-8")
 print(json.dumps(report,indent=2))

if __name__=="__main__": main()
