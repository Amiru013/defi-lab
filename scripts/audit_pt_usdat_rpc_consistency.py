#!/usr/bin/env python3
"""Read-only cross-provider Monad RPC consistency and PT-USDat tx log audit."""
import json, urllib.request, time
from pathlib import Path
from eth_hash.auto import keccak

TX = "0xd75fb76e0ab6bb78103a9cdca498a4987c44d9a4a014734b91820cf3f4c32ad5"
MORPHO = "0xd5d960e8c380b724a48ac59e2df1b2cba4a1eaee"
RPCS = [
    "https://rpc.monad.xyz",
    "https://rpc1.monad.xyz",
    "https://rpc2.monad.xyz",
    "https://rpc-mainnet.monadinfra.com",
    "https://monad-mainnet.drpc.org",
    "https://infra.originstake.com/monad/evm",
    "https://monad-mainnet.api.onfinality.io/public",
    "https://monad-rpc.huginn.tech",
    "https://rpc.swiftnodes.io/rpc/monad",
]
EVENTS = [
    "Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)",
    "Borrow(bytes32,address,address,uint256,uint256)",
    "Repay(bytes32,address,address,uint256,uint256)",
    "SupplyCollateral(bytes32,address,address,uint256)",
    "WithdrawCollateral(bytes32,address,address,uint256)",
    "Supply(bytes32,address,address,uint256,uint256)",
    "Withdraw(bytes32,address,address,uint256,uint256)",
    "FlashLoan(address,address,uint256)",
]
def rpc(url, method, params):
    payload = json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    req = urllib.request.Request(url, data=payload, headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-audit/1.1"})
    with urllib.request.urlopen(req, timeout=25) as res:
        body = json.loads(res.read().decode())
    if body.get("error"):
        raise RuntimeError(body["error"])
    return body["result"]
def hx(x):
    return int(x,16) if x else None
def main():
    sigs = {"0x"+keccak(s.encode()).hex():s for s in EVENTS}
    results=[]
    for url in RPCS:
        row={"rpc":url}
        try:
            row["chain_id"]=hx(rpc(url,"eth_chainId",[]))
            if row["chain_id"] != 143:
                row["status"]="wrong_chain"
                results.append(row); continue
            row["latest_block"]=hx(rpc(url,"eth_blockNumber",[]))
            receipt=rpc(url,"eth_getTransactionReceipt",[TX])
            if receipt is None:
                row["receipt"]="not_found"
                row["status"]="ok_no_receipt"
                results.append(row); continue
            bn=hx(receipt["blockNumber"])
            row["receipt_status"]=hx(receipt["status"])
            row["receipt_block"]=bn
            row["receipt_block_hash"]=receipt.get("blockHash")
            row["tx_from"]=receipt.get("from")
            row["tx_to"]=receipt.get("to")
            try:
                block=rpc(url,"eth_getBlockByNumber",[hex(bn),False])
                row["block_hash_lookup"]=block.get("hash") if block else None
                row["block_hash_matches_receipt"]=bool(block and block.get("hash","").lower()==receipt.get("blockHash","").lower())
            except Exception as e:
                row["block_lookup_error"]=str(e)
            decoded=[]
            for log in receipt.get("logs",[]):
                topics=log.get("topics",[])
                event=sigs.get(topics[0].lower()) if topics else None
                item={"address":log.get("address"),"event_signature":event,"topics":topics,"data":log.get("data")}
                if log.get("address","").lower()==MORPHO:
                    item["morpho_log"]=True
                decoded.append(item)
            row["log_count"]=len(decoded)
            row["morpho_logs"]=[x for x in decoded if x.get("morpho_log")]
            row["all_logs"]=decoded
            row["status"]="ok"
        except Exception as e:
            row["status"]="error"
            row["error"]=str(e)
        results.append(row)
        print(json.dumps({"progress":url,"status":row["status"],"latest_block":row.get("latest_block"),"receipt_block":row.get("receipt_block")}),flush=True)
        time.sleep(0.15)
    good=[x for x in results if x.get("status")=="ok"]
    heights=[x["latest_block"] for x in results if x.get("latest_block") is not None]
    receipt_blocks=[x["receipt_block"] for x in good]
    hashes=[x["receipt_block_hash"].lower() for x in good if x.get("receipt_block_hash")]
    out={
      "tx":TX,"expected_chain_id":143,"rpc_count":len(RPCS),"successful_rpc_count":len(good),
      "latest_block_min":min(heights) if heights else None,"latest_block_max":max(heights) if heights else None,
      "receipt_block_values":sorted(set(receipt_blocks)),
      "receipt_block_hash_values":sorted(set(hashes)),
      "canonical_receipt_hash_consensus":len(set(hashes))==1 if hashes else False,
      "morpho_event_signatures":EVENTS,
      "providers":results,
      "interpretation":"Read-only comparison only. A transaction is not classified as a Morpho liquidation unless a Liquidate event is emitted by the configured Morpho contract. Different receipt block hashes or receipt block numbers across chainId=143 providers require investigation before combining snapshots."
    }
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/pt_usdat_rpc_consistency.json").write_text(json.dumps(out,indent=2)+"\n")
    print("FINAL_AUDIT_RESULT")
    print(json.dumps(out,indent=2))
if __name__=="__main__":
    main()
