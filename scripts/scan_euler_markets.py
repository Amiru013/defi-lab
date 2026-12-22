import requests,json,time
BASE="https://v3.euler.finance/v3"
S=requests.Session();S.headers.update({"User-Agent":"defi-lab-readonly-euler-scan/1.0"})
CHAINS="1,10,8453,42161,43114"
def get(path,params=None):
 r=S.get(BASE+path,params=params,timeout=25);r.raise_for_status();return r.json()
def main():
 rows=[];offset=0
 while offset<10000:
  j=get("/evk/vaults",{"chainId":CHAINS,"limit":100,"offset":offset})
  d=j.get("data") or []; rows+=d
  print("VAULT_PAGE",offset,"COUNT",len(d),"TOTAL",j.get("meta",{}).get("total"))
  if not d or len(d)<100:break
  offset+=100
 print("VAULTS",len(rows))
 # only vaults with >=$10k free cash and at least one dollar of actual supplied assets
 borrow_vaults=[]
 for v in rows:
  supply=float(v.get("totalSupplyUsd") or 0);borrow=float(v.get("totalBorrowsUsd") or 0)
  cash=max(0,supply-borrow)
  if cash>=10000 and supply>10000 and (v.get("visibility") or {}).get("explorableLend",True):
   borrow_vaults.append((cash,v))
 print("BORROW_VAULTS_WITH_CASH",len(borrow_vaults))
 out=[]
 for i,(cash,v) in enumerate(sorted(borrow_vaults,reverse=True,key=lambda x:x[0])):
  cid=v["chainId"];addr=v["address"]
  try:
   d=get(f"/evk/vaults/{cid}/{addr}",{"include":"collaterals"})
   z=d.get("data") or {}
   coll=z.get("collaterals") or []
   for c in coll:
    rec={"chainId":cid,"borrow_vault":addr,"borrow_symbol":v.get("asset",{}).get("symbol"),"borrow_asset":v.get("asset",{}).get("address"),
      "borrow_cash_usd":round(cash,4),"borrow_supply_usd":v.get("totalSupplyUsd"),"borrowed_usd":v.get("totalBorrowsUsd"),
      "utilization":v.get("utilization"),"collateral_vault":c.get("collateral"),"collateral_symbol":c.get("assetSymbol"),
      "collateral_name":c.get("collateralName"),"collateral_asset":c.get("asset"),"borrowLTV":c.get("borrowLTV"),
      "liquidationLTV":c.get("liquidationLTV"),"oracle":z.get("oracle"),"unitOfAccount":z.get("unitOfAccount"),
      "snapshotTimestamp":z.get("snapshotTimestamp"),"visibility":v.get("visibility")}
    out.append(rec)
  except Exception as e:
   print("DETAIL_FAIL",cid,addr,str(e)[:140])
  if i%20==0:time.sleep(.1)
 print("COLLATERAL_PAIRS",len(out))
 with open("euler-market-scan.json","w") as f:json.dump(out,f,indent=2)
 for r in sorted(out,key=lambda x:x["borrow_cash_usd"],reverse=True):
  print(json.dumps(r,separators=(",",":")))
if __name__=="__main__":main()
