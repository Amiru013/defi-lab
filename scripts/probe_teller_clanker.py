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


# Read-only flash-size stress: quote WETH->CLANKER swaps at USD-notional sizes.
# This is a Quoter eth_call, not a broadcast transaction and not a completed flash loan.
try:
    from decimal import Decimal, getcontext
    getcontext().prec = 60
    QUOTER = Web3.to_checksum_address("0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a")
    quoter_abi = [{
        "name":"quoteExactInputSingle","type":"function","stateMutability":"nonpayable",
        "inputs":[{"name":"params","type":"tuple","components":[
            {"name":"tokenIn","type":"address"},{"name":"tokenOut","type":"address"},
            {"name":"amountIn","type":"uint256"},{"name":"fee","type":"uint24"},
            {"name":"sqrtPriceLimitX96","type":"uint160"}]}],
        "outputs":[{"name":"amountOut","type":"uint256"},{"name":"sqrtPriceX96After","type":"uint160"},
                   {"name":"initializedTicksCrossed","type":"uint32"},{"name":"gasEstimate","type":"uint256"}]}]
    quoter = w3.eth.contract(address=QUOTER, abi=quoter_abi)
    # WETH/USDC pool is used only to translate USD notional to WETH.
    weth_usdc = Web3.to_checksum_address(factory.functions.getPool(WETH, USDC, 500).call())
    if int(weth_usdc,16) == 0:
        weth_usdc = Web3.to_checksum_address(factory.functions.getPool(WETH, USDC, 3000).call())
    wu_abi = [{"name":"token0","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
              {"name":"token1","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
              {"name":"slot0","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"uint160"},{"type":"int24"},{"type":"uint16"},{"type":"uint16"},{"type":"uint16"},{"type":"uint8"},{"type":"bool"}]}]
    wu = w3.eth.contract(address=weth_usdc,abi=wu_abi)
    wu0,wu1=wu.functions.token0().call(),wu.functions.token1().call()
    wus=wu.functions.slot0().call()[0]
    raw_ratio=(Decimal(wus)**2)/(Decimal(2)**192)
    weth_usdc_price = raw_ratio if wu0.lower()==WETH.lower() else (Decimal(1)/raw_ratio)
    # Convert raw token ratio to human USDC per WETH (18 vs 6 decimals).
    if wu0.lower()==WETH.lower():
        eth_usd = weth_usdc_price * Decimal(10**12)
    else:
        eth_usd = (Decimal(1)/raw_ratio) * Decimal(10**12)
    sizes=[100000,200000,300000,400000,500000,750000,1000000]
    stress={"weth_usdc_pool":weth_usdc,"eth_usd_from_pool":str(eth_usd),"usd_sizes":[]}
    for usd in sizes:
        weth_in = int((Decimal(usd)/eth_usd)*Decimal(10**18))
        row={"usd_notional":usd,"weth_in_raw":str(weth_in),"quotes":[]}
        for item in pools:
            fee=item["fee"]
            if fee not in (3000,10000): 
                continue
            try:
                pool_addr=Web3.to_checksum_address(item["pool"])
                p=w3.eth.contract(address=pool_addr,abi=pool_abi)
                before=p.functions.slot0().call()[0]
                out,after,crossed,gas=quoter.functions.quoteExactInputSingle((WETH,TOKEN,weth_in,fee,0)).call()
                before_price=(Decimal(before)**2)/(Decimal(2)**192)*eth_usd
                after_price=(Decimal(after)**2)/(Decimal(2)**192)*eth_usd
                row["quotes"].append({
                    "pool":pool_addr,"fee":fee,"clanker_out_raw":str(out),
                    "spot_price_usd_before":str(before_price),
                    "spot_price_usd_after_quote":str(after_price),
                    "spot_move_pct":str((after_price/before_price-1)*100),
                    "initialized_ticks_crossed":crossed,"gas_estimate":gas
                })
            except Exception as e:
                row["quotes"].append({"fee":fee,"error":str(e)[:500]})
        stress["usd_sizes"].append(row)
    result["flash_size_stress_quotes"] = stress
except Exception as e:
    result["flash_size_stress_quotes"]={"error":str(e)}

# Persist the complete report including the stress-quote section added above.
OUT.write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))


# Read-only flash liquidity and pool inventory checks. No flash loan is initiated.
try:
    balancer_vault=Web3.to_checksum_address("0xBA12222222228d8Ba445958a75a0704d566BF2C8")
    erc20_balance_abi=[{"name":"balanceOf","type":"function","stateMutability":"view",
                        "inputs":[{"name":"account","type":"address"}],"outputs":[{"type":"uint256"}]}]
    flash_sources={}
    for sym,token_addr,dec in [("WETH",WETH,18),("USDC",USDC,6)]:
        c=w3.eth.contract(address=token_addr,abi=erc20_balance_abi)
        bal=c.functions.balanceOf(balancer_vault).call()
        flash_sources.setdefault("BalancerV2Vault",{})[sym]={"raw":str(bal),"human":str(Decimal(bal)/Decimal(10**dec))}
    # Pool balances are not the same as active liquidity, but bound what can be flashed from that pool.
    pool_inventory=[]
    for item in pools:
        paddr=Web3.to_checksum_address(item["pool"])
        pc=w3.eth.contract(address=paddr,abi=erc20_balance_abi)
        b0=pc.functions.balanceOf(paddr).call()
        b1=pc.functions.balanceOf(paddr).call()
        p=w3.eth.contract(address=paddr,abi=pool_abi)
        t0=p.functions.token0().call(); t1=p.functions.token1().call()
        c0=w3.eth.contract(address=Web3.to_checksum_address(t0),abi=erc20_balance_abi)
        c1=w3.eth.contract(address=Web3.to_checksum_address(t1),abi=erc20_balance_abi)
        pool_inventory.append({"pool":paddr,"fee":item["fee"],"token0":t0,"token1":t1,
            "token0_balance_raw":str(c0.functions.balanceOf(paddr).call()),
            "token1_balance_raw":str(c1.functions.balanceOf(paddr).call()),
            "active_liquidity_raw":str(p.functions.liquidity().call())})
    result["flash_liquidity_readonly"]={"sources":flash_sources,"clanker_weth_pool_inventory":pool_inventory}
except Exception as e:
    result["flash_liquidity_readonly"]={"error":str(e)}
OUT.write_text(json.dumps(result,indent=2))
print(json.dumps(result.get("flash_liquidity_readonly",{}),indent=2))


# Aave V3 Base flash-loan availability (read-only eth_call).
try:
    aave_pool=Web3.to_checksum_address("0xA238Dd80C259a72e81d7e4664a9801593F98d1c5")
    pool_abi_a=[
      {"name":"FLASHLOAN_PREMIUM_TOTAL","type":"function","stateMutability":"view","inputs":[],"outputs":[{"type":"uint128"}]},
      {"name":"getReserveData","type":"function","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],
       "outputs":[{"name":"data","type":"tuple","components":[
        {"name":"configuration","type":"uint256"},{"name":"liquidityIndex","type":"uint128"},
        {"name":"currentLiquidityRate","type":"uint128"},{"name":"variableBorrowIndex","type":"uint128"},
        {"name":"currentVariableBorrowRate","type":"uint128"},{"name":"currentStableBorrowRate","type":"uint128"},
        {"name":"lastUpdateTimestamp","type":"uint40"},{"name":"id","type":"uint16"},
        {"name":"aTokenAddress","type":"address"},{"name":"stableDebtTokenAddress","type":"address"},
        {"name":"variableDebtTokenAddress","type":"address"},{"name":"interestRateStrategyAddress","type":"address"},
        {"name":"accruedToTreasury","type":"uint128"},{"name":"unbacked","type":"uint128"},
        {"name":"isolationModeTotalDebt","type":"uint128"}]}]}
    ]
    ap=w3.eth.contract(address=aave_pool,abi=pool_abi_a)
    premium=ap.functions.FLASHLOAN_PREMIUM_TOTAL().call()
    av={}
    for sym,tok,dec in [("WETH",WETH,18),("USDC",USDC,6)]:
        rd=ap.functions.getReserveData(tok).call()
        atok=Web3.to_checksum_address(rd[8])
        bal=w3.eth.contract(address=tok,abi=erc20_balance_abi).functions.balanceOf(atok).call()
        av[sym]={"aToken":atok,"available_underlying_raw":str(bal),
                 "available_underlying":str(Decimal(bal)/Decimal(10**dec))}
    result["aave_flash_loan_readonly"]={"pool":aave_pool,"premium_bps":premium,"reserves":av}
except Exception as e:
    result["aave_flash_loan_readonly"]={"error":str(e)}
OUT.write_text(json.dumps(result,indent=2))
print(json.dumps(result.get("aave_flash_loan_readonly",{}),indent=2))

# Trigger isolated fork test workflow.

# Re-run fork suite with forge-std installed.

# Trigger corrected forge remapping.

# Trigger checksum-corrected fork tests.

# Trigger WETH-funded fork test run.

# Trigger SwapRouter02 ABI correction test.

# Trigger zero-seed repayment check.
