#!/usr/bin/env python3
"""Read-only inspection of a Morpho ChainlinkOracleV2 deployment and its ERC4626/feed assumptions."""
from __future__ import annotations
import argparse, json
from datetime import datetime, timezone
from web3 import Web3

RPC="https://ethereum-rpc.publicnode.com"
ORACLE="0xDdFF4aCd31d0e1D3943dD2C3F07cC3a2Aa899e74"
EXPECTED_COLLATERAL="0x1202F5C7b4B9E47a1A484E8B270be34dbbC75055"
EXPECTED_LOAN="0x00000000eFE302BEAA2b3e6e1b18d08D69a9012a"
ORACLE_ABI=[
 {"type":"function","name":"price","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]},
 {"type":"function","name":"BASE_VAULT","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"BASE_VAULT_CONVERSION_SAMPLE","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]},
 {"type":"function","name":"QUOTE_VAULT","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"QUOTE_VAULT_CONVERSION_SAMPLE","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]},
 {"type":"function","name":"BASE_FEED_1","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"BASE_FEED_2","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"QUOTE_FEED_1","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"QUOTE_FEED_2","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"SCALE_FACTOR","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]},
]
VAULT_ABI=[
 {"type":"function","name":"asset","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"convertToAssets","stateMutability":"view","inputs":[{"name":"shares","type":"uint256"}],"outputs":[{"type":"uint256"}]},
]
FEED_ABI=[
 {"type":"function","name":"decimals","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]},
 {"type":"function","name":"description","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
 {"type":"function","name":"latestRoundData","stateMutability":"view","inputs":[],"outputs":[{"type":"uint80"},{"type":"int256"},{"type":"uint256"},{"type":"uint256"},{"type":"uint80"}]},
]
ERC20_ABI=[
 {"type":"function","name":"symbol","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
 {"type":"function","name":"decimals","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]},
]

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument("--block",type=int,default=0,help="Pinned Ethereum block; default latest-5")
 p.add_argument("--out",default="artifacts/liquidation/morpho/morpho_oracle_inspection.json")
 a=p.parse_args()
 w3=Web3(Web3.HTTPProvider(RPC,request_kwargs={"timeout":20}))
 if not w3.is_connected() or int(w3.eth.chain_id)!=1: raise RuntimeError("Ethereum public RPC unavailable or wrong chain")
 block=a.block or max(0,int(w3.eth.block_number)-5)
 ts=int(w3.eth.get_block(block)["timestamp"])
 oracle_addr=Web3.to_checksum_address(ORACLE)
 oracle=w3.eth.contract(address=oracle_addr,abi=ORACLE_ABI)
 code=w3.eth.get_code(oracle_addr,block_identifier=block)
 if not code: raise RuntimeError("Oracle contract has no code at pinned block")
 values={
  "price_raw":int(oracle.functions.price().call(block_identifier=block)),
  "base_vault":oracle.functions.BASE_VAULT().call(block_identifier=block),
  "base_vault_conversion_sample":int(oracle.functions.BASE_VAULT_CONVERSION_SAMPLE().call(block_identifier=block)),
  "quote_vault":oracle.functions.QUOTE_VAULT().call(block_identifier=block),
  "quote_vault_conversion_sample":int(oracle.functions.QUOTE_VAULT_CONVERSION_SAMPLE().call(block_identifier=block)),
  "base_feed_1":oracle.functions.BASE_FEED_1().call(block_identifier=block),
  "base_feed_2":oracle.functions.BASE_FEED_2().call(block_identifier=block),
  "quote_feed_1":oracle.functions.QUOTE_FEED_1().call(block_identifier=block),
  "quote_feed_2":oracle.functions.QUOTE_FEED_2().call(block_identifier=block),
  "scale_factor":int(oracle.functions.SCALE_FACTOR().call(block_identifier=block)),
 }
 feeds={}
 for key in ["base_feed_1","base_feed_2","quote_feed_1","quote_feed_2"]:
  addr=values[key]
  if int(addr,16)==0:
   feeds[key]={"address":addr,"assumed_price_raw":1,"assumption":"zero feed address => price fixed at 1"}
  else:
   f=w3.eth.contract(address=Web3.to_checksum_address(addr),abi=FEED_ABI)
   rd=f.functions.latestRoundData().call(block_identifier=block)
   feeds[key]={"address":addr,"description":f.functions.description().call(block_identifier=block),
               "decimals":int(f.functions.decimals().call(block_identifier=block)),
               "round_id":int(rd[0]),"answer":str(rd[1]),"updated_at":int(rd[3]),
               "updated_at_utc":datetime.fromtimestamp(int(rd[3]),timezone.utc).isoformat(),
               "answered_in_round":int(rd[4])}
 base_vault=values["base_vault"]; quote_vault=values["quote_vault"]
 vaults={}
 if int(base_vault,16)!=0:
  v=w3.eth.contract(address=Web3.to_checksum_address(base_vault),abi=VAULT_ABI)
  sample=values["base_vault_conversion_sample"]
  underlying=v.functions.asset().call(block_identifier=block)
  assets=int(v.functions.convertToAssets(sample).call(block_identifier=block))
  u=w3.eth.contract(address=Web3.to_checksum_address(underlying),abi=ERC20_ABI)
  vaults["base"]={"address":base_vault,"asset":underlying,"asset_symbol":u.functions.symbol().call(block_identifier=block),
                 "asset_decimals":int(u.functions.decimals().call(block_identifier=block)),
                 "sample_shares_raw":sample,"sample_assets_raw":assets,
                 "assets_per_share":assets/sample}
 else: vaults["base"]={"address":base_vault,"assumption":"zero vault address => conversion value fixed at 1"}
 if int(quote_vault,16)!=0:
  v=w3.eth.contract(address=Web3.to_checksum_address(quote_vault),abi=VAULT_ABI)
  sample=values["quote_vault_conversion_sample"]
  underlying=v.functions.asset().call(block_identifier=block)
  assets=int(v.functions.convertToAssets(sample).call(block_identifier=block))
  vaults["quote"]={"address":quote_vault,"asset":underlying,"sample_shares_raw":sample,"sample_assets_raw":assets,"assets_per_share":assets/sample}
 else: vaults["quote"]={"address":quote_vault,"assumption":"zero vault address => conversion value fixed at 1"}
 loan=w3.eth.contract(address=Web3.to_checksum_address(EXPECTED_LOAN),abi=ERC20_ABI)
 collateral=w3.eth.contract(address=Web3.to_checksum_address(EXPECTED_COLLATERAL),abi=ERC20_ABI)
 report={"checked_at":datetime.now(timezone.utc).isoformat(),"chain_id":1,"block_number":block,"block_timestamp":ts,
         "market_id":"0x010e577cd5d40210ae600cd877710c252a26afd7b50b1280642c76c4612bd6df",
         "oracle_address":ORACLE,"oracle_price_raw":str(values["price_raw"]),
         "oracle_price_human":values["price_raw"]/10**36,
         "loan_token":{"address":EXPECTED_LOAN,"symbol":loan.functions.symbol().call(block_identifier=block),"decimals":int(loan.functions.decimals().call(block_identifier=block))},
         "collateral_token":{"address":EXPECTED_COLLATERAL,"symbol":collateral.functions.symbol().call(block_identifier=block),"decimals":int(collateral.functions.decimals().call(block_identifier=block))},
         "oracle_immutables":{k:(str(v) if isinstance(v,int) else v) for k,v in values.items()},
         "vaults":vaults,"feeds":feeds,
         "zero_feed_count":sum(int(values[k],16)==0 for k in ["base_feed_1","base_feed_2","quote_feed_1","quote_feed_2"]),
         "interpretation":"Any zero feed is hard-coded to price 1 by MorphoChainlinkOracleV2. If a zero base feed represents USR/USD, the oracle assumes USR remains $1 and does not observe a USR depeg."}
 print(json.dumps(report,indent=2))
 from pathlib import Path
 out=Path(a.out); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(report,indent=2),encoding="utf-8")

if __name__=="__main__": main()
