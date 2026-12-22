import requests,json,time
U="https://api.morpho.org/graphql"
S=requests.Session();S.headers.update({"User-Agent":"defi-lab-readonly-morpho-graphql/1.0"})
CHAINS={1:"ethereum",10:"optimism",137:"polygon",8453:"base",42161:"arbitrum",43114:"avalanche"}
def gql(q):
 r=S.post(U,json={"query":q},timeout=30)
 if r.status_code>=400: raise RuntimeError(f"HTTP {r.status_code}: {r.text[:1500]}")
 j=r.json()
 if j.get("errors"):raise RuntimeError(json.dumps(j["errors"])[:1500])
 return j["data"]
def main():
 allm=[]
 for chain,dex_chain in CHAINS.items():
  skip=0;chainm=[]
  try:
   while skip<10000:
    q=f"""query {{
     markets(first:100,skip:{skip},orderBy:SupplyAssetsUsd,orderDirection:Desc,where:{{chainId_in:[{chain}]}}) {{
      items {{
       marketId chain {{ id }}
       collateralAsset {{ address name symbol decimals }}
       loanAsset {{ address name symbol decimals }}
       oracle {{ address }}
       irmAddress lltv
       state {{ supplyAssetsUsd borrowAssetsUsd liquidityAssetsUsd utilization }}
      }}
     }}
    }}"""
    d=gql(q)["markets"]["items"]
    print("PAGE",chain,skip,"COUNT",len(d))
    chainm+=d
    if len(d)<100:break
    skip+=100
  except Exception as e:
   print("CHAIN_SKIP",chain,str(e)[:200]);continue
  print("CHAIN_MARKETS",chain,len(chainm))
  for m in chainm:
   st=m.get("state") or {};m["cash_usd"]=float(st.get("liquidityAssetsUsd") or 0)
   m["dex_chain"]=dex_chain;m["scan_chain"]=chain
  candidates=sorted([m for m in chainm if m["cash_usd"]>=10000],key=lambda x:x["cash_usd"],reverse=True)
  print("CHAIN_CANDIDATES_CASH_GE_10K",chain,len(candidates))
  for m in candidates:
   c=m.get("collateralAsset") or {};addr=c.get("address")
   if not addr:continue
   try:
    j=S.get("https://api.dexscreener.com/latest/dex/tokens/"+addr,timeout=20).json()
    pairs=[p for p in (j.get("pairs") or []) if p.get("chainId")==dex_chain]
    pairs.sort(key=lambda p:float((p.get("liquidity") or {}).get("usd") or 0),reverse=True)
    m["dex_pairs"]=[{"dex":p.get("dexId"),"pair":p.get("pairAddress"),"url":p.get("url"),"base":p.get("baseToken"),"quote":p.get("quoteToken"),"liquidity_usd":(p.get("liquidity") or {}).get("usd"),"volume24h":(p.get("volume") or {}).get("h24")} for p in pairs[:5]]
    m["dex_liquidity_usd"]=sum(float((p.get("liquidity") or {}).get("usd") or 0) for p in pairs)
   except Exception as e:m["dex_error"]=str(e)[:100]
   allm.append(m);time.sleep(.05)
 print("ENRICHED_CANDIDATES",len(allm))
 with open("morpho-graphql-scan.json","w") as f:json.dump({"chains":list(CHAINS),"candidates":allm},f,indent=2)
 for m in sorted(allm,key=lambda x:x["cash_usd"],reverse=True):
  c=m.get("collateralAsset") or {};l=m.get("loanAsset") or {};st=m.get("state") or {}
  print(json.dumps({"chain":m.get("scan_chain"),"market_id":m.get("marketId"),"collateral":c,"loan":l,"oracle":(m.get("oracle") or {}).get("address"),"lltv":m.get("lltv"),"supply_usd":st.get("supplyAssetsUsd"),"borrow_usd":st.get("borrowAssetsUsd"),"cash_usd":m.get("cash_usd"),"utilization":st.get("utilization"),"dex_liquidity_usd":m.get("dex_liquidity_usd"),"dex_pairs":m.get("dex_pairs",[])[:3]},separators=(",",":")))
if __name__=="__main__":main()
