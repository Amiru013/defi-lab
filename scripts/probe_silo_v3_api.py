import requests, json
u="https://api-v3.silo.finance"
s=requests.Session()
for q in [
 '{ __schema { queryType { name } types { name kind fields { name type { name kind ofType { name kind } } } } } }',
 '{ __type(name:"Query") { fields { name args { name type { name kind ofType { name kind } } } type { name kind ofType { name kind } } } } }'
]:
 r=s.post(u,json={"query":q},timeout=30)
 print("HTTP",r.status_code)
 try:
  j=r.json()
  if "errors" in j: print("ERRORS",json.dumps(j["errors"])[:3000])
  else:
   if "__schema" in j.get("data",{}):
    fields=j["data"]["__schema"]["types"]
    qtype=next((x for x in fields if x["name"]=="Query"),None)
    print("QUERY_FIELDS",json.dumps(qtype,indent=2)[:20000])
   else: print(json.dumps(j.get("data",{}),indent=2)[:20000])
 except Exception as e: print(r.text[:2000],e)
