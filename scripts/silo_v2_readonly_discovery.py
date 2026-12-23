#!/usr/bin/env python3
"""Read-only Silo public API discovery. No wallet, signer, or transaction methods."""
import json, os, sys, urllib.request, urllib.error

URL = "https://api-v3.silo.finance"
QUERY = """query listMarketsByLiquidity {
  markets(limit: 100, orderBy: "liquidityUsd", orderDirection: "desc") {
    items { id siloId liquidityUsd }
  }
}"""

def post(query):
    payload = json.dumps({"query": query}).encode()
    req = urllib.request.Request(URL, data=payload, headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-research"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        return {"_error": str(e)}

def main():
    out = {"source": URL, "mode": "read-only", "markets": [], "errors": []}
    result = post(QUERY)
    if "_error" in result or result.get("errors"):
        out["errors"].append(result)
    else:
        markets = result.get("data",{}).get("markets",{}).get("items",[])
        out["markets"] = markets
        out["returned_count"] = len(markets)
        out["note"] = "API liquidity is a discovery hint only; every shortlisted market requires direct on-chain balance/debt/oracle verification."
    # Save the GraphQL schema's market field shape for the next stage.
    introspection = post("""query Introspect { __schema { queryType { fields { name args { name type { kind name ofType { kind name ofType { kind name } } } } type { kind name ofType { kind name ofType { kind name } } } } } } }""")
    if introspection.get("data"):
        fields = introspection["data"]["__schema"]["queryType"]["fields"]
        out["markets_field_schema"] = next((f for f in fields if f["name"] == "markets"), None)
    else:
        out["errors"].append({"introspection": introspection})
    os.makedirs("artifacts/silo_v2", exist_ok=True)
    with open("artifacts/silo_v2/market_discovery.json","w") as f:
        json.dump(out,f,indent=2)
    print(json.dumps(out,indent=2))
    if out["errors"] and not out["markets"]:
        sys.exit(1)

if __name__ == "__main__":
    main()
