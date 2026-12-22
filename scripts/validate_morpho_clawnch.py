#!/usr/bin/env python3
"""Read-only validation of a published CLAWNCH/Base Morpho Blue market.
No transactions are signed or broadcast; no swaps or borrow calls are made."""
import json, time, urllib.request
from pathlib import Path
from web3 import Web3
from eth_abi import encode

MARKET_ID="0xd7746cb1ce24f11256004bfcbaaddc400fb2087866a02529df0a0f6fe4a33e99"
TOKEN_DOCS="0xa1f72459dfa10bad200ac160ecd78c6b77a747be"
USDC="0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
MORPHO="0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb"
RPCS=["https://mainnet.base.org","https://base-rpc.publicnode.com","https://base.drpc.org"]
OUT=Path("artifacts/morpho_clawnch_validation.json")
OUT.parent.mkdir(exist_ok=True)

def get_json(url):
    req=urllib.request.Request(url,headers={"User-Agent":"defi-lab-readonly-validation/1.0","Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=25) as r: return json.loads(r.read().decode())

out={"network":"Base","chain_id":8453,"published_market_id":MARKET_ID,"docs_token_address":TOKEN_DOCS,
     "read_only":True,"checks":{},"warnings":[]}
base=f"https://api.morpho.org/v0/blue/markets/8453:{MARKET_ID}"
for key,url in [
 ("market_config_api",base),
 ("market_state_api",base+"/state"),
 ("market_liquidity_api",base+"/liquidity"),
 ("markets_by_collateral_api",f"https://api.morpho.org/v0/blue/markets?chain_id=8453&collateral_token=8453%3A{TOKEN_DOCS}&limit=100")
]:
    try: out["checks"][key]=get_json(url)
    except Exception as e: out["checks"][key]={"error":str(e)}

w3=None
for url in RPCS:
    try:
        x=Web3(Web3.HTTPProvider(url,request_kwargs={"timeout":20}))
        if x.is_connected() and x.eth.chain_id==8453:
            w3=x; out["rpc"]=url; break
    except Exception: pass
if w3 is None:
    out["warnings"].append("No public Base RPC responded; on-chain validation not performed.")
else:
    out["block"]=w3.eth.block_number
    mid=bytes.fromhex(MARKET_ID[2:])
    abi=[
      {"name":"idToMarketParams","type":"function","stateMutability":"view","inputs":[{"name":"id","type":"bytes32"}],
       "outputs":[{"name":"loanToken","type":"address"},{"name":"collateralToken","type":"address"},{"name":"oracle","type":"address"},{"name":"irm","type":"address"},{"name":"lltv","type":"uint256"}]},
      {"name":"market","type":"function","stateMutability":"view","inputs":[{"name":"id","type":"bytes32"}],
       "outputs":[{"name":"totalSupplyAssets","type":"uint128"},{"name":"totalSupplyShares","type":"uint128"},{"name":"totalBorrowAssets","type":"uint128"},{"name":"totalBorrowShares","type":"uint128"},{"name":"lastUpdate","type":"uint128"},{"name":"fee","type":"uint128"}]}
    ]
    morpho=w3.eth.contract(address=Web3.to_checksum_address(MORPHO),abi=abi)
    try:
        p=morpho.functions.idToMarketParams(mid).call()
        loan,coll,oracle,irm,lltv=p
        state=morpho.functions.market(mid).call()
        packed=encode(["address","address","address","address","uint256"],[loan,coll,oracle,irm,lltv])
        recomputed="0x"+Web3.keccak(packed).hex()
        out["onchain_market"]={"morpho":MORPHO,"loan_token":loan,"collateral_token":coll,"oracle":oracle,
          "irm":irm,"lltv_wad":str(lltv),"lltv_percent":lltv/1e16,"total_supply_assets_raw":str(state[0]),
          "total_supply_shares_raw":str(state[1]),"total_borrow_assets_raw":str(state[2]),
          "total_borrow_shares_raw":str(state[3]),"last_update":state[4],"fee":str(state[5]),
          "recomputed_market_id":recomputed,"market_id_matches":recomputed.lower()==MARKET_ID.lower()}
        code=w3.eth.get_code(Web3.to_checksum_address(oracle))
        out["oracle_code"]={"address":oracle,"code_bytes":len(code),"code_hash":Web3.keccak(code).hex()}
        try:
            oc=w3.eth.contract(address=Web3.to_checksum_address(oracle),abi=[
              {"name":"price","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]}])
            out["oracle_code"]["price_raw"]=str(oc.functions.price().call())
        except Exception as e: out["oracle_code"]["price_error"]=str(e)
    except Exception as e: out["onchain_market"]={"error":str(e)}
    # Verify the named token identity and common V3 pool existence.
    ercabi=[
      {"name":"name","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
      {"name":"symbol","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
      {"name":"decimals","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]},
      {"name":"totalSupply","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]}
    ]
    try:
        tok=w3.eth.contract(address=Web3.to_checksum_address(TOKEN_DOCS),abi=ercabi)
        out["docs_token_onchain"]={"name":tok.functions.name().call(),"symbol":tok.functions.symbol().call(),
           "decimals":tok.functions.decimals().call(),"total_supply_raw":str(tok.functions.totalSupply().call())}
    except Exception as e: out["docs_token_onchain"]={"error":str(e)}
    factory=w3.eth.contract(address=Web3.to_checksum_address("0x33128a8fC17869897dcE68Ed026d694621f6FDfD"),
       abi=[{"name":"getPool","type":"function","stateMutability":"view","inputs":[{"type":"address"},{"type":"address"},{"type":"uint24"}],"outputs":[{"type":"address"}]}])
    pools=[]
    for fee in [100,500,3000,10000]:
        try:
            a=factory.functions.getPool(Web3.to_checksum_address(TOKEN_DOCS),Web3.to_checksum_address("0x4200000000000000000000000000000000000006"),fee).call()
            if int(a,16): pools.append({"fee":fee,"pool":a})
        except Exception as e: pools.append({"fee":fee,"error":str(e)})
    out["docs_token_uniswap_v3_weth_pools"]=pools

# Derive concise decision flags.
on=out.get("onchain_market",{})
api=out["checks"].get("market_config_api",{})
api_data=api.get("data",{}) if isinstance(api,dict) else {}
out["decision"]={
 "published_market_api_found":"error" not in api,
 "onchain_market_params_read": "loan_token" in on,
 "market_id_integrity":on.get("market_id_matches"),
 "collateral_matches_documented_token":on.get("collateral_token","").lower()==TOKEN_DOCS.lower(),
 "loan_asset_is_usdc":on.get("loan_token","").lower()==USDC.lower(),
 "oracle_code_present":out.get("oracle_code",{}).get("code_bytes",0)>0,
}
OUT.write_text(json.dumps(out,indent=2))
print(json.dumps(out,indent=2))
