#!/usr/bin/env python3
"""Read-only public Morpho API enumeration of PT-USDat/USDC borrower collateral."""
import json, urllib.request
from eth_hash.auto import keccak
from datetime import datetime, timezone
from pathlib import Path

MARKET="0x093bd94086b08a013c96dc0776ebf663e9300e742a2c14479211cc35da6c3439"
TOKEN="0xa08a69ab9dd3b04d0992bc7afb2c0b907bbdc147"
RPCS=["https://rpc2.monad.xyz","https://rpc.monad.xyz","https://rpc1.monad.xyz","https://rpc-mainnet.monadinfra.com"]
MORPHO_API="https://api.morpho.org/v0/blue/markets/143:"+MARKET+"/borrow-positions"
def http_json(url):
    req=urllib.request.Request(url,headers={"User-Agent":"defi-lab-readonly-morpho-position-audit/1.0","Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=40) as res: return json.loads(res.read().decode())
def rpc(url,method,params):
    payload=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    req=urllib.request.Request(url,data=payload,headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-morpho-position-audit/1.0"})
    with urllib.request.urlopen(req,timeout=30) as res: body=json.loads(res.read().decode())
    if body.get("error"): raise RuntimeError(body["error"])
    return body["result"]
def safe_probe(rpc_url,address):
    def data(sig,args=""):
        return "0x"+keccak(sig.encode())[:4].hex()+args
    def call(sig,args=""):
        return rpc(rpc_url,"eth_call",[{"to":address,"data":data(sig,args)},"latest"])
    out={}
    try:
        raw=call("getOwners()")[2:]
        offset=int(raw[:64],16)*2
        count=int(raw[offset:offset+64],16)
        out["owners"]=["0x"+raw[offset+64+i*64+24:offset+64+(i+1)*64] for i in range(count)]
    except Exception as e: out["owners_error"]=str(e)
    try: out["threshold"]=int(call("getThreshold()"),16)
    except Exception as e: out["threshold_error"]=str(e)
    try: out["guard"]="0x"+call("getGuard()")[-40:]
    except Exception as e: out["guard_error"]=str(e)
    try:
        args=("0x"+"0"*39+"1").rjust(64,"0")+hex(10)[2:].rjust(64,"0")
        raw=call("getModulesPaginated(address,uint256)",args)[2:]
        offset=int(raw[:64],16)*2
        count=int(raw[offset:offset+64],16)
        out["modules"]=["0x"+raw[offset+64+i*64+24:offset+64+(i+1)*64] for i in range(count)]
    except Exception as e: out["modules_error"]=str(e)
    return out

def main():
    rows=[]; cursor=None; indexed_block=None; page=0
    while True:
        url=MORPHO_API+"?limit=1000"+("&cursor="+urllib.parse.quote(cursor,safe="") if cursor else "")
        result=http_json(url)
        data=result.get("data",[])
        indexed_block=result.get("last_indexed_block",indexed_block)
        rows.extend(data); page+=1
        print(json.dumps({"progress":"morpho_positions","page":page,"rows":len(rows),"last_indexed_block":indexed_block}),flush=True)
        cursor=result.get("cursor")
        if not cursor: break
    rpc_url=None; head=None
    for candidate in RPCS:
        try:
            if int(rpc(candidate,"eth_chainId",[]),16)==143:
                rpc_url=candidate; head=int(rpc(candidate,"eth_blockNumber",[]),16); break
        except Exception: pass
    if not rpc_url: raise RuntimeError("No Monad RPC available for independent PT balanceOf checks")
    dec=int(rpc(rpc_url,"eth_call",[{"to":TOKEN,"data":"0x313ce567"},"latest"]),16)
    oracle="0x597921a5b5ad74a0bf573fd7b58f80c383dcdab2"
    oracle_price=int(rpc(rpc_url,"eth_call",[{"to":oracle,"data":"0x"+keccak(b"price()")[:4].hex()},"latest"]),16)
    lltv=915000000000000000
    holders=[]
    for i,p in enumerate(rows):
        address=p["borrower_address"].lower()
        data="0x70a08231"+address[2:].rjust(64,"0")
        try: balance=int(rpc(rpc_url,"eth_call",[{"to":TOKEN,"data":data},"latest"]),16)
        except Exception as e: balance=None
        try:
            code=rpc(rpc_url,"eth_getCode",[address,"latest"])
            code_bytes=max(0,(len(code)-2)//2)
        except Exception: code_bytes=None
        coll=int(p["collateral_assets"])
        debt=int(p["borrow_assets"])
        health=(coll*oracle_price/1e36*(lltv/1e18)/debt) if debt else None
        kind="contract" if code_bytes and code_bytes>0 else "EOA" if code_bytes==0 else "unknown"
        safe=safe_probe(rpc_url,address) if kind=="contract" else None
        holders.append({"borrower":address,"borrower_type":kind,"code_bytes":code_bytes,"safe_probe":safe,
                        "collateral_pt":coll/(10**dec),"collateral_raw":str(coll),
                        "borrow_usdc":debt/1e6,"borrow_raw":str(debt),"health_factor":health,
                        "wallet_pt_balance":balance/(10**dec) if balance is not None else None,
                        "wallet_pt_balance_raw":str(balance) if balance is not None else None})
        if (i+1)%100==0: print(json.dumps({"progress":"balance_checks","checked":i+1,"total":len(rows)}),flush=True)
    holders.sort(key=lambda x:int(x["collateral_raw"]),reverse=True)
    sum_coll=sum(int(x["collateral_raw"]) for x in holders)
    out={"generated_at":datetime.now(timezone.utc).isoformat(),"chain_id":143,"market_id":MARKET,
         "token":TOKEN,"morpho_api":MORPHO_API,"morpho_last_indexed_block":indexed_block,
         "rpc":rpc_url,"rpc_snapshot_block":head,"oracle_price_raw":str(oracle_price),"oracle_price":oracle_price/1e36,
         "lltv":lltv/1e18,"decimals":dec,"active_borrower_count":len(holders),
         "sum_borrower_collateral_pt":sum_coll/(10**dec),"borrowers":holders,
         "method":"Public Morpho Read API paginated borrower positions; borrower wallet PT balances independently read by eth_call. Read-only."}
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/pt_usdat_morpho_borrowers.json").write_text(json.dumps(out,indent=2)+"\n")
    md=["# PT-USDat Morpho borrower collateral map","",f"- Morpho indexed block: {indexed_block}",
        f"- RPC snapshot block: {head}",f"- Active borrowers: {len(holders)}",
        f"- Sum borrower collateral: {sum_coll/(10**dec):,.6f} PT",
        f"- Oracle price: {oracle_price/1e36:.12f} USDC/PT",f"- LLTV: {lltv/1e18:.1%}","",
        "| Rank | Borrower | Type | Collateral PT | Debt USDC | Health | Wallet PT |",
        "|---:|---|---|---:|---:|---:|---:|"]
    for i,x in enumerate(holders,1):
        md.append(f"| {i} | {x['borrower']} | {x['borrower_type']} | {x['collateral_pt']:,.6f} | {x['borrow_usdc']:,.6f} | {x['health_factor']:.6f} | {x['wallet_pt_balance'] if x['wallet_pt_balance'] is not None else 'RPC error'} |")
    md += ["","## Interpretation","Borrower collateral is held by Morpho as pledged collateral and is not freely transferable by an outside attacker. Wallet PT balances are separate and do not include collateral held by Morpho."]
    Path("artifacts/pt_usdat_morpho_borrowers.md").write_text("\n".join(md)+"\n")
    print("MORPHO_BORROWER_SUMMARY")
    print(json.dumps({"indexed_block":indexed_block,"rpc_block":head,"borrowers":len(holders),
       "sum_collateral_pt":sum_coll/(10**dec),"oracle_price":oracle_price/1e36,
       "top_10":holders[:10],"all_borrowers":holders},indent=2))
if __name__=="__main__":
    import urllib.parse
    main()
