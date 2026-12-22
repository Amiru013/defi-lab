import requests,json,time
U="https://api.morpho.org/graphql"
S=requests.Session();S.headers.update({"User-Agent":"defi-lab-readonly-morpho-graphql/1.0"})
def gql(q):
 r=S.post(U,json={"query":q},timeout=30)
 r.raise_for_status()
 j=r.json()
 if j.get("errors"): raise RuntimeError(json.dumps(j["errors"])[:1500])
 return j["data"]
def main():
 allm=[];skip=0;first=100
 while skip<10000:
  q=f"""query {{
   markets(first:{first},skip:{skip},orderBy:SupplyAssetsUsd,orderDirection:Desc,where:{{chainId_in:[8453]}}) {{
    items {{
     uniqueKey
     chainId
     loanAsset {{ address name symbol decimals }}
     collateralAsset {{ address name symbol decimals }}
     oracle {{ address }}
     irmAddress
     lltv
     state {{ supplyAssetsUsd borrowAssetsUsd liquidityAssetsUsd utilization }}
    }}
   }}
  }}"""
  d=gql(q)["markets"]["items"]
  print("PAGE",skip,"COUNT",len(d))
  allm+=d
  if len(d)<first:break
  skip+=first
 print("MARKETS",len(allm))
 for m in allm:
  st=m.get("state") or {}
  cash=st.get("liquidityAssetsUsd")
  if cash is None:
   try:cash=max(0,float(st.get("supplyAssetsUsd") or 0)-float(st.get("borrowAssetsUsd") or 0))
   except:cash=0
  m["cash_usd"]=cash
 candidates=sorted([m for m in allm if float(m.get("cash_usd") or 0)>=1000],key=lambda x:float(x.get("cash_usd") or 0),reverse=True)[:150]
 print("CANDIDATES_CASH_GE_1K",len(candidates))
 for m in candidates:
  c=m.get("collateralAsset") or {}; addr=c.get("address")
  if not addr:continue
  try:
   j=S.get("https://api.dexscreener.com/latest/dex/tokens/"+addr,timeout=20).json()
   pairs=[p for p in (j.get("pairs") or []) if p.get("chainId")=="base"]
   pairs.sort(key=lambda p:float((p.get("liquidity") or {}).get("usd") or 0),reverse=True)
   m["dex_pairs"]=[{"dex":p.get("dexId"),"pair":p.get("pairAddress"),"url":p.get("url"),"base":p.get("baseToken"),"quote":p.get("quoteToken"),"liquidity_usd":(p.get("liquidity") or {}).get("usd"),"volume24h":(p.get("volume") or {}).get("h24")} for p in pairs[:5]]
   m["dex_liquidity_usd"]=sum(float((p.get("liquidity") or {}).get("usd") or 0) for p in pairs)
  except Exception as e:m["dex_error"]=str(e)[:100]
  time.sleep(.1)
 with open("morpho-graphql-scan.json","w") as f:json.dump({"markets_total":len(allm),"candidates":candidates},f,indent=2)
 for m in candidates:
  c=m.get("collateralAsset") or {};l=m.get("loanAsset") or {};st=m.get("state") or {}
  print(json.dumps({"market_id":m.get("uniqueKey"),"collateral":c,"loan":l,"oracle":(m.get("oracle") or {}).get("address"),"lltv":m.get("lltv"),"supply_usd":st.get("supplyAssetsUsd"),"borrow_usd":st.get("borrowAssetsUsd"),"cash_usd":m.get("cash_usd"),"utilization":st.get("utilization"),"dex_liquidity_usd":m.get("dex_liquidity_usd"),"dex_pairs":m.get("dex_pairs",[])[:3]},separators=(",",":")))
if __name__=="__main__":main()
