#!/usr/bin/env python3
"""Read-only Silo market API and schema probe. No signer or transaction methods."""
import json, os, sys, urllib.request

URL = "https://api-v3.silo.finance"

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
    q = """query listMarketsByLiquidity {
      markets(limit: 100, orderBy: "liquidityUsd", orderDirection: "desc") {
        items { id siloId liquidityUsd }
      }
    }"""
    r = post(q)
    if r.get("data"):
        out["markets"] = r["data"].get("markets",{}).get("items",[])
        out["returned_count"] = len(out["markets"])
    else:
        out["errors"].append({"market_query":r})
    introspection = post("""query Introspect {
      __schema { queryType { fields {
        name args { name type { kind name ofType { kind name ofType { kind name } } } }
        type { kind name ofType { kind name ofType { kind name } } }
      } } }
    }""")
    if introspection.get("data"):
        qfields = introspection["data"]["__schema"]["queryType"]["fields"]
        out["query_fields"] = [{"name":x["name"],"args":x["args"],"type":x["type"]} for x in qfields]
        out["market_root_field"] = next((x for x in qfields if x["name"]=="market"),None)
        out["silo_root_field"] = next((x for x in qfields if x["name"]=="silo"),None)
        out["market_page_type"] = post("""query { __type(name:"marketPage") { name fields { name type { kind name ofType { kind name ofType { kind name } } } } } }""")
        out["market_type_upper"] = post("""query { __type(name:"Market") { name fields { name type { kind name ofType { kind name ofType { kind name } } } } } }""")
        out["market_type_lower"] = post("""query { __type(name:"market") { name fields { name type { kind name ofType { kind name ofType { kind name } } } } } }""")
    else:
        out["errors"].append({"introspection":introspection})
    os.makedirs("artifacts/silo_v2",exist_ok=True)
    with open("artifacts/silo_v2/market_discovery.json","w") as f: json.dump(out,f,indent=2)
    print(json.dumps(out,indent=2))
    if out["errors"] and not out["markets"]: sys.exit(1)

if __name__=="__main__": main()
