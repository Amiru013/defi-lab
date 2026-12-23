#!/usr/bin/env python3
"""Read-only Silo V2 savUSD/USDC oracle and ERC-4626 accounting validation on Avalanche."""
import json, os, urllib.request
from Crypto.Hash import keccak
RPCS=["https://api.avax.network/ext/bc/C/rpc","https://avalanche-c-chain-rpc.publicnode.com","https://1rpc.io/avax/c"]
API="https://api-v3.silo.finance"
COLLATERAL_MARKET="0xdcffacbed111ba9d59b5e96a85934db91117bdd9"
LOAN_MARKET="0x606fe9a70338e798a292ca22c1f28c829f24048e"
CONFIG="0x"
ORACLE="0x4c60f932ae3a3a75be04919f206dde8fe4cbaf84"
COLLATERAL="0x06d47f3fb376649c3a9dafe069b3d6e35572219e"
UNDERLYING="0x24de8771bc5ddb3362db529fc3358f2df3a0e346"
LOAN_ASSET="0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"
FIELDS="""id chainId protocolId siloId name inputTokenId otherMarketId maxLtv lt borrowed balance supply liquidity borrowedUsd liquidityUsd supplyUsd isBadDebt isWhitelisted
inputToken { id symbol name decimals latestUsdPrice latestUsdPriceTimestamp latestUsdPriceSource }
protocol { name protocolVersion } silo { name configAddress asset1Id asset2Id market1Id market2Id }
solvencyOracleAddress maxLtvOracleAddress solvencyOracle { id baseTokenId quoteTokenId quote quoteTimestamp }"""
def sel(sig):
    h=keccak.new(digest_bits=256); h.update(sig.encode()); return h.hexdigest()[:8]
def rpc(method,params):
    payload=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    errors=[]
    for url in RPCS:
        try:
            req=urllib.request.Request(url,data=payload,headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly"})
            with urllib.request.urlopen(req,timeout=18) as r: v=json.loads(r.read().decode())
            if "result" in v: return {"rpc":url,"result":v["result"]}
            errors.append({"rpc":url,"error":v.get("error")})
        except Exception as e: errors.append({"rpc":url,"error":str(e)})
    return {"errors":errors}
def call(addr,data):
    r=rpc("eth_call",[{"to":addr,"data":"0x"+data},"latest"])
    return r.get("result") if r.get("result") not in (None,"0x") else None
def ui(h): return int(h,16) if h else None
def api_market(mid):
    q='''query { market(chainId:43114,id:"%s") { %s } }'''%(mid,FIELDS)
    req=urllib.request.Request(API,data=json.dumps({"query":q}).encode(),headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly"})
    try:
        with urllib.request.urlopen(req,timeout=30) as r: d=json.loads(r.read().decode())
        return (d.get("data") or {}).get("market") or {"error":d.get("errors")}
    except Exception as e: return {"error":str(e)}
def main():
    out={"mode":"read-only","chain":"Avalanche C-Chain","chain_id":ui(rpc("eth_chainId",[]).get("result")),
      "block_number":ui(rpc("eth_blockNumber",[]).get("result"))}
    out["collateral_market_api"]=api_market(COLLATERAL_MARKET)
    out["loan_market_api"]=api_market(LOAN_MARKET)
    for label,addr in [("savUSD_market",COLLATERAL_MARKET),("USDC_market",LOAN_MARKET),
      ("savUSD_vault",COLLATERAL),("oracle",ORACLE),("avUSD",UNDERLYING),("USDC",LOAN_ASSET)]:
        code=rpc("eth_getCode",[addr,"latest"])
        out[label+"_code_bytes"]=max(0,(len(code.get("result","0x"))-2)//2) if "result" in code else None
    out["savUSD_asset"]=call(COLLATERAL,sel("asset()"))
    out["savUSD_totalAssets_raw"]=ui(call(COLLATERAL,sel("totalAssets()")))
    out["savUSD_totalSupply_raw"]=ui(call(COLLATERAL,sel("totalSupply()")))
    out["savUSD_convertToAssets_1e18_raw"]=ui(call(COLLATERAL,sel("convertToAssets(uint256)")+format(10**18,"064x")))
    out["savUSD_unvested_raw"]=ui(call(COLLATERAL,sel("getUnvestedAmount()")))
    out["savUSD_vestingAmount_raw"]=ui(call(COLLATERAL,sel("vestingAmount()")))
    out["savUSD_lastDistributionTimestamp"]=ui(call(COLLATERAL,sel("lastDistributionTimestamp()")))
    out["savUSD_cooldownDuration"]=ui(call(COLLATERAL,sel("cooldownDuration()")))
    out["avUSD_balance_of_savUSD_raw"]=ui(call(UNDERLYING,sel("balanceOf(address)")+COLLATERAL[2:].lower().rjust(64,"0")))
    out["USDC_cash_in_loan_market_raw"]=ui(call(LOAN_ASSET,sel("balanceOf(address)")+LOAN_MARKET[2:].lower().rjust(64,"0")))
    out["oracle_quote_1_savUSD_raw"]=ui(call(ORACLE,sel("quote(uint256,address)")+format(10**18,"064x")+COLLATERAL[2:].lower().rjust(64,"0")))
    if out.get("savUSD_totalAssets_raw") and out.get("savUSD_totalSupply_raw"):
        ta=out["savUSD_totalAssets_raw"]; ts=out["savUSD_totalSupply_raw"]
        out["exchange_rate_assets_per_share"]=ta/ts
        out["donation_sensitivity"]={}
        for pct in [0.01,0.05,0.10]:
            out["donation_sensitivity"][str(pct)]={"donation_avUSD_raw":int(ta*pct),
              "new_assets_per_share":(ta*(1+pct))/ts,"relative_rate_increase_pct":pct*100,
              "note":"hypothetical direct avUSD donation; no transaction executed; donated value is fully backed"}
    try:
        req=urllib.request.Request("https://api.dexscreener.com/latest/dex/tokens/"+COLLATERAL,headers={"User-Agent":"defi-lab-readonly"})
        with urllib.request.urlopen(req,timeout=20) as r: pairs=json.loads(r.read().decode()).get("pairs") or []
        av=[p for p in pairs if (p.get("chainId") or "").lower()=="avalanche"]
        out["dexscreener_pairs"]=[{"dexId":p.get("dexId"),"pairAddress":p.get("pairAddress"),"priceUsd":p.get("priceUsd"),
          "liquidityUsd":(p.get("liquidity") or {}).get("usd"),"volume24h":(p.get("volume") or {}).get("h24")} for p in av[:10]]
    except Exception as e: out["dexscreener_error"]=str(e)
    print(json.dumps(out,indent=2))
    os.makedirs("artifacts/silo_v2",exist_ok=True)
    with open("artifacts/silo_v2/savusd_avalanche_readonly_validation.json","w") as f: json.dump(out,f,indent=2)
if __name__=="__main__": main()
