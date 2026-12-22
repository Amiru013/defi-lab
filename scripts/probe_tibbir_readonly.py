import json, os, sys, time
from urllib.request import Request, urlopen
from web3 import Web3

RPCS = [
    "https://rpc.mainnet.chain.robinhood.com",
    "https://robinhood-rpc.publicnode.com",
    "https://rpc.robinhoodchain.com",
]
MORPHO = "0x9d53d5e3bd5e8d4cbfa6db1ca238aea02e651010"
MARKET = "0x08720f9c972a732b26f99dd6245b8835ee14b4b6dedd69923acfe11393a2f654"
TIBBIR = "0x4db7374e966097be94c6680d49156d580f097bbf"
USDG = "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168"
ORACLE = "0xeeb1bf4b122a870a4af86a6e57c4da520531012a"
POOL = "0xae71c955c00d86eef306618f6d727b9a1a47f227"
BASE_FEED = "0xa77974ff6db5d77a82d72b88cfc80be488f6b5ba"

def word(n): return int(n,16)
def enc_addr(a): return a.lower().replace("0x","").rjust(64,"0")
def call(to, sig, args=""):
    data = "0x" + Web3.keccak(text=sig)[:4].hex() + args
    payload = json.dumps({"jsonrpc":"2.0","id":1,"method":"eth_call","params":[{"to":to,"data":data},"latest"]}).encode()
    last = None
    for rpc in RPCS:
        try:
            req=Request(rpc,data=payload,headers={"Content-Type":"application/json"})
            with urlopen(req,timeout=25) as f: out=json.loads(f.read())
            if "error" in out: raise RuntimeError(out["error"])
            return out["result"]
        except Exception as e: last=str(e)
    raise RuntimeError(last)

def raw_call(to,data):
    payload=json.dumps({"jsonrpc":"2.0","id":1,"method":"eth_call","params":[{"to":to,"data":data},"latest"]}).encode()
    last=None
    for rpc in RPCS:
        try:
            req=Request(rpc,data=payload,headers={"Content-Type":"application/json"})
            with urlopen(req,timeout=25) as f: out=json.loads(f.read())
            if "error" in out: raise RuntimeError(out["error"])
            return out["result"]
        except Exception as e: last=str(e)
    raise RuntimeError(last)

def words(hexdata):
    h=hexdata[2:]
    return [int(h[i:i+64],16) for i in range(0,len(h),64)]

def signed(x,bits):
    return x-(1<<bits) if x >= (1<<(bits-1)) else x

def main():
    report={"network":"Robinhood Chain","chain_id":4663,"market_id":MARKET,"rpc_read_only":True}
    report["block_number"]=int(raw_call("0x0000000000000000000000000000000000000000","0x") or "0x0",16) if False else None
    # latest block
    payload=json.dumps({"jsonrpc":"2.0","id":1,"method":"eth_blockNumber","params":[]}).encode()
    for rpc in RPCS:
        try:
            with urlopen(Request(rpc,data=payload,headers={"Content-Type":"application/json"}),timeout=25) as f: report["block_number"]=int(json.loads(f.read())["result"],16)
            break
        except Exception: pass
    if report["block_number"] is None: raise RuntimeError("Could not read block number")
    params=words(call(MORPHO,"idToMarketParams(bytes32)",MARKET[2:].lower().rjust(64,"0")))
    report["market_params"]={"loan_token":"0x"+format(params[0],"040x"),"collateral_token":"0x"+format(params[1],"040x"),"oracle":"0x"+format(params[2],"040x"),"irm":"0x"+format(params[3],"040x"),"lltv":params[4]}
    vals=words(call(MORPHO,"market(bytes32)",MARKET[2:].lower().rjust(64,"0")))
    report["market_state_raw"]={"total_supply_assets":vals[0],"total_supply_shares":vals[1],"total_borrow_assets":vals[2],"total_borrow_shares":vals[3],"last_update":vals[4],"fee":vals[5]}
    report["market_state_usdg"]={"supply":vals[0]/1e6,"borrow":vals[2]/1e6,"idle_cash":(vals[0]-vals[2])/1e6,"utilization_pct":(100*vals[2]/vals[0] if vals[0] else 0)}
    report["oracle_price_raw"]=int(call(ORACLE,"price()")[2:],16)
    # pool state
    slot=words(call(POOL,"slot0()"))
    report["pool_slot0"]={"sqrt_price_x96":slot[0],"tick":signed(slot[1],256),"observation_index":slot[2],"observation_cardinality":slot[3],"observation_cardinality_next":slot[4],"fee_protocol":slot[5],"unlocked":bool(slot[6])}
    report["pool_liquidity"]=int(call(POOL,"liquidity()")[2:],16)
    # observe([60,0]) read only
    obsdata="0x"+Web3.keccak(text="observe(uint32[])")[:4].hex()+"".join([format(32,"064x"),format(2,"064x"),format(60,"064x"),format(0,"064x")])
    obs=words(raw_call(POOL,obsdata))
    # dynamic offsets point to arrays
    off1,off2=obs[0],obs[1]
    raw=raw_call(POOL,obsdata)[2:]
    def arr_at(off):
        n=int(raw[off*2:off*2+64],16)
        out=[]
        for i in range(n):
            x=int(raw[off*2+64+i*64:off*2+128+i*64],16)
            out.append(signed(x,256))
        return out
    report["observe_60s"]={"tick_cumulative":arr_at(off1),"seconds_per_liquidity_cumulative_x128":arr_at(off2)}
    report["token_decimals"]={"TIBBIR":int(call(TIBBIR,"decimals()")[2:],16),"USDG":int(call(USDG,"decimals()")[2:],16)}
    report["historical_design_note"]="Published analysis reports a 60-second Uniswap V3 TWAP for TIBBIR/WETH, converted using Chainlink ETH/USD and USDG/USD."
    print(json.dumps(report,indent=2))
if __name__=="__main__": main()
