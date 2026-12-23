#!/usr/bin/env python3
"""Read-only DotOne V3 TWAP/current-price compatibility probe.
No transactions are sent. Tests whether historical observations can be read
for the live WDOTO/USDT pool and compares TWAP-derived prices to spot.
"""
import json, os, time
from web3 import Web3

RPCS = [
    os.getenv("DOTONE_RPC", "https://rpc.dotone.online"),
    "https://1rpc.io/dotone",
]
POOL = Web3.to_checksum_address("0xb33aB49a8C0B1B22a6ADc8DB50595de3221C2a5c")
WDOTO = Web3.to_checksum_address("0x044b2ED77214aeA517e811f5c80980511F8ff326")
USDT = Web3.to_checksum_address("0x218Ccd2ad2450bcA719235b8fED2dBA39540CB30")
POOL_ABI = [
 {"type":"function","name":"token0","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"token1","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"slot0","stateMutability":"view","inputs":[],"outputs":[
  {"type":"uint160"},{"type":"int24"},{"type":"uint16"},{"type":"uint16"},{"type":"uint16"},{"type":"uint8"},{"type":"bool"}]},
 {"type":"function","name":"liquidity","stateMutability":"view","inputs":[],"outputs":[{"type":"uint128"}]},
 {"type":"function","name":"observe","stateMutability":"view","inputs":[{"type":"uint32[]","name":"secondsAgos"}],"outputs":[{"type":"int56[]","name":"tickCumulatives"},{"type":"uint160[]","name":"secondsPerLiquidityCumulativeX128s"}]},
 {"type":"function","name":"observations","stateMutability":"view","inputs":[{"type":"uint256","name":"index"}],"outputs":[{"type":"uint32"},{"type":"int56"},{"type":"uint160"},{"type":"bool"}]},
 {"type":"function","name":"increaseObservationCardinalityNext","stateMutability":"nonpayable","inputs":[{"type":"uint16","name":"observationCardinalityNext"}],"outputs":[]},
]
ERC20_ABI=[{"type":"function","name":"decimals","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}],
},{"type":"function","name":"symbol","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]}]

def signed(v,bits):
    return v-(1<<bits) if v&(1<<(bits-1)) else v

def main():
    out={"checked_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "pool":POOL,"expected_tokens":{"token0":WDOTO,"token1":USDT},
         "rpc_errors":[],"historical_queries":[],"transactions_sent":0}
    w3=None
    for url in RPCS:
        try:
            candidate=Web3(Web3.HTTPProvider(url,request_kwargs={"timeout":25}))
            if candidate.is_connected() and candidate.eth.chain_id==505:
                w3=candidate;out["rpc_used"]=url;break
            out["rpc_errors"].append({"rpc":url,"error":"not connected or chain id != 505"})
        except Exception as e:
            out["rpc_errors"].append({"rpc":url,"error":str(e)})
    if w3 is None:
        raise RuntimeError(json.dumps(out))
    out["chain_id"]=w3.eth.chain_id
    out["block"]=w3.eth.block_number
    block=w3.eth.get_block("latest")
    out["block_timestamp"]=block.timestamp
    out["pool_code_bytes"]=len(w3.eth.get_code(POOL))
    p=w3.eth.contract(address=POOL,abi=POOL_ABI)
    t0=p.functions.token0().call();t1=p.functions.token1().call()
    out["token0"]=t0;out["token1"]=t1
    out["token_order_matches_expected"]=(t0.lower()==WDOTO.lower() and t1.lower()==USDT.lower())
    s=p.functions.slot0().call()
    out["slot0"]={"sqrtPriceX96":str(s[0]),"tick":s[1],"observationIndex":s[2],
                  "observationCardinality":s[3],"observationCardinalityNext":s[4],
                  "feeProtocol":s[5],"unlocked":s[6]}
    out["active_liquidity_raw"]=str(p.functions.liquidity().call())
    c0=w3.eth.contract(address=Web3.to_checksum_address(t0),abi=ERC20_ABI)
    c1=w3.eth.contract(address=Web3.to_checksum_address(t1),abi=ERC20_ABI)
    d0=c0.functions.decimals().call();d1=c1.functions.decimals().call()
    out["token_metadata"]={"token0":{"symbol":c0.functions.symbol().call(),"decimals":d0},
                           "token1":{"symbol":c1.functions.symbol().call(),"decimals":d1}}
    spot=(s[0]/(2**96))**2 * (10**d0)/(10**d1)
    out["spot_token1_per_token0"]=spot
    out["observation_samples"]=[]
    card=s[3]
    for i in range(min(card,32)):
        try:
            o=p.functions.observations(i).call()
            if o[3]:
                out["observation_samples"].append({"index":i,"block_timestamp":o[0],
                    "tick_cumulative":str(o[1]),"seconds_per_liquidity_cumulative_x128":str(o[2]),
                    "initialized":o[3]})
        except Exception as e:
            out["observation_samples"].append({"index":i,"error":str(e)})
    for window in (60,300,900,1800,3600,21600,86400):
        row={"seconds_ago":window}
        try:
            cumulatives,_=p.functions.observe([window,0]).call()
            delta=int(cumulatives[1])-int(cumulatives[0])\n            delta=(delta + (1<<55)) % (1<<56) - (1<<55)
            mean_tick=delta/window
            twap=(1.0001**mean_tick)*(10**d0)/(10**d1)
            row.update({"ok":True,"tick_cumulative_old":str(cumulatives[0]),
                        "tick_cumulative_now":str(cumulatives[1]),
                        "mean_tick":mean_tick,"twap_token1_per_token0":twap,
                        "spot_minus_twap_pct":(spot/twap-1)*100})
        except Exception as e:
            row.update({"ok":False,"error":str(e)})
        out["historical_queries"].append(row)
    # Confirm the probe is read-only: do not call swap, router, or cardinality mutator.
    out["interpretation"]={
      "observe_is_read_only":True,
      "swap_uses_historical_price_automatically":False,
      "swap_execution_price_source":"current pool state (sqrtPriceX96/liquidity), not observe() output",
      "atomic_sequence_possible_in_custom_contract":"A custom caller can read observe(), then execute swap(s) in one transaction; the pool still executes each swap against its then-current state.",
      "important_boundary":"A TWAP can only be queried for windows supported by initialized observations and Oracle interpolation; older requests may revert OLD.",
      "no_swap_or_state_change_attempted":True
    }
    os.makedirs("reports/doto",exist_ok=True)
    with open("reports/doto/dotone_v3_twap_probe.json","w") as f:json.dump(out,f,indent=2)
    print(json.dumps(out,indent=2))

if __name__=="__main__":
    main()
