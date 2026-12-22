import requests,json
u="https://api-v3.silo.finance"
chains=[1,10,8453,42161,43114]
allrows=[]
for chain in chains:
 q="""query($c:Float!){silos(where:{chainId:$c},limit:1000){totalCount items{
 id chainId name asset1Id asset2Id
 asset1{id name symbol decimals latestUsdPrice latestUsdPriceTimestamp latestUsdPriceSource}
 asset2{id name symbol decimals latestUsdPrice latestUsdPriceTimestamp latestUsdPriceSource}
 market1{id name inputTokenId solvencyOracleAddress solvencyOracleId maxLtvOracleAddress maxLtvOracleId liquidity borrowed borrowedStored supply utilization maxLtv lt isBadDebt}
 market2{id name inputTokenId solvencyOracleAddress solvencyOracleId maxLtvOracleAddress maxLtvOracleId liquidity borrowed borrowedStored supply utilization maxLtv lt isBadDebt}
 }}}"""
 r=requests.post(u,json={"query":q,"variables":{"c":chain}},timeout=60)
 print("CHAIN",chain,"HTTP",r.status_code)
 j=r.json()
 if "errors" in j: print("ERROR",json.dumps(j["errors"])[:1000]); continue
 page=j["data"]["silos"]; silos=page["items"]
 print("SILOS",len(silos),"TOTAL",page["totalCount"])
 for s in silos:
  a1=s.get("asset1") or {}; a2=s.get("asset2") or {}
  for k in ("market1","market2"):
   m=s.get(k)
   if not m:continue
   tok=a1 if (m.get("inputTokenId") or "").lower()==(a1.get("id") or "").lower() else a2
   try:liq=float(m.get("liquidity") or 0)
   except:liq=0
   try:borrowed=float(m.get("borrowed") or 0)
   except:borrowed=0
   try:supply=float(m.get("supply") or 0)
   except:supply=0
   # amount is denominated in inputToken; use its USD price for normalization
   usd=liq*float(tok.get("latestUsdPrice") or 0)
   row={"chain":chain,"silo":s.get("name"),"silo_id":s.get("id"),"asset1":a1,"asset2":a2,"market_id":m.get("id"),"input_token":tok,"liquidity":liq,"liquidity_usd":usd,"borrowed":borrowed,"supply":supply,"utilization":m.get("utilization"),"maxLtv":m.get("maxLtv"),"oracle":m.get("solvencyOracleAddress"),"maxLtvOracle":m.get("maxLtvOracleAddress")}
   allrows.append(row)
   if any(x in (a1.get("symbol","")+" "+a1.get("name","")+" "+a2.get("symbol","")+" "+a2.get("name","")).upper() for x in ["SYK","PREMIA","TANGO","KNS","FCTR","PEAS","RAM"]):
    print("TARGET",json.dumps(row,separators=(",",":")))
with open("silo-multichain-markets.json","w") as f:json.dump(allrows,f,indent=2)
print("TOP_NONZERO_USD_LIQUIDITY")
for r in sorted([x for x in allrows if x["liquidity_usd"]>0],key=lambda x:x["liquidity_usd"],reverse=True)[:120]:
 print(json.dumps({"chain":r["chain"],"silo":r["silo"],"assets":[r["asset1"].get("symbol"),r["asset2"].get("symbol")],"input":r["input_token"].get("symbol"),"liquidity":r["liquidity"],"liquidity_usd":r["liquidity_usd"],"borrowed":r["borrowed"],"util":r["utilization"],"oracle":r["oracle"],"oracle_source":r["input_token"].get("latestUsdPriceSource")},separators=(",",":")))
