#!/usr/bin/env python3
"""Read-only decode of the reported Monad Morpho transaction and PT wallet balances."""
import json, urllib.request
from pathlib import Path
from eth_hash.auto import keccak

TX="0xd75fb76e0ab6bb78103a9cdca498a4987c44d9a4a014734b91820cf3f4c32ad5"
MORPHO="0xd5d960e8c380b724a48ac59e2df1b2cba4a1eaee"
PT="0xa08a69ab9dd3b04d0992bc7afb2c0b907bbdc147"
WALLETS=["0xf5dc3af6d78957b1877622335770e6b49459a5d2","0x5435b8b0843206fa8fc99453a3112713e6f0fd46"]
RPCS=["https://rpc2.monad.xyz","https://rpc.monad.xyz","https://rpc1.monad.xyz","https://rpc-mainnet.monadinfra.com"]
def rpc(url,method,params):
    req=urllib.request.Request(url,data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-audit/1.0"})
    with urllib.request.urlopen(req,timeout=35) as r: x=json.loads(r.read())
    if x.get("error"): raise RuntimeError(x["error"])
    return x["result"]
def main():
    url=None
    for x in RPCS:
        try:
            if int(rpc(x,"eth_chainId",[]),16)==143: url=x; break
        except Exception: pass
    if not url: raise RuntimeError("No public Monad RPC")
    receipt=rpc(url,"eth_getTransactionReceipt",[TX])
    if not receipt: raise RuntimeError("Transaction receipt unavailable")
    sig="Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)"
    topic="0x"+keccak(sig.encode()).hex()
    decoded=[]
    for log in receipt.get("logs",[]):
        if log["address"].lower()!=MORPHO: continue
        topics=log.get("topics",[])
        if topics and topics[0].lower()==topic.lower():
            words=[log["data"][2+i*64:2+(i+1)*64] for i in range(8)]
            decoded.append({
              "event":"Morpho.Liquidate",
              "market_id":topics[1],
              "caller":"0x"+topics[2][-40:],
              "borrower":"0x"+topics[3][-40:],
              "repaid_assets_raw":str(int(words[0],16)),
              "repaid_shares_raw":str(int(words[1],16)),
              "seized_assets_raw":str(int(words[2],16)),
              "bad_debt_assets_raw":str(int(words[3],16)),
              "bad_debt_shares_raw":str(int(words[4],16))
            })
    balances={}
    for a in WALLETS:
        data="0x70a08231"+a[2:].rjust(64,"0")
        try: balances[a]=str(int(rpc(url,"eth_call",[{"to":PT,"data":data},"latest"]),16)/1e6)
        except Exception as e: balances[a]="ERROR: "+str(e)
    out={"rpc":url,"tx":TX,"status":int(receipt["status"],16),"block":int(receipt["blockNumber"],16),
         "morpho_liquidate_event_topic":topic,"decoded_liquidations":decoded,
         "pt_wallet_balances_latest":balances,
         "interpretation":"A decoded Liquidate event proves liquidation only if present and matching the expected borrower/market. Absence of the event means this tx is not established as a Morpho liquidation."}
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/pt_usdat_tx_decode.json").write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps(out,indent=2))
    if int(receipt["status"],16)!=1: raise SystemExit("Transaction failed")
if __name__=="__main__": main()
