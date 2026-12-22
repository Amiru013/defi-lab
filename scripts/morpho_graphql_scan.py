import requests,json
U="https://api.morpho.org/graphql"
q='''query { __type(name:"Query") { fields { name args { name type { kind name ofType { kind name ofType { kind name } } } type { kind name ofType { kind name } } } } } }'''
r=requests.post(U,json={"query":q},timeout=30)
print("HTTP",r.status_code)
print(r.text[:30000])
