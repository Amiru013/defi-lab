import json, requests, time
from web3 import Web3
API="https://api.morpho.org/v0/blue/markets"
RPCS=["https://mainnet.base.org","https://base-rpc.publicnode.com","https://base.drpc.org"]
S=requests.Session(); S.headers.update({"User-Agent":"defi-lab-readonly-research/1.0"})
def get(url,params=None):
    r=S.get(url,params=params,timeout=25); r.raise_for_status(); return r.json()
def w3connect():
    for u in RPCS:
        try:
            w=Web3(Web3.HTTPProvider(u,request_kwargs={"timeout":12}))
            if w.is_connected(): print("RPC",u,"BLOCK",w.eth.block_number); return w
        except Exception as e: print("RPC_FAIL",u,str(e)[:100])
    raise RuntimeError("No Base RPC")
ERC20_ABI=[
 {"name":"symbol","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
 {"name":"name","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
 {"name":"decimals","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]}]
def token_info(w,a,cache):
    if not a or a.lower()=="0x"+"0"*40: return {"address":a,"symbol":"NATIVE/NULL","name":"","decimals":18}
    if a.lower() in cache:return cache[a.lower()]
    c=w.eth.contract(address=Web3.to_checksum_address(a),abi=ERC20_ABI)
    z={"address":a}
    for fn in ("symbol","name","decimals"):
        try:z[fn]=getattr(c.functions,fn)().call()
        except Exception:z[fn]=None
    cache[a.lower()]=z; return z
def main():
    w=w3connect(); cache={}; cursor=None; markets=[]; pages=0
    while pages<20:
        j=get(API,{"chain_id":8453,"limit":100,"cursor":cursor} if cursor else {"chain_id":8453,"limit":100})
        d=j.get("data",[])
        if isinstance(d,dict):d=d.get("items",[])
        markets+=d; cursor=j.get("cursor"); pages+=1
        if not cursor or not d:break
    print("INDEXED_MARKETS",len(markets),"PAGES",pages)
    out=[]
    for i,m in enumerate(markets):
        mid=m.get("unique_key") or m.get("market_id")
        if not mid:continue
        try:
            sel=f"8453:{mid}"
            st=get(f"{API}/{sel}/state").get("data",{})
            li=get(f"{API}/{sel}/liquidity").get("data",{})
            sup=int(st.get("total_supply_assets",0)); bor=int(st.get("total_borrow_assets",0))
            loan=token_info(w,m.get("loan_token"),cache)
            coll=token_info(w,m.get("collateral_token"),cache)
            dec=loan.get("decimals") if isinstance(loan.get("decimals"),int) else 18
            cash=max(0,sup-bor)/(10**dec)
            # Morpho liquidity endpoint may report a larger allocator-reallocatable amount, keep separate.
            ml=li.get("market_liquidity"); rl=li.get("reallocatable_liquidity")
            def asunits(v):
                try:return int(v)/(10**dec)
                except:return 0
            market_cash=asunits(ml); realloc=asunits(rl)
            rec={"market_id":mid,"collateral":coll,"loan":loan,"oracle":m.get("oracle_address"),
                 "supply":sup/(10**dec),"borrow":bor/(10**dec),"cash_state":cash,
                 "market_liquidity":market_cash,"reallocatable_liquidity":realloc,
                 "last_indexed_block":li.get("last_indexed_block")}
            out.append(rec)
        except Exception as e:
            continue
        if i%100==0:time.sleep(.1)
    out.sort(key=lambda x:max(x["cash_state"],x["market_liquidity"]+x["reallocatable_liquidity"]),reverse=True)
    # DEX and CEX market discovery only for the top 100 collateral assets with non-zero loan availability.
    candidates=[x for x in out if x["cash_state"]>0 or x["market_liquidity"]>0 or x["reallocatable_liquidity"]>0][:120]
    for x in candidates:
        a=x["collateral"].get("address")
        try:
            d=get(f"https://api.dexscreener.com/latest/dex/tokens/{a}")
            pairs=d.get("pairs") or []
            base=[p for p in pairs if p.get("chainId")=="base"]
            base.sort(key=lambda p:float((p.get("liquidity") or {}).get("usd") or 0),reverse=True)
            x["dex_pairs"]=[{"dex":p.get("dexId"),"pair":p.get("pairAddress"),"url":p.get("url"),
               "base":p.get("baseToken",{}),"quote":p.get("quoteToken",{}),
               "liquidity_usd":(p.get("liquidity") or {}).get("usd"),
               "volume24h":(p.get("volume") or {}).get("h24")} for p in base[:5]]
            x["dex_liquidity_usd"]=sum(float((p.get("liquidity") or {}).get("usd") or 0) for p in base)
        except Exception as e:x["dex_error"]=str(e)[:120]
        time.sleep(.15)
    with open("morpho-base-market-enriched.json","w") as f:json.dump({"block":w.eth.block_number,"markets":out,"enriched_candidates":candidates},f,indent=2)
    print("MARKETS_WITH_STATE",len(out),"ENRICHED",len(candidates))
    for x in candidates[:100]:
        print(json.dumps({"market_id":x["market_id"],"collateral_symbol":x["collateral"].get("symbol"),"collateral_address":x["collateral"].get("address"),
          "loan_symbol":x["loan"].get("symbol"),"loan_address":x["loan"].get("address"),"oracle":x["oracle"],
          "supply":x["supply"],"borrow":x["borrow"],"cash_state":x["cash_state"],
          "market_liquidity":x["market_liquidity"],"reallocatable":x["reallocatable_liquidity"],
          "dex_liquidity_usd":x.get("dex_liquidity_usd"),"dex_pairs":x.get("dex_pairs",[])[:2]},separators=(",",":")))
if __name__=="__main__":main()
