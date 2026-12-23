#!/usr/bin/env python3
import json, os, time
from web3 import Web3

TOKEN = Web3.to_checksum_address("0xEb710Fbd3cb793BB148342d38FE317Edb7E8Aa31")
RPCS = [
    os.getenv("BSC_RPC", "https://bsc-dataseed.binance.org"),
    "https://1rpc.io/bnb",
    "https://bsc-rpc.publicnode.com",
]
FACTORIES = {
    "PancakeV2": ("0xCA143Ce32Fe78f1f7019d7d551a6402fC5350c73", "v2"),
    "PancakeV3": ("0x0BFbCF9fa4f9C56B0F40a671Ad40E0805A091865", "v3"),
}
QUOTES = {
    "WBNB":"0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c",
    "USDT":"0x55d398326f99059fF775485246999027B3197955",
    "USDC":"0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d",
    "BTCB":"0x7130d2A12B9BCbFAe4f2634d864A1Ee1Ce3Ead9c",
}
ERC20=[{"type":"function","name":"symbol","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},{"type":"function","name":"decimals","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]},{"type":"function","name":"totalSupply","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]},{"type":"function","name":"balanceOf","stateMutability":"view","inputs":[{"type":"address","name":"account"}],"outputs":[{"type":"uint256"}]}]
V2F=[{"type":"function","name":"getPair","stateMutability":"view","inputs":[{"type":"address","name":"tokenA"},{"type":"address","name":"tokenB"}],"outputs":[{"type":"address"}]}]
V2P=[{"type":"function","name":"token0","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},{"type":"function","name":"token1","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},{"type":"function","name":"getReserves","stateMutability":"view","inputs":[],"outputs":[{"type":"uint112"},{"type":"uint112"},{"type":"uint32"}]}]
V3F=[{"type":"function","name":"getPool","stateMutability":"view","inputs":[{"type":"address","name":"tokenA"},{"type":"address","name":"tokenB"},{"type":"uint24","name":"fee"}],"outputs":[{"type":"address"}]}]
V3P=[{"type":"function","name":"token0","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},{"type":"function","name":"token1","stateMutability":"view","inputs":[],"outputs":[{"type":"address"}]},{"type":"function","name":"liquidity","stateMutability":"view","inputs":[],"outputs":[{"type":"uint128"}]},{"type":"function","name":"slot0","stateMutability":"view","inputs":[],"outputs":[{"type":"uint160"},{"type":"int24"},{"type":"uint16"},{"type":"uint16"},{"type":"uint16"},{"type":"uint8"},{"type":"bool"}]}]
def main():
    out={"checked_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"token":TOKEN,"rpc_errors":[],"pools":[]}
    w3=None
    for url in RPCS:
        try:
            x=Web3(Web3.HTTPProvider(url,request_kwargs={"timeout":20}))
            if x.is_connected() and x.eth.chain_id==56:
                w3=x;out["rpc_used"]=url;break
            out["rpc_errors"].append({"rpc":url,"error":"not connected or wrong chain"})
        except Exception as e: out["rpc_errors"].append({"rpc":url,"error":str(e)})
    if w3 is None: raise RuntimeError(json.dumps(out))
    out["chain_id"]=w3.eth.chain_id;out["block"]=w3.eth.block_number
    tc=w3.eth.contract(address=TOKEN,abi=ERC20)
    out["token_info"]={"code_bytes":len(w3.eth.get_code(TOKEN))}
    for fn in ("symbol","decimals","totalSupply"):
        try:
            val=getattr(tc.functions,fn)().call()
            out["token_info"][fn]=str(val) if fn=="totalSupply" else val
        except Exception as e: out["token_info"][fn+"_error"]=str(e)
    for qname,qaddr in QUOTES.items():
        q=Web3.to_checksum_address(qaddr)
        for fname,(faddr,kind) in FACTORIES.items():
            f=Web3.to_checksum_address(faddr)
            row={"factory":fname,"quote":qname,"quote_address":qaddr}
            try:
                if kind=="v2":
                    fc=w3.eth.contract(address=f,abi=V2F);p=fc.functions.getPair(TOKEN,q).call()
                    if int(p,16)==0: row["exists"]=False
                    else:
                        row["exists"]=True;row["pool"]=p
                        pc=w3.eth.contract(address=Web3.to_checksum_address(p),abi=V2P)
                        t0=pc.functions.token0().call();t1=pc.functions.token1().call()
                        r=pc.functions.getReserves().call()
                        row["token0"]=t0;row["token1"]=t1;row["reserves_raw"]=[str(r[0]),str(r[1])]
                        for label,addr,raw in (("reserve0",t0,r[0]),("reserve1",t1,r[1])):
                            c=w3.eth.contract(address=Web3.to_checksum_address(addr),abi=ERC20)
                            row[label]={"symbol":c.functions.symbol().call(),"decimals":c.functions.decimals().call(),"amount":raw/(10**c.functions.decimals().call())}
                else:
                    fc=w3.eth.contract(address=f,abi=V3F)
                    for fee in (100,500,2500,10000):
                        p=fc.functions.getPool(TOKEN,q,fee).call()
                        if int(p,16)!=0:
                            pc=w3.eth.contract(address=Web3.to_checksum_address(p),abi=V3P)
                            s=pc.functions.slot0().call()
                            row.setdefault("pools",[]).append({"fee":fee,"pool":p,"token0":pc.functions.token0().call(),"token1":pc.functions.token1().call(),"active_liquidity":str(pc.functions.liquidity().call()),"sqrtPriceX96":str(s[0]),"tick":s[1]})
                    row["exists"]=bool(row.get("pools"))
            except Exception as e: row["error"]=str(e)
            out["pools"].append(row)
    os.makedirs("reports/doto",exist_ok=True)
    with open("reports/doto/bsc_wdoto_markets.json","w") as f:json.dump(out,f,indent=2)
    print(json.dumps(out,indent=2))
if __name__=="__main__":main()
