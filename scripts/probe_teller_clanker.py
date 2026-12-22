#!/usr/bin/env python3
"""Read-only Teller/CLANKER discovery probe. No transactions are broadcast."""
import json, os, re, sys, time, urllib.request
from pathlib import Path
from web3 import Web3

TOKEN = Web3.to_checksum_address("0x1bc0c42215582d5a085795f4badbac3ff36d1bcb")
WETH = Web3.to_checksum_address("0x4200000000000000000000000000000000000006")
USDC = Web3.to_checksum_address("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913")
FACTORY = Web3.to_checksum_address("0x33128a8fC17869897dcE68Ed026d694621f6FDfD")
RPCS = [
    "https://mainnet.base.org",
    "https://base-rpc.publicnode.com",
    "https://base.drpc.org",
]
OUT = Path("artifacts/teller_clanker_probe.json")
OUT.parent.mkdir(exist_ok=True)

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent":"defi-lab-readonly-audit/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "replace")

def rpc_call(w3, to, data):
    return w3.eth.call({"to": to, "data": data})

def decode_string(raw):
    try:
        return Web3.to_text(hexstr=raw[2:]).rstrip("\x00")
    except Exception:
        return None

result = {"network":"Base","chain_id":8453,"token":TOKEN,"checks":{},"warnings":[]}
# Public Teller docs and CLANKER collateral page.
for url, key in [
    ("https://pro.teller.org/collateral/clanker","teller_collateral_page"),
    ("https://pro.teller.org/api/v1/openapi.json","teller_openapi"),
]:
    try:
        body = get(url)
        Path(f"artifacts/{key}.txt").write_text(body[:2_000_000])
        result["checks"][key] = {
            "http_ok": True, "bytes": len(body),
            "addresses": sorted(set(re.findall(r"0x[a-fA-F0-9]{40}", body))),
            "mentions_clanker": "clanker" in body.lower(),
            "mentions_twap": "twap" in body.lower(),
            "pool_terms": [x for x in ["poolAddress","factoryAddress","oracleRoutes","twapInterval","liquidity"] if x.lower() in body.lower()],
        }
    except Exception as e:
        result["checks"][key] = {"http_ok":False,"error":str(e)}

# Connect to a public Base RPC, fail over across providers.
w3 = None
for url in RPCS:
    try:
        candidate = Web3(Web3.HTTPProvider(url, request_kwargs={"timeout":20}))
        if candidate.is_connected() and candidate.eth.chain_id == 8453:
            w3 = candidate
            result["rpc"] = url
            break
    except Exception:
        pass
if w3 is None:
    result["warnings"].append("No public Base RPC responded; on-chain reads were not run.")
else:
    result["block"] = w3.eth.block_number
    erc20_abi = [
        {"name":"name","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
        {"name":"symbol","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
        {"name":"decimals","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]},
        {"name":"totalSupply","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]},
    ]
    token = w3.eth.contract(address=TOKEN, abi=erc20_abi)
    result["token_state"] = {
        "name": token.functions.name().call(),
        "symbol": token.functions.symbol().call(),
        "decimals": token.functions.decimals().call(),
        "total_supply_raw": str(token.functions.totalSupply().call()),
    }
    factory_abi = [{"name":"getPool","type":"function","stateMutability":"view",
        "inputs":[{"type":"address"},{"type":"address"},{"type":"uint24"}],"outputs":[{"type":"address"}]}]
    factory = w3.eth.contract(address=FACTORY, abi=factory_abi)
    pools = []
    for fee in [100,500,3000,10000]:
        try:
            pool = factory.functions.getPool(TOKEN,WETH,fee).call()
            if int(pool,16):
                pools.append({"fee":fee,"pool":pool})
        except Exception as e:
            result["warnings"].append(f"getPool fee {fee}: {e}")
    result["uniswap_v3_token_weth_pools"] = pools
    pool_abi = [
        {"name":"token0","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
        {"name":"token1","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
        {"name":"fee","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"uint24"}]},
        {"name":"liquidity","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"uint128"}]},
        {"name":"slot0","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"uint160"},{"type":"int24"},{"type":"uint16"},{"type":"uint16"},{"type":"uint16"},{"type":"uint8"},{"type":"bool"}]},
        {"name":"observe","type":"function","stateMutability":"view","inputs":[{"type":"uint32[]","name":"secondsAgos"}],"outputs":[{"type":"int56[]"},{"type":"uint160[]"}]},
    ]
    result["pool_state"] = []
    for item in pools:
        try:
            p = w3.eth.contract(address=Web3.to_checksum_address(item["pool"]),abi=pool_abi)
            slot = p.functions.slot0().call()
            rec = {**item,"token0":p.functions.token0().call(),"token1":p.functions.token1().call(),
                   "liquidity_raw":str(p.functions.liquidity().call()),"sqrtPriceX96":str(slot[0]),
                   "tick":slot[1],"observationCardinality":slot[2],"observationCardinalityNext":slot[3]}
            for interval in [5,60,1800]:
                try:
                    ticks,_ = p.functions.observe([interval,0]).call()
                    rec[f"observe_{interval}s"]={"tick_cumulative_delta":str(ticks[1]-ticks[0]),"available":True}
                except Exception as e:
                    rec[f"observe_{interval}s"]={"available":False,"error":str(e)[:250]}
            result["pool_state"].append(rec)
        except Exception as e:
            result["pool_state"].append({**item,"error":str(e)})
    # Check common public lending pool metadata endpoints only if found in public page.
    result["checks"]["read_only_rpc"] = {"chain_id":w3.eth.chain_id,"block":w3.eth.block_number,"usdc":USDC}
# Query Teller's documented read-only borrow-pool endpoint for the exact CLANKER collateral.
# This is a GET only; no wallet, auth secret, signature, or transaction is used.
try:
    api_url = "https://pro.teller.org/api/v1/borrow/pools?chainId=8453&collateralToken=" + TOKEN
    body = get(api_url)
    try:
        parsed = json.loads(body)
    except Exception:
        parsed = {"raw_preview": body[:4000]}
    result["teller_borrow_pools_api"] = {"url": api_url, "http_ok": True, "response": parsed}
    Path("artifacts/teller_borrow_pools_clanker.json").write_text(json.dumps(parsed,indent=2))
except Exception as e:
    result["teller_borrow_pools_api"] = {"http_ok": False, "error": str(e)}

OUT.write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
