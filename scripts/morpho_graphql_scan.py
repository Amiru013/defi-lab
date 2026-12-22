import requests,json
U="https://api.morpho.org/graphql"
for name in ["Query","Market","MarketState","Token","Oracle"]:
 q='query($n:String!){__type(name:$n){name kind fields{name args{name type{kind name ofType{kind name}}} type{kind name ofType{kind name}}}}}'
 r=requests.post(U,json={"query":q,"variables":{"n":name}},timeout=30)
 print("\\nTYPE",name,"HTTP",r.status_code)
 print(r.text[:12000])
