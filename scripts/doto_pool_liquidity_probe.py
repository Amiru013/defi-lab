#!/usr/bin/env python3
import json, os, time
from web3 import Web3

RPCS = [
    os.getenv("DOTO_RPC", "https://rpc.dotone.online"),
    "https://1rpc.io/doto",
]
FACTORIES = [
    "0x97dbc1528eba37d8c35ae54bd21f2c9fe08d6e5e",
    "0x4838275b879a61ef22510be68f5c2bbe1511c730",
]
TOKENS = {
    "WDOTO": "0x044b2ED77214aeA517e811f5c80980511F8ff326",
    "WUSDT_candidate": "0x218Ccd2ad2450bcA719235b8fED2dBA39540CB30",
}
FACTORY_ABI = [{"type":"function","name":"getPool","stateMutability":"view","inputs":[{"name":"tokenA","type":"address"},{"name":"tokenB","type":"address"},{"name":"fee","type":"uint24"}],"outputs":[{"name":"pool","type":"address"}]}]
POOL_ABI = [
 {"type":"function","name":"token0","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"token1","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},
 {"type":"function","name":"liquidity","stateMutability":"view","inputs":[],"outputs":[{"type":"uint128"}]},
 {"type":"function","name":"slot0","stateMutability":"view","inputs":[],"outputs":[{"type":"uint160"},{"type":"int24"},{"type":"uint16"},{"type":"uint16"},{"type":"uint16"},{"type":"uint8"},{"type":"bool"}]},
]
ERC20_ABI = [
 {"type":"function","name":"symbol","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
 {"type":"function","name":"decimals","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]},
 {"type":"function","name":"balanceOf","stateMutability":"view","inputs":[{"name":"account","type":"address"}],"outputs":[{"type":"uint256"}]},
 {"type":"function","name":"totalSupply","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]},
]
def main():
    report={"checked_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"chain_id_expected":505,"tokens":TOKENS,"factories":[],"rpc_errors":[]}
    w3=None
    for url in RPCS:
        try:
            candidate=Web3(Web3.HTTPProvider(url, request_kwargs={"timeout":20}))
            if candidate.is_connected() and candidate.eth.chain_id == 505:
                w3=candidate; report["rpc_used"]=url; break
            report["rpc_errors"].append({"rpc":url,"error":"not connected or wrong chain id"})
        except Exception as e:
            report["rpc_errors"].append({"rpc":url,"error":str(e)})
    if w3 is None:
        raise RuntimeError("No working chain-505 RPC: "+json.dumps(report["rpc_errors"]))
    report["block_number"]=w3.eth.block_number
    token_info={}
    for name,addr in TOKENS.items():
        c=w3.eth.contract(address=Web3.to_checksum_address(addr),abi=ERC20_ABI)
        try:
            token_info[name]={"address":addr,"code_bytes":len(w3.eth.get_code(c.address)),"symbol":c.functions.symbol().call(),"decimals":c.functions.decimals().call(),"total_supply_raw":str(c.functions.totalSupply().call())}
        except Exception as e:
            token_info[name]={"address":addr,"error":str(e),"code_bytes":len(w3.eth.get_code(c.address))}
    report["token_info"]=token_info
    a=Web3.to_checksum_address(TOKENS["WDOTO"])
    b=Web3.to_checksum_address(TOKENS["WUSDT_candidate"])
    for faddr in FACTORIES:
        f=Web3.to_checksum_address(faddr)
        item={"factory":faddr,"code_bytes":len(w3.eth.get_code(f)),"pools":[]}
        try:
            fc=w3.eth.contract(address=f,abi=FACTORY_ABI)
            for fee in (500,3000,10000):
                p=fc.functions.getPool(a,b,fee).call()
                poolrow={"fee":fee,"pool":p}
                if int(p,16)==0:
                    poolrow["exists"]=False
                else:
                    poolrow["exists"]=True
                    pc=w3.eth.contract(address=Web3.to_checksum_address(p),abi=POOL_ABI)
                    t0=pc.functions.token0().call(); t1=pc.functions.token1().call()
                    poolrow["token0"]=t0; poolrow["token1"]=t1
                    poolrow["active_liquidity_raw"]=str(pc.functions.liquidity().call())
                    s=pc.functions.slot0().call()
                    poolrow["sqrtPriceX96"]=str(s[0]); poolrow["tick"]=s[1]; poolrow["observationCardinality"]=s[3]
                    balances={}
                    for label,addr in (("token0",t0),("token1",t1)):
                        tc=w3.eth.contract(address=Web3.to_checksum_address(addr),abi=ERC20_ABI)
                        dec=tc.functions.decimals().call()
                        sym=tc.functions.symbol().call()
                        bal=tc.functions.balanceOf(Web3.to_checksum_address(p)).call()
                        balances[label]={"symbol":sym,"decimals":dec,"balance_raw":str(bal),"balance":bal/(10**dec)}
                    poolrow["pool_token_balances"]=balances
                    poolrow["usdt_side_usd_estimate"]=next((v["balance"] for v in balances.values() if v["symbol"].upper() in ("USDT","WUSDT")),None)
                item["pools"].append(poolrow)
        except Exception as e:
            item["error"]=str(e)
        report["factories"].append(item)
    print(json.dumps(report,indent=2))
    os.makedirs("reports/doto",exist_ok=True)
    with open("reports/doto/pool_liquidity.json","w") as fp: json.dump(report,fp,indent=2)
if __name__=="__main__": main()
