#!/usr/bin/env python3
"""Read-only Silo market discovery using live GraphQL introspection."""
import json, os, re, time, urllib.request
URL="https://api-v3.silo.finance"
def post(query):
    req=urllib.request.Request(URL,data=json.dumps({"query":query}).encode(),
      headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-research"})
    try:
        with urllib.request.urlopen(req,timeout=35) as r: return json.loads(r.read().decode())
    except Exception as e: return {"_error":str(e)}
def introspect(name):
    q='''query { __type(name:"%s") { name kind
      fields { name type { kind name ofType { kind name ofType { kind name } } } }
      inputFields { name type { kind name ofType { kind name ofType { kind name } } } }
      enumValues { name } } }'''%name
    return (post(q).get("data") or {}).get("__type")
def named_type(t):
    while t and t.get("ofType"): t=t["ofType"]
    return (t or {}).get("name")
def main():
    out={"source":URL,"mode":"read-only","markets":[],"details":[],"errors":[],"schemas":{}}
    q='''query { markets(limit:100,orderBy:"liquidityUsd",orderDirection:"desc") {
      items { id chainId siloId liquidityUsd } } }'''
    r=post(q)
    if (r.get("data") or {}).get("markets"): out["markets"]=r["data"]["markets"]["items"]
    else: out["errors"].append({"market_list":r})
    for n in ["market","marketPage","token","oracle","silo","lendingProtocol","marketFilter","Query"]:
        out["schemas"][n]=introspect(n) or {"error":"introspection unavailable"}
    scalar=("String","Int","Float","BigInt","Numeric","Boolean")
    mt=out["schemas"].get("market") or {}
    fields=mt.get("fields") or []
    select=[f["name"] for f in fields if named_type(f.get("type")) in scalar or
            (f.get("type") or {}).get("kind")=="ENUM"]
    for f in fields:
        typ=named_type(f.get("type"))
        if typ not in ("token","oracle","silo","lendingProtocol"): continue
        child=out["schemas"].get(typ) or {}
        cf=child.get("fields") or []
        child_select=[c["name"] for c in cf if named_type(c.get("type")) in scalar or
                      (c.get("type") or {}).get("kind")=="ENUM"]
        if child_select: select.append(f['name']+" { "+" ".join(child_select)+" }")
    selection=" ".join(select)
    out["market_selection"]=selection
    # Individual queries prevent oversized alias batches and preserve per-market error attribution.
    for m in out["markets"][:60]:
        mid,cid=m.get("id"),m.get("chainId")
        if not (isinstance(mid,str) and re.fullmatch(r"0x[0-9a-fA-F]{40}",mid) and isinstance(cid,int)): continue
        d=post('''query { market(chainId:%d,id:"%s") { %s } }'''%(cid,mid,selection))
        v=(d.get("data") or {}).get("market")
        if v: out["details"].append(v)
        else: out["errors"].append({"market":mid,"chainId":cid,"response":d})
        time.sleep(0.08)
    os.makedirs("artifacts/silo_v2",exist_ok=True)
    with open("artifacts/silo_v2/market_discovery.json","w") as f: json.dump(out,f,indent=2)
    print(json.dumps({"market_count":len(out["markets"]),"detail_count":len(out["details"]),
      "error_count":len(out["errors"]),"errors":out["errors"][:5],
      "market_selection":selection,"sample_details":out["details"][:5]},indent=2))
    if not out["markets"]: raise SystemExit(1)
if __name__=="__main__": main()
