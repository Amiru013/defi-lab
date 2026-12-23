#!/usr/bin/env python3
"""Read-only validation of Silo V2 Arbitrum wstUSR/USDC oracle and market state."""
import json, os, urllib.request
from Crypto.Hash import keccak
RPCS=["https://arb1.arbitrum.io/rpc","https://arbitrum-one-rpc.publicnode.com","https://1rpc.io/arb"]
API="https://api-v3.silo.finance"
COLLATERAL_MARKET="0x9cf01d5da5c382199da0cc029560d5d4f698dd76"
LOAN_MARKET="0xa9a4bd976dbcfc2b89f554467ac85e2c758e2618"
CONFIG="0x6b5ac2967a03908b5e9af6288d86c7139f586b3f"
ORACLE="0x836a1ab8151db99ce5d4978d535595eb1604425e"
COLLATERAL="0x66cfbd79257dc5217903a36293120282548e2254"
LOAN_ASSET="0xaf88d065e77c8cc2239327c5edb3a432268e5831"
FIELDS="""id chainId protocolId siloId name inputTokenId otherMarketId sTokenId spTokenId dTokenId
solvencyOracleAddress maxLtvOracleAddress maxLtv lt borrowed balance supply liquidity borrowedUsd
liquidityUsd supplyUsd isBadDebt isWhitelisted inputToken { id symbol name decimals latestUsdPrice latestUsdPriceTimestamp latestUsdPriceSource }
protocol { name protocolVersion } silo { name configAddress asset1Id asset2Id market1Id market2Id }
solvencyOracle { id baseTokenId quoteTokenId quote quoteTimestamp }
maxLtvOracle { id baseTokenId quoteTokenId quote quoteTimestamp }"""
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
def addr(h): return "0x"+h[-40:] if h and len(h)>=42 else None
def api_market(mid):
    q='''query { market(chainId:42161,id:"%s") { %s } }'''%(mid,FIELDS)
    req=urllib.request.Request(API,data=json.dumps({"query":q}).encode(),headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly"})
    try:
        with urllib.request.urlopen(req,timeout=30) as r: d=json.loads(r.read().decode())
        return (d.get("data") or {}).get("market") or {"error":d.get("errors")}
    except Exception as e: return {"error":str(e)}
def market_state(market,token):
    return {"code_bytes":max(0,(len(rpc("eth_getCode",[market,"latest"]).get("result","0x"))-2)//2),
      "asset":addr(call(market,sel("asset()"))),
      "totalAssets_raw":ui(call(market,sel("totalAssets()"))),
      "totalSupply_raw":ui(call(market,sel("totalSupply()"))),
      "underlying_cash_raw":ui(call(token,sel("balanceOf(address)")+market[2:].lower().rjust(64,"0")))}
def main():
    out={"mode":"read-only","chain":"Arbitrum One","chain_id":ui(rpc("eth_chainId",[]).get("result")),
      "block_number":ui(rpc("eth_blockNumber",[]).get("result"))}
    out["collateral_market_api"]=api_market(COLLATERAL_MARKET)
    out["loan_market_api"]=api_market(LOAN_MARKET)
    out["collateral_market_chain"]=market_state(COLLATERAL_MARKET,COLLATERAL)
    out["loan_market_chain"]=market_state(LOAN_MARKET,LOAN_ASSET)
    out["oracle_code_bytes"]=max(0,(len(rpc("eth_getCode",[ORACLE,"latest"]).get("result","0x"))-2)//2)
    out["oracle_decimals"]=ui(call(ORACLE,sel("decimals()")))
    desc=call(ORACLE,sel("description()"))
    if desc:
        try:
            b=bytes.fromhex(desc[2:]); off=int(b[:32].hex(),16); n=int(b[off:off+32].hex(),16)
            out["oracle_description"]=b[off+32:off+32+n].decode(errors="replace")
        except Exception: out["oracle_description_raw"]=desc
    latest=call(ORACLE,sel("latestRoundData()"))
    if latest and len(latest)>=322:
        w=[latest[2+i*64:2+(i+1)*64] for i in range(5)]
        def signed(z):
            v=int(z,16); return v-(1<<256) if v >= 1<<255 else v
        out["oracle_latest_round"]={"roundId":int(w[0],16),"answer":signed(w[1]),"startedAt":int(w[2],16),
          "updatedAt":int(w[3],16),"answeredInRound":int(w[4],16)}
    else: out["oracle_latest_round"]="unsupported_or_reverted"
    qsel=sel("quote(uint256,address)")
    out["oracle_quote_1_wstusr_raw"]=ui(call(ORACLE,qsel+format(10**18,"064x")+COLLATERAL[2:].lower().rjust(64,"0")))
    try:
        req=urllib.request.Request("https://api.dexscreener.com/latest/dex/tokens/"+COLLATERAL,headers={"User-Agent":"defi-lab-readonly"})
        with urllib.request.urlopen(req,timeout=20) as r: pairs=json.loads(r.read().decode()).get("pairs") or []
        arb=[p for p in pairs if (p.get("chainId") or "").lower()=="arbitrum"]
        out["dexscreener_arbitrum_pairs"]=[{"dexId":p.get("dexId"),"pairAddress":p.get("pairAddress"),
          "baseToken":p.get("baseToken"),"quoteToken":p.get("quoteToken"),"priceUsd":p.get("priceUsd"),
          "liquidityUsd":(p.get("liquidity") or {}).get("usd"),"volume24h":(p.get("volume") or {}).get("h24"),
          "url":p.get("url")} for p in arb[:10]]
    except Exception as e: out["dexscreener_error"]=str(e)
    print(json.dumps(out,indent=2))
    os.makedirs("artifacts/silo_v2",exist_ok=True)
    with open("artifacts/silo_v2/wstusr_arbitrum_rpc_validation.json","w") as f: json.dump(out,f,indent=2)
if __name__=="__main__": main()
