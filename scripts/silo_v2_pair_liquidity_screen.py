#!/usr/bin/env python3
"""Read-only paired-market liquidity screen for Silo V2 markets discovered in the top 100 API index."""
import json, os, time, urllib.request
URL="https://api-v3.silo.finance"
PAIRS=[
 (42161,"0xacb7432a4bb15402ce2afe0a7c9d5b738604f6f9"),
 (42161,"0xa9a4bd976dbcfc2b89f554467ac85e2c758e2618"),
 (1,"0xaecc5f8d7d9b4be5bd5f00dabcda820399c727d7"),
 (43114,"0xdcffacbed111ba9d59b5e96a8595f1f7"), # placeholder replaced below
 (42161,"0x86b1c293e56cbac04d9c15a1af2ef1d2050ff6cd"),
 (42161,"0xefa3b356ff48f8e234f2eb1157e43115468d191a"),
 (43114,"0x28c8ef0a8a54fa1061032481c7bde5f7c9be199f"),
 (43114,"0x1e517ffe67373301d3c7779d0dd33b150015f687"),
 (42161,"0xfc1ac64e5afd67465b29d14d0dc1d1d081016394"),
 (43114,"0xa487c4f2017a2d674302a70f8df4c0803ca3601a"),
 (42161,"0x5333d421ef1e8ff8314e5bdbd2abd119a9a08456"),
 (1,"0xdb81e17b5ce19e9b2f64b378f98d88e4ca6726e7"),
 (1,"0x1a132e4e90d66e2f4fcdc99420f204d46f907adb"),
 (43114,"0x672b77f0538b53dc117c9ddfeb7377a678d321a6"),
 (42161,"0x3613d1789583c790d30f3c6c7786a4f36f81c6ec"),
 (1,"0x8361b9b3ee700d2a4cd82454582b06899f90005d"),
 (1,"0xa6f6887ed116f3c41497a837a0319264a2eef3fa"),
 (1,"0x20157af3e8c059b6ab834ab9cb6b0222b7703cba"),
 (43114,"0xa919d365f210dcc2287d1cf6b0900fdb9134f87e"),
 (42161,"0x892826bde29d0bfaba00220f7d9fd42d02c36955"),
 (1,"0xbd3d27fed526279fd2dba4f21b6e0d0c56fa25af"),
 (42161,"0x89513dce1441fe314d21c663d17231a193946aee"),
 (43114,"0x606fe9a70338e798a292ca22c1f28c829f24048e"),
 (1,"0xc7289acb49770613bbc4f687fdc986aa7a69a81c"),
 (42161,"0x1cf4649a2b38747f8e3e70e00f6fa5aeb14a12ba"),
 (42161,"0x630f0226cd92b4ddd2cc0009442b360acebfe8c7"),
 (42161,"0xed5ef6ee1139dbc3d48b1e5336b4a9f1c240fb6f"),
 (1,"0x160287e2d3fdcde9e91317982fc1cc01c1f94085"),
 (1,"0x4902f25cf6486840f9ded17a6b3af74fe107fffc"),
 (1,"0x4b23774af35dc1bba9243069c7b11b6947cc8121"),
]
FIELDS="""id chainId protocolId siloId name inputTokenId otherMarketId maxLtv lt borrowed balance supply liquidity borrowedUsd liquidityUsd supplyUsd isBadDebt isWhitelisted
inputToken { id symbol name decimals latestUsdPrice latestUsdPriceTimestamp latestUsdPriceSource }
protocol { name protocolVersion }
silo { name configAddress asset1Id asset2Id market1Id market2Id }
solvencyOracleAddress maxLtvOracleAddress
solvencyOracle { id baseTokenId quoteTokenId quote quoteTimestamp }
maxLtvOracle { id baseTokenId quoteTokenId quote quoteTimestamp }"""
def post(q):
    req=urllib.request.Request(URL,data=json.dumps({"query":q}).encode(),
      headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly"})
    try:
        with urllib.request.urlopen(req,timeout=30) as r: return json.loads(r.read().decode())
    except Exception as e: return {"_error":str(e)}
def main():
    out={"source":URL,"mode":"read-only","requested":len(PAIRS),"markets":[],"errors":[]}
    for cid,mid in PAIRS:
        d=post('''query { market(chainId:%d,id:"%s") { %s } }'''%(cid,mid,FIELDS))
        v=(d.get("data") or {}).get("market")
        if v: out["markets"].append(v)
        else: out["errors"].append({"chainId":cid,"market":mid,"response":d})
        time.sleep(0.08)
    os.makedirs("artifacts/silo_v2",exist_ok=True)
    with open("artifacts/silo_v2/paired_market_liquidity.json","w") as f: json.dump(out,f,indent=2)
    print(json.dumps({"requested":len(PAIRS),"returned":len(out["markets"]),"errors":len(out["errors"]),
      "markets":[{"chainId":m.get("chainId"),"name":m.get("name"),"symbol":(m.get("inputToken") or {}).get("symbol"),
       "liquidity":m.get("liquidity"),"liquidityUsd":m.get("liquidityUsd"),"borrowedUsd":m.get("borrowedUsd"),
       "maxLtv":m.get("maxLtv"),"oracle":m.get("solvencyOracleAddress"),"badDebt":m.get("isBadDebt")} for m in out["markets"]]},indent=2))
if __name__=="__main__": main()
