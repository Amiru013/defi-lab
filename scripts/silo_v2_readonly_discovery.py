#!/usr/bin/env python3
"""Read-only Silo market and oracle metadata discovery."""
import json, os, re, sys, urllib.request

URL = "https://api-v3.silo.finance"

def post(query):
    payload = json.dumps({"query": query}).encode()
    req = urllib.request.Request(URL, data=payload, headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-research"})
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        return {"_error": str(e)}

def main():
    out = {"source":URL,"mode":"read-only","markets":[],"market_details":[],"errors":[]}
    r=post('''query { markets(limit:100,orderBy:"liquidityUsd",orderDirection:"desc") { items { id chainId siloId liquidityUsd } } }''')
    if not r.get("data"):
        out["errors"].append({"market_query":r})
    else:
        items=r["data"]["markets"]["items"]
        out["markets"]=items
        out["returned_count"]=len(items)
        # Query details using each row's own chainId; all inputs are validated addresses and integer chain IDs.
        aliases=[]
        for i,m in enumerate(items):
            mid=m.get("id",""); cid=m.get("chainId")
            if re.fullmatch(r"0x[0-9a-fA-F]{40}",mid) and isinstance(cid,int):
                aliases.append(f'''m{i}: market(chainId:{cid},id:"{mid}") {{
                  id chainId protocolId siloId name index otherMarketId inputTokenId
                  solvencyOracleAddress solvencyOracleId maxLtvOracleAddress maxLtvOracleId
                  maxLtv lt borrowed balance supply collateralAssetsSupply protectedAssetsSupply
                  liquidity utilization borrowedUsd liquidityUsd supplyUsd balanceUsd isWhitelisted riskProfile
                  inputToken {{ id symbol name decimals type latestUsdPrice latestUsdPriceSource }}
                  otherMarket {{ id name inputToken {{ id symbol name decimals type latestUsdPriceSource }} }}
                  solvencyOracle {{ id chainId baseTokenId quoteTokenId quoteTimestamp }}
                  maxLtvOracle {{ id chainId baseTokenId quoteTokenId quoteTimestamp }}
                  silo {{ id chainId configAddress implementation asset1Id asset2Id }}
                }}''')
        for start in range(0,len(aliases),20):
            q="query MarketDetails { "+" ".join(aliases[start:start+20])+" }"
            d=post(q)
            if d.get("data"):
                out["market_details"].extend(v for v in d["data"].values() if v)
            else:
                out["errors"].append({"market_detail_batch":d})
    for typename in ["oracle","token","silo","lendingProtocol"]:
        x=post(f'''query {{ __type(name:"{typename}") {{ name fields {{ name type {{ kind name ofType {{ kind name ofType {{ kind name }} }} }} }} }} }}''')
        out.setdefault("type_schemas",{})[typename]=(x.get("data",{}).get("__type") or x)
    os.makedirs("artifacts/silo_v2",exist_ok=True)
    with open("artifacts/silo_v2/market_discovery.json","w") as f: json.dump(out,f,indent=2)
    print(json.dumps(out,indent=2))
    if out["errors"] and not out["markets"]: sys.exit(1)

if __name__=="__main__": main()
