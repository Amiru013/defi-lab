import requests,json
u="https://api-v3.silo.finance"
for name in ["siloPage","marketPage","tokenPage","lendingProtocolPage"]:
 q='query($n:String!){__type(name:$n){name fields{name type{kind name ofType{kind name ofType{kind name}}}}}}'
 r=requests.post(u,json={"query":q,"variables":{"n":name}},timeout=30)
 print("\\n",name,json.dumps(r.json().get("data",{}).get("__type"),indent=2))
