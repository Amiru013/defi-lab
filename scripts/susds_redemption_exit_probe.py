#!/usr/bin/env python3
"""Read-only sUSDS redemption capacity and USDS->USDT aggregator quote probe. CI trigger revision."""
import json, os, sys, time, urllib.parse, urllib.request
from decimal import Decimal, getcontext
from pathlib import Path
from eth_hash.auto import keccak

getcontext().prec = 60
VAULT="0xa3931d71877c0e7a3148cb7eb4463524fec27fbd"
USDS="0xdc035d45d973e3ec169d2276ddab16f1e407384f"
USDT="0xdac17f958d2ee523a2206206994597c13d831ec7"
RPCS=[
 "https://ethereum-rpc.publicnode.com",
 "https://eth.drpc.org",
 "https://eth-mainnet.public.blastapi.io",
 "https://eth.llamarpc.com",
 "https://1rpc.io/eth",
 "https://cloudflare-eth.com",
]
def req_json(url, data=None, headers=None, timeout=25):
    h={"user-agent":"defi-lab-readonly-research/1.0","accept":"application/json"}
    if headers: h.update(headers)
    body=json.dumps(data).encode() if data is not None else None
    if body: h["content-type"]="application/json"
    r=urllib.request.Request(url,data=body,headers=h)
    with urllib.request.urlopen(r,timeout=timeout) as x: return json.loads(x.read())
def rpc(url, method, params):
    d=req_json(url,{"jsonrpc":"2.0","id":1,"method":method,"params":params})
    if "error" in d: raise RuntimeError(d["error"])
    return d["result"]
def selector(sig): return "0x"+keccak(sig.encode())[:4].hex()
def word(n): return int(n).to_bytes(32,"big").hex()
def call(url,to,data,block):
    return int(rpc(url,"eth_call",[{"to":to,"data":data},block]),16)
def fmt(raw,dec): return str(Decimal(raw)/(Decimal(10)**dec))
def main():
    errors=[]; endpoint=None
    for u in RPCS:
        try:
            if int(rpc(u,"eth_chainId",[]),16)!=1: raise RuntimeError("wrong chain")
            block=rpc(u,"eth_getBlockByNumber",["latest",False])
            tag=block["number"]
            asset=call(u,VAULT,selector("asset()"),tag)
            total_assets=call(u,VAULT,selector("totalAssets()"),tag)
            total_supply=call(u,VAULT,selector("totalSupply()"),tag)
            share_dec=call(u,VAULT,selector("decimals()"),tag)
            asset_dec=call(u,USDS,selector("decimals()"),tag)
            vault_asset_bal=call(u,USDS,selector("balanceOf(address)")+VAULT[2:].lower().rjust(64,"0"),tag)
            if asset.to_bytes(20,"big").hex().lower()!=USDS[2:].lower():
                raise RuntimeError("sUSDS asset() did not match expected USDS")
            one_share=10**share_dec
            rate=call(u,VAULT,selector("convertToAssets(uint256)")+word(one_share),tag)
            endpoint=u; break
        except Exception as e: errors.append({"rpc":u,"error":str(e)[:250]})
    if not endpoint: raise RuntimeError("all RPCs failed: "+json.dumps(errors))
    scenarios=[]
    for susds in [Decimal("10000"),Decimal("100000"),Decimal("639960")]:
        raw_shares=int(susds*(10**share_dec))
        out=call(endpoint,VAULT,selector("previewRedeem(uint256)")+word(raw_shares),tag)
        scenarios.append({"susds_in":str(susds),"usds_preview_raw":str(out),"usds_preview":fmt(out,asset_dec)})
    quotes=[]
    # ParaSwap's public price endpoint: indicative, read-only quotes, not execution guarantees.
    for s in scenarios:
        amount=int(Decimal(s["usds_preview_raw"]))
        qurl="https://api.paraswap.io/prices/?"+urllib.parse.urlencode({
          "srcToken":USDS,"destToken":USDT,"amount":str(amount),
          "srcDecimals":str(asset_dec),"destDecimals":"6","side":"SELL",
          "network":"1","version":"6.2","maxImpact":"1000"
        })
        try:
            q=req_json(qurl,timeout=35)
            pr=q.get("priceRoute",{})
            dest=int(pr.get("destAmount","0"))
            quotes.append({"susds_in":s["susds_in"],"usds_in":s["usds_preview"],
              "usdt_out":fmt(dest,6) if dest else None,
              "effective_usdt_per_usds":str(Decimal(dest)/(Decimal(amount)/Decimal(10**asset_dec))) if dest and amount else None,
              "gas_cost_usd":pr.get("gasCostUSD"),"price_route_present":bool(pr),
              "error":q.get("error") if not pr else None})
        except Exception as e:
            quotes.append({"susds_in":s["susds_in"],"usds_in":s["usds_preview"],"error":str(e)[:400]})
    result={
      "chain_id":1,"block_number":int(tag,16),"block_timestamp":int(block["timestamp"],16),
      "rpc":endpoint,"rpc_failures":errors,"vault":VAULT,"asset":USDS,
      "asset_matches_expected":True,"share_decimals":share_dec,"asset_decimals":asset_dec,
      "total_assets_usds":fmt(total_assets,asset_dec),
      "total_supply_susds":fmt(total_supply,share_dec),
      "usds_balance_held_directly_by_vault":fmt(vault_asset_bal,asset_dec),
      "assets_per_share":fmt(rate,asset_dec),
      "redemption_previews":scenarios,"paraswap_indicative_quotes":quotes,
      "limitations":[
       "All chain reads are eth_call at one pinned latest block; no transaction was sent.",
       "previewRedeem is a contract preview, not proof that the entire amount can be paid at once under all external conditions.",
       "ParaSwap price routes are indicative and can change before inclusion; gas, MEV, route availability and actual execution are not guaranteed.",
       "This probe does not test Morpho liquidation, flash-loan funding, or execute a swap."
      ]
    }
    Path("reports").mkdir(exist_ok=True)
    Path("reports/susds-usdt-redemption-exit-probe.json").write_text(json.dumps(result,indent=2)+"\n")
    lines=[
      "# sUSDS -> USDS -> USDT exit-path probe",
      "",
      f"- Ethereum block: **{result['block_number']}**",
      f"- RPC: `{endpoint}`",
      f"- Vault asset(): **{USDS}** (verified)",
      f"- sUSDS totalAssets: **{result['total_assets_usds']} USDS**",
      f"- sUSDS totalSupply: **{result['total_supply_susds']} sUSDS**",
      f"- USDS held directly by vault: **{result['usds_balance_held_directly_by_vault']}**",
      f"- convertToAssets(1 sUSDS): **{result['assets_per_share']} USDS**",
      "",
      "## Redemption previews",
      "",
      "| sUSDS input | previewRedeem output (USDS) |",
      "|---:|---:|",
    ]
    for x in scenarios: lines.append(f"| {x['susds_in']} | {x['usds_preview']} |")
    lines += ["","## Indicative USDS -> USDT quotes","","| sUSDS input | USDS input | USDT output | Effective rate | Gas USD | Status |","|---:|---:|---:|---:|---:|---|"]
    for q in quotes:
      lines.append(f"| {q['susds_in']} | {q['usds_in']} | {q.get('usdt_out') or 'N/A'} | {q.get('effective_usdt_per_usds') or 'N/A'} | {q.get('gas_cost_usd') or 'N/A'} | {'quote returned' if q.get('price_route_present') else q.get('error','no route')} |")
    lines += ["","## Limitations",""]+["- "+x for x in result["limitations"]]
    Path("reports/susds-usdt-redemption-exit-probe.md").write_text("\n".join(lines)+"\n")
    print(json.dumps(result,indent=2))
if __name__=="__main__":
    try: main()
    except Exception as e:
      print("FATAL:",repr(e),file=sys.stderr); raise
