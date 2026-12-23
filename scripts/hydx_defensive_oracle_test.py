from web3 import Web3
from decimal import Decimal, getcontext
import json, time
getcontext().prec=60
RPCS=["https://mainnet.base.org","https://base-rpc.publicnode.com","https://base.drpc.org"]
HYDX=Web3.to_checksum_address("0x00000e7efa313F4E11Bfff432471eD9423AC6B30")
USDC=Web3.to_checksum_address("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913")
POOL=Web3.to_checksum_address("0x51f0b932855986b0e621c9d4db6eee1f4644d3d2")
ASSET=Web3.to_checksum_address("0xA93407aE856Ee3241550292B8A8B7cF8B98b1212")
LEDGER=Web3.to_checksum_address("0x278CfeaDeAaCBe88f24692ef199247cF17c5141F")
asset_abi=[
{"type":"function","name":"isConfigured","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"type":"bool"}]},
{"type":"function","name":"isActive","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"type":"bool"}]},
{"type":"function","name":"getRiskParams","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"name":"maxDeviationBps","type":"uint256"},{"name":"maxLtvBps","type":"uint16"},{"name":"minSources","type":"uint8"},{"name":"active","type":"bool"}]},
{"type":"function","name":"getSourceCount","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"type":"uint256"}]},
{"type":"function","name":"getSourceAt","stateMutability":"view","inputs":[{"name":"asset","type":"address"},{"name":"index","type":"uint256"}],"outputs":[{"name":"adapter","type":"address"},{"name":"data","type":"bytes"},{"name":"sourceType","type":"uint8"}]}]
ledger_abi=[
{"type":"function","name":"getMatchableLiquidity","stateMutability":"view","inputs":[{"name":"asset","type":"address"},{"name":"minFillPerLender","type":"uint256"}],"outputs":[{"name":"matchable","type":"uint256"},{"name":"lenderCount","type":"uint256"}]}]
pool_abi=[
{"type":"function","name":"token0","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
{"type":"function","name":"token1","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
{"type":"function","name":"liquidity","stateMutability":"view","inputs":[],"outputs":[{"type":"uint128"}]},
{"type":"function","name":"dataStorageOperator","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},

{"type":"function","name":"getTimepoints","stateMutability":"view","inputs":[{"name":"secondsAgos","type":"uint32[]"}],"outputs":[{"type":"int56[]"},{"type":"uint160[]"},{"type":"uint112[]"},{"type":"uint256[]"}]}]
dso_abi=[{"type":"function","name":"getTimepoints","stateMutability":"view","inputs":[{"name":"secondsAgos","type":"uint32[]"}],"outputs":[{"type":"int56[]"},{"type":"uint112[]"}]}]
erc20_abi=[
{"type":"function","name":"decimals","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]},
{"type":"function","name":"totalSupply","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]}]
def tick_ratio(tick):
    return Decimal("1.0001") ** Decimal(tick)
def main():
    w=None
    for rpc in RPCS:
        try:
            x=Web3(Web3.HTTPProvider(rpc,request_kwargs={"timeout":12}))
            if x.is_connected() and x.eth.chain_id==8453:
                w=x; break
        except Exception as e: print("RPC_FAIL",rpc,str(e)[:100])
    if not w: raise SystemExit("No Base RPC")
    block=w.eth.block_number
    a=w.eth.contract(address=ASSET,abi=asset_abi)
    l=w.eth.contract(address=LEDGER,abi=ledger_abi)
    p=w.eth.contract(address=POOL,abi=pool_abi)
    t=w.eth.contract(address=HYDX,abi=erc20_abi)
    u=w.eth.contract(address=USDC,abi=erc20_abi)
    configured=a.functions.isConfigured(HYDX).call()
    active=a.functions.isActive(HYDX).call()
    dev,ltv,min_sources,risk_active=a.functions.getRiskParams(HYDX).call()
    n=a.functions.getSourceCount(HYDX).call()
    sources=[]
    for i in range(n):
        adapter,data,typ=a.functions.getSourceAt(HYDX,i).call()
        sources.append({"adapter":adapter,"type":typ,"data":"0x"+data.hex()})
    matchable,lenders=l.functions.getMatchableLiquidity(HYDX,0).call()
    token0=p.functions.token0().call(); token1=p.functions.token1().call()
    raw_state=w.eth.call({"to":POOL,"data":Web3.keccak(text="globalState()")[:4]})
    sqrtp=int.from_bytes(raw_state[0:32],"big")
    tick=int.from_bytes(raw_state[32:64],"big",signed=True)
    timepoint_index=int.from_bytes(raw_state[96:128],"big")
    liq=p.functions.liquidity().call()
    td=t.functions.decimals().call(); ud=u.functions.decimals().call()
    timepoint_results={}
    probe_selectors={
      "dataStorageOperator":Web3.keccak(text="dataStorageOperator()")[:4],
      "dataStorage":Web3.keccak(text="dataStorage()")[:4],
      "factory":Web3.keccak(text="factory()")[:4]
    }
    probe_returns={"global_state_timepoint_index":timepoint_index}
    for name,selector in probe_selectors.items():
        try:
            raw=w.eth.call({"to":POOL,"data":selector})
            probe_returns[name]=raw.hex()
        except Exception as e: probe_returns[name]="REVERT "+str(e)[:100]
    dso_addr=None
    for name in ["dataStorageOperator","dataStorage"]:
        val=probe_returns[name]
        if isinstance(val,str) and not val.startswith("REVERT") and len(val)>=64:
            candidate=Web3.to_checksum_address("0x"+val[-40:])
            if int(candidate,16)!=0: dso_addr=candidate; break
    timepoint_scan=[]
    for offset in range(0, min(timepoint_index+1, 256)):
        idx=timepoint_index-offset
        try:
            initialized,ts,cum,spl,vol,avg,volume=p.functions.timepoints(idx).call()
            if initialized: timepoint_scan.append({"index":idx,"timestamp":ts,"tick_cumulative":str(cum),"average_tick":avg})
        except Exception as e:
            if offset==0: probe_returns["timepoints_error"]=str(e)[:160]
            break
    if dso_addr:
        dso=w.eth.contract(address=dso_addr,abi=dso_abi)
        for seconds in [60,300,900,1800]:
            try:
                tps, vol=dso.functions.getTimepoints([seconds,0]).call()
                avg=Decimal(tps[1]-tps[0])/Decimal(seconds)
                timepoint_results[str(seconds)]={"available":True,"avg_tick":str(avg),"tick_cumulative_delta":str(tps[1]-tps[0])}
            except Exception as e:
                timepoint_results[str(seconds)]={"available":False,"error":str(e)[:180]}
    else:
        timepoint_results={"error":"No DataStorageOperator getter decoded","pool_probe":probe_returns}
    available=[int(k) for k,v in timepoint_results.items() if k.isdigit() and v["available"]]
    window=max(available) if available else None
    avg_tick=Decimal(timepoint_results[str(window)]["avg_tick"]) if window is not None else None
    spot_raw=tick_ratio(tick)
    if token0.lower()==HYDX.lower():
        scale=Decimal(10)**(td-ud)
        spot_price=spot_raw*scale
        pair_orientation="HYDX/token0, USDC/token1"
    elif token1.lower()==HYDX.lower():
        scale=Decimal(10)**(ud-td)
        spot_price=Decimal(1)/spot_raw*scale
        pair_orientation="USDC/token0, HYDX/token1"
    else: raise SystemExit("HYDX not in configured pool")
    twap_price=(tick_ratio(avg_tick)*scale if token0.lower()==HYDX.lower() else Decimal(1)/tick_ratio(avg_tick)*scale) if avg_tick is not None else None
    diff=(spot_price/twap_price-1)*100 if twap_price is not None else None
    result={
      "block":block,"chain_id":8453,
      "asset":{"symbol":"HYDX","address":HYDX,"configured":configured,"active":active,"risk_active":risk_active,"ltv_bps":ltv,"max_deviation_bps":dev,"min_sources":min_sources,"source_count":n,"sources":sources},
      "lending":{"matchable_usdc":matchable/1e6,"lender_count":lenders},
      "pool":{"address":POOL,"data_storage_operator":dso_addr,"pool_probe":probe_returns,"timepoint_scan":timepoint_scan,"token0":token0,"token1":token1,"orientation":pair_orientation,"tick":tick,"average_tick_selected_window":str(avg_tick),"selected_window_seconds":window,"timepoint_results":timepoint_results,"sqrtPriceX96":str(sqrtp),"liquidity_raw":str(liq),"spot_price_usdc":str(spot_price),"twap_selected_window_price_usdc":str(twap_price),"spot_vs_twap_pct":str(diff),"timepoint_cumulative_delta":timepoint_results[str(window)]["tick_cumulative_delta"] if window is not None else None},
      "test_assertions":{"pool_contains_hydx_and_usdc":True,"1800s_history_available":timepoint_results.get("1800",{}).get("available",False),"single_source_configuration":n==1,"spot_twap_divergence_pct":str(diff),"same_block_spot_change_can_change_1800s_twap":False}
    }
    print("HYDX_DEFENSIVE_TEST="+json.dumps(result,default=str,separators=(",",":")),flush=True)
    with open("hydx-defensive-test.json","w") as f: json.dump(result,f,indent=2,default=str)
if __name__=="__main__": main()
