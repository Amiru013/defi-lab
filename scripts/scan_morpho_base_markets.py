import json, requests, time
BASE = "https://api.morpho.org/v0/blue/markets"
S = requests.Session()
S.headers.update({"User-Agent":"defi-lab-readonly-research/1.0"})
def get(url, params=None):
    r=S.get(url,params=params,timeout=25); r.raise_for_status(); return r.json()
def main():
    cursor=None; markets=[]; pages=0
    while pages<20:
        p={"chain_id":8453,"limit":100}
        if cursor: p["cursor"]=cursor
        j=get(BASE,p)
        d=j.get("data",[])
        if isinstance(d,dict): d=d.get("items",[])
        markets += d
        cursor=j.get("cursor") or (j.get("data",{}).get("cursor") if isinstance(j.get("data"),dict) else None)
        pages+=1
        if not cursor or not d: break
    print("PAGES",pages,"MARKETS",len(markets))
    out=[]
    for i,m in enumerate(markets):
        mid=m.get("unique_key") or m.get("market_id")
        if not mid: continue
        sel=f"8453:{mid}"
        try:
            st=get(f"{BASE}/{sel}/state").get("data",{})
            li=get(f"{BASE}/{sel}/liquidity").get("data",{})
            sup=int(st.get("total_supply_assets",0)); bor=int(st.get("total_borrow_assets",0))
            cash=max(0,sup-bor)
            liq=li.get("market_liquidity")
            if isinstance(liq,dict): liq=liq.get("assets") or liq.get("amount")
            if liq is not None:
                try: cash=max(cash,int(liq))
                except: pass
            rec={"market_id":mid,"collateral":m.get("collateral_token"),"loan":m.get("loan_token"),
                 "oracle":m.get("oracle_address"),"lltv":m.get("lltv"),"supply_raw":str(sup),
                 "borrow_raw":str(bor),"cash_raw":str(cash),"state":st,"liquidity":li}
            out.append(rec)
        except Exception as e:
            continue
        if i%50==0: time.sleep(.2)
    out.sort(key=lambda x:int(x["cash_raw"]),reverse=True)
    print("MARKETS_WITH_STATE",len(out))
    for x in out[:150]:
        print(json.dumps({k:x[k] for k in ("market_id","collateral","loan","oracle","lltv","supply_raw","borrow_raw","cash_raw")},separators=(",",":")))
    with open("morpho-base-market-scan.json","w") as f: json.dump(out,f,indent=2)
if __name__=="__main__": main()
