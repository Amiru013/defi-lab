import requests,json
U="https://api.morpho.org/graphql"
for q in [
 '{__schema{queryType{name}}}',
 '''query { markets(first:5,orderBy:SupplyAssetsUsd,orderDirection:Desc,where:{chainId_in:[8453]}) { items { uniqueKey collateralAsset { address name symbol decimals } loanAsset { address name symbol decimals } oracle { address } irmAddress lltv state { supplyAssetsUsd borrowAssetsUsd liquidityAssetsUsd utilization } } } }'''
]:
 r=requests.post(U,json={"query":q},timeout=30)
 print("HTTP",r.status_code)
 print(r.text[:20000])
