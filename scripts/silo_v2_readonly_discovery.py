#!/usr/bin/env python3
"""Read-only Silo V2 market discovery using live GraphQL introspection."""
import json, os, re, time, urllib.request

URL = "https://api-v3.silo.finance"
def post(query):
    req = urllib.request.Request(URL, data=json.dumps({"query":query}).encode(),
        headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-research"})
    try:
        with urllib.request.urlopen(req, timeout=35) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"_error":str(e)}

def introspect(name):
    q = '''query { __type(name:"%s") {
      name kind fields { name type { kind name ofType { kind name ofType { kind name } } } }
      inputFields { name type { kind name ofType { kind name ofType { kind name } } } }
      enumValues { name }
    } }''' % name
    x=post(q)
    return (x.get("data") or {}).get("__type")

def named_type(t):
    while t and t.get("ofType"): t=t["ofType"]
    return (t or {}).get("name")

def main():
    out={"source":URL,"mode":"read-only","markets":[],"details":[],"errors":[],"schemas":{}}
    # The market list is a discovery index, not proof of available borrow liquidity.
    q='''query { markets(limit:100,orderBy:"liquidityUsd",orderDirection:"desc") {
      items { id chainId siloId liquidityUsd }
    } }'''
    r=post(q)
    if not (r.get("data") or {}).get("markets"):
        out["errors"].append({"market_list":r})
    else:
        out["markets"]=r["data"]["markets"]["items"]
    for n in ["market","marketPage","token","oracle","silo","lendingProtocol","marketFilter","Query"]:
        out["schemas"][n]=introspect(n) or {"error":"introspection unavailable"}
    mt=out["schemas"].get("market") or {}
    fields=mt.get("fields") or []
    scalar_fields=[f["name"] for f in fields if named_type(f.get("type")) in
                   ("String","Int","Float","BigInt","Numeric","Boolean") or
                   (f.get("type") or {}).get("kind")=="ENUM"]
    # Build nested selections from introspected object types; only request fields that exist.
    nested={}
    for f in fields:
        typ=named_type(f.get("type"))
        if typ in ("token","oracle","silo","lendingProtocol"):
            child=out["schemas"].get(typ) or {}
            child_fields=child.get("fields") or []
            child_scalars=[c["name"] for c in child_fields if named_type(c.get("type")) in
                ("String","Int","Float","BigInt","Numeric","Boolean") or (c.get("type") or {}).get("kind")=="ENUM"]
            if child_scalars: nested[f["name"]]=typ+" { "+" ".join(child_scalars)+" }"
    selection=" ".join(scalar_fields + list(nested.values()))
    out["market_selection"]=selection
    # Query individually to avoid API internal errors from aliased batches.
    for i,m in enumerate(out["markets"][:60]):
        mid=m.get("id"); cid=m.get("chainId")
        if not (isinstance(mid,str) and re.fullmatch(r"0x[0-9a-fA-F]{40}",mid) and isinstance(cid,int)):
            continue
        d=post('''query { market(chainId:%d,id:"%s") { %s } }'''%(cid,mid,selection))
        v=(d.get("data") or {}).get("market")
        if v: out["details"].append(v)
        else: out["errors"].append({"market":mid,"chainId":cid,"response":d})
        time.sleep(0.08)
    os.makedirs("artifacts/silo_v2",exist_ok=True)
    with open("artifacts/silo_v2/market_discovery.json","w") as f: json.dump(out,f,indent=2)
    print(json.dumps({"market_count":len(out["markets"]),"detail_count":len(out["details"]),
      "errors":out["errors"][:8],"market_selection":selection,
      "sample_details":out["details"][:3],"schema_names":list(out["schemas"])},indent=2))
    if not out["markets"]: raise SystemExit(1)

if __name__=="__main__": main()
