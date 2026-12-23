#!/usr/bin/env python3
"""Read-only Silo public API discovery and market detail probe."""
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
    out = {"source": URL, "mode": "read-only", "markets": [], "arbitrum_details": [], "errors": []}
    r = post('''query { markets(limit:100,orderBy:"liquidityUsd",orderDirection:"desc") { items { id siloId liquidityUsd } } }''')
    if not r.get("data"):
        out["errors"].append({"market_query":r})
    else:
        out["markets"] = r["data"]["markets"]["items"]
        out["returned_count"] = len(out["markets"])
        ids = [x["id"] for x in out["markets"] if re.fullmatch(r"0x[0-9a-fA-F]{40}",x.get("id",""))][:100]
        aliases = []
        for i, mid in enumerate(ids):
            aliases.append(f'''m{i}: market(chainId:42161,id:"{mid}") {{
              id chainId protocolId siloId name index otherMarketId inputTokenId
              solvencyOracleAddress solvencyOracleId maxLtvOracleAddress maxLtvOracleId
              maxLtv lt borrowed balance supply collateralAssetsSupply protectedAssetsSupply
              liquidity utilization borrowedUsd liquidityUsd supplyUsd balanceUsd isWhitelisted riskProfile
              inputToken {{ id symbol name decimals }}
              otherMarket {{ id name inputToken {{ id symbol name decimals }} }}
            }}''')
        if aliases:
            detail = post("query ArbitrumMarkets { " + " ".join(aliases) + " }")
            if detail.get("data"):
                out["arbitrum_details"] = [v for v in detail["data"].values() if v]
            else:
                out["errors"].append({"arbitrum_detail_query":detail})
    # Introspect types needed for subsequent oracle and Silo V2 discrimination.
    for typename in ["oracle","token","silo","lendingProtocol"]:
        x = post(f'''query {{ __type(name:"{typename}") {{ name fields {{ name type {{ kind name ofType {{ kind name ofType {{ kind name }} }} }} }} }} }}''')
        out.setdefault("type_schemas",{})[typename] = (x.get("data",{}).get("__type") or x)
    os.makedirs("artifacts/silo_v2",exist_ok=True)
    with open("artifacts/silo_v2/market_discovery.json","w") as f: json.dump(out,f,indent=2)
    print(json.dumps(out,indent=2))
    if out["errors"] and not out["markets"]: sys.exit(1)

if __name__=="__main__": main()
