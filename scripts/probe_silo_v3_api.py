import requests,json
u="https://api-v3.silo.finance"
q="""query {
 silos(where:{chainId:42161}, limit:1000) {
  totalCount
  items {
   id chainId name asset1Id asset2Id
   asset1 { id name symbol decimals latestUsdPrice latestUsdPriceTimestamp latestUsdPriceSource }
   asset2 { id name symbol decimals latestUsdPrice latestUsdPriceTimestamp latestUsdPriceSource }
   market1 { id name inputTokenId solvencyOracleAddress solvencyOracleId maxLtvOracleAddress maxLtvOracleId liquidity borrowed borrowedStored supply utilization maxLtv lt isBadDebt }
   market2 { id name inputTokenId solvencyOracleAddress solvencyOracleId maxLtvOracleAddress maxLtvOracleId liquidity borrowed borrowedStored supply utilization maxLtv lt isBadDebt }
  }
 }
}"""
r=requests.post(u,json={"query":q},timeout=60)
print("HTTP",r.status_code)
j=r.json()
if "errors" in j: print("ERRORS",json.dumps(j["errors"],indent=2))
else:
 page=j["data"]["silos"]; silos=page["items"]
 print("SILOS",len(silos),"TOTAL",page["totalCount"])
 for s in silos:
  a1=s.get("asset1") or {}; a2=s.get("asset2") or {}
  if "SYK" in (a1.get("symbol","")+" "+a1.get("name","")+" "+a2.get("symbol","")+" "+a2.get("name","")).upper() or "PREMIA" in (a1.get("symbol","")+" "+a1.get("name","")+" "+a2.get("symbol","")+" "+a2.get("name","")).upper() or "TANGO" in (a1.get("symbol","")+" "+a1.get("name","")+" "+a2.get("symbol","")+" "+a2.get("name","")).upper():
   print("TARGET",json.dumps(s,indent=2))
 print("TOP_MARKETS")
 rows=[]
 for s in silos:
  for k in ("market1","market2"):
   m=s.get(k)
   if not m: continue
   try: liq=float(m.get("liquidity") or 0)
   except: liq=0
   rows.append((liq,s,m))
 for liq,s,m in sorted(rows,key=lambda x:x[0],reverse=True)[:80]:
  print(json.dumps({"silo":s.get("name"),"silo_id":s.get("id"),"asset1":(s.get("asset1") or {}).get("symbol"),"asset2":(s.get("asset2") or {}).get("symbol"),"market_id":m.get("id"),"inputTokenId":m.get("inputTokenId"),"liquidity":m.get("liquidity"),"borrowed":m.get("borrowed"),"supply":m.get("supply"),"utilization":m.get("utilization"),"maxLtv":m.get("maxLtv"),"oracle":m.get("solvencyOracleAddress"),"maxLtvOracle":m.get("maxLtvOracleAddress")},separators=(",",":")))
 with open("silo-arbitrum-markets.json","w") as f:json.dump(silos,f,indent=2)
