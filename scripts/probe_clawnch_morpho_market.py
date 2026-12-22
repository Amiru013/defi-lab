import json,requests
from web3 import Web3
MID="0xd7746cb1ce24f11256004bfcbaaddc400fb2087866a02529df0a0f6fe4a33e99"
MORPHO="0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb"
RPCS=["https://mainnet.base.org","https://base-rpc.publicnode.com","https://base.drpc.org"]
def main():
 w=None
 for u in RPCS:
  try:
   z=Web3(Web3.HTTPProvider(u,request_kwargs={"timeout":12}))
   if z.is_connected():w=z;print("RPC",u,"BLOCK",w.eth.block_number);break
  except Exception as e:print("RPC_FAIL",u,str(e)[:100])
 if w is None:raise RuntimeError("No RPC")
 abi=[
 {"type":"function","name":"idToMarketParams","stateMutability":"view","inputs":[{"name":"id","type":"bytes32"}],"outputs":[{"name":"","type":"tuple","components":[{"name":"loanToken","type":"address"},{"name":"collateralToken","type":"address"},{"name":"oracle","type":"address"},{"name":"irm","type":"address"},{"name":"lltv","type":"uint256"}]}]},
 {"type":"function","name":"market","stateMutability":"view","inputs":[{"name":"id","type":"bytes32"}],"outputs":[{"name":"","type":"tuple","components":[{"name":"totalSupplyAssets","type":"uint128"},{"name":"totalSupplyShares","type":"uint128"},{"name":"totalBorrowAssets","type":"uint128"},{"name":"totalBorrowShares","type":"uint128"},{"name":"lastUpdate","type":"uint128"},{"name":"fee","type":"uint128"}]}]}]
 c=w.eth.contract(address=Web3.to_checksum_address(MORPHO),abi=abi)
 mid=bytes.fromhex(MID[2:])
 p=c.functions.idToMarketParams(mid).call()
 st=c.functions.market(mid).call()
 def info(a):
  x=w.eth.contract(address=Web3.to_checksum_address(a),abi=[
   {"type":"function","name":"name","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
   {"type":"function","name":"symbol","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
   {"type":"function","name":"decimals","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]}])
  r={"address":a}
  for f in ("name","symbol","decimals"):
   try:r[f]=getattr(x.functions,f)().call()
   except Exception as e:r[f]=str(e)[:100]
  return r
 loan=info(p[0]);coll=info(p[1])
 state={"supply_assets_raw":str(st[0]),"supply_shares_raw":str(st[1]),"borrow_assets_raw":str(st[2]),"borrow_shares_raw":str(st[3]),"last_update":st[4],"fee":st[5]}
 state["supply_assets"]=st[0]/10**loan["decimals"];state["borrow_assets"]=st[2]/10**loan["decimals"];state["idle_cash"]=state["supply_assets"]-state["borrow_assets"]
 try:
  oc=w.eth.contract(address=Web3.to_checksum_address(p[2]),abi=[{"type":"function","name":"price","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]}])
  state["oracle_price_raw"]=str(oc.functions.price().call())
 except Exception as e:state["oracle_price_error"]=str(e)[:200]
 d=requests.get("https://api.dexscreener.com/latest/dex/tokens/"+p[1],timeout=25).json()
 pairs=[x for x in (d.get("pairs") or []) if x.get("chainId")=="base"]
 pairs.sort(key=lambda x:float((x.get("liquidity") or {}).get("usd") or 0),reverse=True)
 state["dex_pairs"]=[{"dex":x.get("dexId"),"pair":x.get("pairAddress"),"url":x.get("url"),"base":x.get("baseToken"),"quote":x.get("quoteToken"),"liquidity_usd":(x.get("liquidity") or {}).get("usd"),"volume24h":(x.get("volume") or {}).get("h24")} for x in pairs[:10]]
 print(json.dumps({"block":w.eth.block_number,"market_id":MID,"params":{"loan_token":loan,"collateral_token":coll,"oracle":p[2],"irm":p[3],"lltv":p[4]/1e18},"state":state},indent=2))
if __name__=="__main__":main()
