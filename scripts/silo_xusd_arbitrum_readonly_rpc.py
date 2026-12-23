#!/usr/bin/env python3
"""Read-only Arbitrum validation for Silo xUSD lending market and paired USDC market."""
import json, urllib.request
from Crypto.Hash import keccak
RPCS=["https://arb1.arbitrum.io/rpc","https://arbitrum-one-rpc.publicnode.com","https://1rpc.io/arb"]
API="https://api-v3.silo.finance"
MARKET="0xf0543d476e7906374863091034fe679a7be8ee20"
PAIR="0xacb7432a4bb15402ce2afe0a7c9d5b738604f6f9"
CONFIG="0x4ce914b0a176bb243f0fcf3799d687474d8c6d21"
ORACLE="0x90c25a2a0c587e943ad758e59ba1a9b1f9c2077e"
TOKEN="0x6eaf19b2fc24552925db245f9ff613157a7dbb4c"
QUOTE="0xf66c3c5661d870a46b0ac1bc7676b03e5f93e4ec"
SELECTION="""id chainId protocolId siloId name inputTokenId otherMarketId sTokenId spTokenId dTokenId
solvencyOracleAddress solvencyOracleId maxLtvOracleAddress maxLtvOracleId maxLtv lt
borrowed balance supply liquidity borrowedUsd liquidityUsd supplyUsd isBadDebt isWhitelisted
inputToken { id symbol name decimals latestUsdPrice latestUsdPriceTimestamp latestUsdPriceSource }
protocol { name protocolVersion } silo { name configAddress asset1Id asset2Id market1Id market2Id }
solvencyOracle { id baseTokenId quoteTokenId quote quoteTimestamp }
maxLtvOracle { id baseTokenId quoteTokenId quote quoteTimestamp }"""
def selector(sig):
    h=keccak.new(digest_bits=256); h.update(sig.encode()); return h.hexdigest()[:8]
def rpc(method,params):
    payload=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    errors=[]
    for url in RPCS:
        try:
            req=urllib.request.Request(url,data=payload,headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly"})
            with urllib.request.urlopen(req,timeout=18) as r: out=json.loads(r.read().decode())
            if "result" in out: return {"rpc":url,"result":out["result"]}
            errors.append({"rpc":url,"error":out.get("error")})
        except Exception as e: errors.append({"rpc":url,"error":str(e)})
    return {"errors":errors}
def call(addr,data):
    r=rpc("eth_call",[{"to":addr,"data":"0x"+data},"latest"])
    return r.get("result") if r.get("result") not in (None,"0x") else None
def uint(h): return int(h,16) if h else None
def address(h): return "0x"+h[-40:] if h and len(h)>=42 else None
def market_api(mid):
    q='''query { market(chainId:42161,id:"%s") { %s } }'''%(mid,SELECTION)
    req=urllib.request.Request(API,data=json.dumps({"query":q}).encode(),
      headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly"})
    try:
        with urllib.request.urlopen(req,timeout=30) as r: x=json.loads(r.read().decode())
        return (x.get("data") or {}).get("market") or {"error":x.get("errors")}
    except Exception as e: return {"error":str(e)}
def market_chain_snapshot(mid,token):
    return {"code_bytes":max(0,(len(rpc("eth_getCode",[mid,"latest"]).get("result","0x"))-2)//2),
      "asset":address(call(mid,selector("asset()"))),
      "totalAssets_raw":uint(call(mid,selector("totalAssets()"))),
      "totalSupply_raw":uint(call(mid,selector("totalSupply()"))),
      "underlying_cash_raw":uint(call(token,selector("balanceOf(address)")+mid[2:].lower().rjust(64,"0")))}
def main():
    out={"mode":"read-only","chain":"Arbitrum One","chain_id":uint(rpc("eth_chainId",[]).get("result")),
         "block_number":uint(rpc("eth_blockNumber",[]).get("result"))}
    out["xusd_market_api"]=market_api(MARKET)
    out["paired_usdc_market_api"]=market_api(PAIR)
    out["xusd_market_chain"]=market_chain_snapshot(MARKET,TOKEN)
    pair_asset=out["paired_usdc_market_api"].get("inputToken",{}).get("id") if isinstance(out["paired_usdc_market_api"],dict) else None
    if pair_asset: out["paired_usdc_market_chain"]=market_chain_snapshot(PAIR,pair_asset)
    out["oracle_code_bytes"]=max(0,(len(rpc("eth_getCode",[ORACLE,"latest"]).get("result","0x"))-2)//2)
    out["oracle_decimals"]=uint(call(ORACLE,selector("decimals()")))
    desc=call(ORACLE,selector("description()"))
    if desc:
        try:
            b=bytes.fromhex(desc[2:]); off=int(b[:32].hex(),16); n=int(b[off:off+32].hex(),16); out["oracle_description"]=b[off+32:off+32+n].decode(errors="replace")
        except Exception: out["oracle_description_raw"]=desc
    latest=call(ORACLE,selector("latestRoundData()"))
    if latest and len(latest)>=322:
        w=[latest[2+i*64:2+(i+1)*64] for i in range(5)]
        def signed(z):
            v=int(z,16); return v-(1<<256) if v >= 1<<255 else v
        out["oracle_latest_round"]={"roundId":int(w[0],16),"answer":signed(w[1]),"startedAt":int(w[2],16),
          "updatedAt":int(w[3],16),"answeredInRound":int(w[4],16)}
    else: out["oracle_latest_round"]="unsupported_or_reverted"
    qsel=selector("quote(uint256,address)")
    out["oracle_quote_1_xusd_raw"]=uint(call(ORACLE,qsel+format(10**6,"064x")+TOKEN[2:].lower().rjust(64,"0")))
    out["oracle_quote_1e18_xusd_raw"]=uint(call(ORACLE,qsel+format(10**18,"064x")+TOKEN[2:].lower().rjust(64,"0")))
    try:
        req=urllib.request.Request("https://api.dexscreener.com/latest/dex/tokens/"+TOKEN,headers={"User-Agent":"defi-lab-readonly"})
        with urllib.request.urlopen(req,timeout=20) as r: pairs=json.loads(r.read().decode()).get("pairs") or []
        arb=[p for p in pairs if (p.get("chainId") or "").lower()=="arbitrum"]
        out["dexscreener_arbitrum_pairs"]=[{"dexId":p.get("dexId"),"pairAddress":p.get("pairAddress"),
          "baseToken":p.get("baseToken"),"quoteToken":p.get("quoteToken"),"priceUsd":p.get("priceUsd"),
          "liquidityUsd":(p.get("liquidity") or {}).get("usd"),"volume24h":(p.get("volume") or {}).get("h24"),
          "url":p.get("url")} for p in arb[:10]]
    except Exception as e: out["dexscreener_error"]=str(e)
    print(json.dumps(out,indent=2))
    with open("artifacts/silo_v2/xusd_arbitrum_rpc_validation.json","w") as f: json.dump(out,f,indent=2)
if __name__=="__main__": main()
