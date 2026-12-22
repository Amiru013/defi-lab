import requests,json
u="https://api-v3.silo.finance"
types=["silo","market","marketFilter","siloFilter","token","asset","oracle","marketState"]
for name in types:
 q='query($n:String!){__type(name:$n){name kind fields{name args{name type{kind name ofType{kind name ofType{kind name}}}} type{kind name ofType{kind name}}} inputFields{name type{kind name ofType{kind name}}}}}'
 r=requests.post(u,json={"query":q,"variables":{"n":name}},timeout=30)
 print("\\nTYPE",name,"HTTP",r.status_code)
 try: print(json.dumps(r.json().get("data",{}).get("__type"),indent=2)[:12000])
 except Exception: print(r.text[:1000])
