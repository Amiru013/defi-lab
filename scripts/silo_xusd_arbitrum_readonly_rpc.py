#!/usr/bin/env python3
"""Read-only Arbitrum validation for Silo xUSD lending market."""
import json, time, urllib.request
from Crypto.Hash import keccak

RPCS=["https://arb1.arbitrum.io/rpc","https://arbitrum-one-rpc.publicnode.com","https://1rpc.io/arb"]
MARKET="0xf0543d476e7906374863091034fe679a7be8ee20"
CONFIG="0x4ce914b0a176bb243f0fcf3799d687474d8c6d21"
ORACLE="0x90c25a2a0c587e943ad758e59ba1a9b1f9c2077e"
TOKEN="0x6eaf19b2fc24552925db245f9ff613157a7dbb4c"
QUOTE="0xf66c3c5661d870a46b0ac1bc7676b03e5f93e4ec"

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
    if "result" in r and r["result"] not in (None,"0x"): return r["result"]
    return None
def uint(hexdata):
    if not hexdata: return None
    return int(hexdata,16)
def address(hexdata):
    if not hexdata or len(hexdata)<42: return None
    return "0x"+hexdata[-40:]
def main():
    out={"mode":"read-only","chain":"Arbitrum One","market":MARKET,"config":CONFIG,"oracle":ORACLE,"token":TOKEN,"checks":{}}
    chain=rpc("eth_chainId",[])
    block=rpc("eth_blockNumber",[])
    out["chain_id"]=uint(chain.get("result"))
    out["block_number"]=uint(block.get("result"))
    for label,addr in [("market",MARKET),("config",CONFIG),("oracle",ORACLE),("collateral_token",TOKEN),("quote_token",QUOTE)]:
        code=rpc("eth_getCode",[addr,"latest"])
        out["checks"][label+"_code_bytes"]=max(0,(len(code.get("result","0x"))-2)//2) if "result" in code else None
    out["market_asset"]=address(call(MARKET,selector("asset()")))
    out["market_total_assets_raw"]=uint(call(MARKET,selector("totalAssets()")))
    out["market_total_supply_raw"]=uint(call(MARKET,selector("totalSupply()")))
    baldata=selector("balanceOf(address)")+MARKET[2:].lower().rjust(64,"0")
    out["underlying_cash_raw"]=uint(call(TOKEN,baldata))
    out["oracle_decimals"]=uint(call(ORACLE,selector("decimals()")))
    desc=call(ORACLE,selector("description()"))
    if desc:
        try:
            b=bytes.fromhex(desc[2:]); n=int(b[:32].hex(),16); out["oracle_description"]=b[32:32+n].decode(errors="replace")
        except Exception: out["oracle_description_raw"]=desc
    latest=call(ORACLE,selector("latestRoundData()"))
    if latest and len(latest)>=2+64*5:
        words=[latest[2+i*64:2+(i+1)*64] for i in range(5)]
        def signed(w):
            x=int(w,16); return x-(1<<256) if x >= 1<<255 else x
        out["latest_round_data"]={"roundId":int(words[0],16),"answer":signed(words[1]),
          "startedAt":int(words[2],16),"updatedAt":int(words[3],16),"answeredInRound":int(words[4],16)}
    else: out["latest_round_data"]="unsupported_or_reverted"
    qsel=selector("quote(uint256,address)")
    qdata=qsel+format(10**18,"064x")+QUOTE[2:].lower().rjust(64,"0")
    q=call(ORACLE,qdata)
    out["oracle_quote_1e18_raw"]=uint(q)
    # Independent market snapshot: DexScreener is only a secondary cross-check, not an oracle.
    try:
        req=urllib.request.Request("https://api.dexscreener.com/latest/dex/tokens/"+TOKEN,
          headers={"User-Agent":"defi-lab-readonly"})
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
