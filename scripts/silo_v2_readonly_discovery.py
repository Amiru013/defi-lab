#!/usr/bin/env python3
"""Read-only Silo GraphQL schema discovery; no chain writes."""
import json, os, urllib.request

URL = "https://api-v3.silo.finance"

def post(query):
    req = urllib.request.Request(URL, data=json.dumps({"query": query}).encode(),
        headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-research"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"_error": str(e)}

def main():
    out = {"source":URL, "mode":"read-only", "errors":[]}
    q = '''query {
      markets(limit:100, orderBy:"liquidityUsd", orderDirection:"desc") {
        items { id chainId siloId liquidityUsd }
      }
    }'''
    m = post(q)
    out["market_query"] = m
    # Introspect exact GraphQL type names and the root field argument signatures.
    names = ["Query","Market","MarketPage","MarketItem","MarketFilter","MarketOrderBy",
             "Token","Oracle","Silo","LendingProtocol"]
    out["schemas"] = {}
    for n in names:
        x = post('''query { __type(name:"%s") {
          name kind fields { name args { name type { kind name ofType { kind name ofType { kind name } } } }
          type { kind name ofType { kind name ofType { kind name } } } }
          inputFields { name type { kind name ofType { kind name ofType { kind name } } } }
          enumValues { name }
        } }''' % n)
        out["schemas"][n] = x.get("data",{}).get("__type") or x
    os.makedirs("artifacts/silo_v2",exist_ok=True)
    with open("artifacts/silo_v2/schema_discovery.json","w") as f: json.dump(out,f,indent=2)
    print(json.dumps(out,indent=2))

if __name__ == "__main__":
    main()
