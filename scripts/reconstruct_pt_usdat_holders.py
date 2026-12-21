#!/usr/bin/env python3
"""Read-only reconstruction of PT-USDat holders from ERC-20 Transfer logs on Monad."""
import json, os, time, urllib.request, urllib.parse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

TOKEN="0xa08a69ab9dd3b04d0992bc7afb2c0b907bbdc147"
DEPLOY_TX="0xe8091ca5524c6e7dd15d381eb6d9739667f0ce2d9ffccc374abdff80604959f1"
RPCS=["https://rpc.monad.xyz","https://rpc1.monad.xyz","https://rpc2.monad.xyz","https://monad.drpc.org","https://rpc-mainnet.monadinfra.com"]
MORPHO="0xd5d960e8c380b724a48ac59e2dff1b2cb4a1eaee"
PENDLE_MARKET="0x88c5d8a908834e44b421cb67aec9a931782f9538"
PENDLE_ROUTER="0x888888888889758f76e7103c6cbf23abbf58f946"
SY="0x0898c3346275e79db4892feB1c18875ec154f274".lower()
CURVE="0xfd945d71d4e9609a1fab0ae9c30da8088e7aee1e"
ZERO="0x"+"0"*40
TRANSFER_TOPIC="0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
KNOWN={MORPHO:"Morpho Blue",PENDLE_MARKET:"Pendle PT/SY market",PENDLE_ROUTER:"Pendle router",SY:"SY-USDat",CURVE:"Curve USDat/USDC pool",TOKEN.lower():"PT-USDat token"}
RPC=None
def call(method,params):
    payload=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    req=urllib.request.Request(RPC,data=payload,headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-holder-audit/1.0"})
    with urllib.request.urlopen(req,timeout=35) as res: body=json.loads(res.read().decode())
    if body.get("error"): raise RuntimeError(body["error"])
    return body.get("result")
def quantity(x): return int(x,16)
def addr_topic(t): return "0x"+t[-40:].lower()
def eth_call(to,data,block):
    return call("eth_call",[{"to":to,"data":data},hex(block)])
def main():
    global RPC
    errors=[]
    candidates=[]
    for url in RPCS:
        try:
            cid=call_with_url(url,"eth_chainId")
            if int(cid,16)==143:
                head_candidate=quantity(call_with_url(url,"eth_blockNumber"))
                candidates.append((url,head_candidate))
        except Exception as e: errors.append({"rpc":url,"error":str(e)})
    if not candidates: raise RuntimeError("No Monad RPC passed chainId=143: "+json.dumps(errors))
    # Probe provider-specific eth_getLogs range limits near the head and select the
    # endpoint with the largest accepted range. Some public Monad RPCs cap ranges
    # unusually tightly; do not assume one provider's limit applies to all.
    probes=[]
    for url,head_candidate in candidates:
        max_range=0
        for size in [50000,20000,10000,5000,1000,500,250,100,25,1]:
            lo=max(0,head_candidate-size+1)
            try:
                call_with_url(url,"eth_getLogs") if False else None
                payload=json.dumps({"jsonrpc":"2.0","id":1,"method":"eth_getLogs","params":[{"address":TOKEN,"fromBlock":hex(lo),"toBlock":hex(head_candidate),"topics":[TRANSFER_TOPIC]}]}).encode()
                req=urllib.request.Request(url,data=payload,headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-holder-audit/1.0"})
                with urllib.request.urlopen(req,timeout=35) as res: body=json.loads(res.read().decode())
                if body.get("error"): raise RuntimeError(body["error"])
                max_range=size
                break
            except Exception as e:
                last_error=str(e)
        probes.append({"rpc":url,"head":head_candidate,"max_tested_range":max_range,"last_error":last_error if not max_range else None})
    viable=[p for p in probes if p["max_tested_range"]>0]
    if not viable: raise RuntimeError("No Monad RPC supports eth_getLogs even for one block: "+json.dumps(probes))
    selected=max(viable,key=lambda x:x["max_tested_range"])
    RPC=selected["rpc"]
    head=selected["head"]
    print(json.dumps({"rpc_log_range_probes":probes,"selected_rpc":RPC,"selected_range":selected["max_tested_range"]}),flush=True)
    receipt=call("eth_getTransactionReceipt",[DEPLOY_TX])
    if not receipt: raise RuntimeError("PT deployment transaction receipt unavailable")
    start=quantity(receipt["blockNumber"])
    dec=quantity(eth_call(TOKEN,"0x313ce567",head))
    supply=quantity(eth_call(TOKEN,"0x18160ddd",head))
    if dec>18: raise RuntimeError(f"Unexpected token decimals {dec}")
    holders=set()
    balances=defaultdict(int)
    transfer_count=0
    api_key=os.environ.get("ETHERSCAN_API_KEY","").strip()
    if api_key:
        page=1; page_size=1000
        while True:
            params=urllib.parse.urlencode({"chainid":"143","module":"token","action":"tokenholderlist",
                "contractaddress":TOKEN,"page":page,"offset":page_size,"apikey":api_key})
            req=urllib.request.Request("https://api.etherscan.io/v2/api?"+params,
                headers={"User-Agent":"defi-lab-readonly-holder-audit/1.0"})
            with urllib.request.urlopen(req,timeout=40) as res: payload=json.loads(res.read().decode())
            if payload.get("status")!="1":
                raise RuntimeError("Etherscan tokenholderlist API failed: "+str(payload.get("message"))+" "+str(payload.get("result")))
            rows=payload.get("result") or []
            for row in rows:
                address=row.get("TokenHolderAddress","").lower()
                if address:
                    # Enumerate addresses only; independently verify balances with eth_call.
                    holders.add(address)
            print(json.dumps({"progress":"indexed_holders","page":page,"rows":len(rows),"holders":len(holders)}),flush=True)
            if len(rows)<page_size: break
            page+=1
        transfer_count=None
        holder_source="Etherscan/MonadScan indexed tokenholderlist API"
    else:
        raise RuntimeError("ETHERSCAN_API_KEY is not configured. Monad public RPCs cap eth_getLogs at 500 blocks and returned HTTP 429 during historical scan; add a Standard-plan Etherscan API key as GitHub Actions secret ETHERSCAN_API_KEY, then dispatch PT-USDat holder reconstruction.")
    scanned_to=start-1
    while not api_key and cursor<=head:
        end=min(head,cursor+chunk-1)
        try:
            logs=call("eth_getLogs",[{"address":TOKEN,"fromBlock":hex(cursor),"toBlock":hex(end),"topics":[TRANSFER_TOPIC]}])
        except Exception as e:
            if chunk>250:
                chunk=max(250,chunk//2)
                continue
            raise RuntimeError(f"eth_getLogs failed at {cursor}-{end}: {e}")
        for log in logs:
            topics=log.get("topics",[])
            if len(topics)<3: continue
            sender=addr_topic(topics[1]); receiver=addr_topic(topics[2])
            value=quantity(log["data"])
            if sender!=ZERO:
                balances[sender]-=value; holders.add(sender)
            if receiver!=ZERO:
                balances[receiver]+=value; holders.add(receiver)
            transfer_count+=1
        scanned_to=end
        cursor=end+1
        if chunk<selected['max_tested_range'] and cursor<=head: chunk=min(selected['max_tested_range'],chunk*2)
        print(json.dumps({"progress":"logs","from":start,"to":scanned_to,"head":head,"events":transfer_count,"holders":len(holders)}),flush=True)
    # Verify event-reconstructed supply and query balances for every address seen.
    holder_rows=[]
    for n,address in enumerate(sorted(holders)):
        try:
            actual=quantity(eth_call(TOKEN,"0x70a08231"+address[2:].rjust(64,"0"),head))
        except Exception as e:
            actual=None
            errors.append({"holder":address,"error":str(e)})
        reconstructed=balances[address]
        row={"address":address,"reconstructed_raw":str(reconstructed),"balance_raw":str(actual) if actual is not None else None,
             "balance":(actual/(10**dec)) if actual is not None else None,
             "reconstructed_balance":(reconstructed/(10**dec)) if not api_key else None,"label":KNOWN.get(address,"")}
        if actual is not None and actual>0: holder_rows.append(row)
        if n%100==0: print(json.dumps({"progress":"balances","checked":n+1,"total":len(holders)}),flush=True)
    holder_rows.sort(key=lambda x:int(x["balance_raw"] or "0"),reverse=True)
    verified_sum=sum(int(x["balance_raw"]) for x in holder_rows)
    report={
      "generated_at":datetime.now(timezone.utc).isoformat(),"chain_id":143,"rpc":RPC,
      "token":TOKEN,"deployment_tx":DEPLOY_TX,"deployment_block":start,"snapshot_block":head,
      "decimals":dec,"total_supply":supply/(10**dec),"total_supply_raw":str(supply),
      "transfer_event_count":transfer_count,"holder_source":holder_source,"unique_addresses_seen":len(holders),
      "positive_balance_holders":len(holder_rows),"sum_positive_balances":verified_sum/(10**dec),
      "supply_reconciliation_delta":(supply-verified_sum)/(10**dec),
      "holders_top_100":holder_rows[:100],"known_contracts":KNOWN,"errors":errors,
      "method":holder_source+"; each positive balance re-queried by eth_call at the snapshot block. Read-only; no transactions."
    }
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/pt_usdat_holder_reconstruction.json").write_text(json.dumps(report,indent=2)+"\n")
    md=["# PT-USDat holder reconstruction","",
        f"- Snapshot block: {head}",f"- Deployment block: {start}",f"- Transfer events: {transfer_count}",
        f"- Unique addresses: {len(holders)}",f"- Positive-balance holders: {len(holder_rows)}",
        f"- Total supply: {supply/(10**dec):,.6f} PT",f"- Sum queried balances: {verified_sum/(10**dec):,.6f} PT",
        f"- Reconciliation delta: {(supply-verified_sum)/(10**dec):,.6f} PT","",
        "| Rank | Address | PT balance | Classification |","|---:|---|---:|---|"]
    for i,x in enumerate(holder_rows[:100],1):
        md.append(f"| {i} | {x['address']} | {x['balance']:,.6f} | {x['label'] or 'Unclassified'} |")
    md += ["","## Method and limitations",report["method"],
           "A positive balance is not proof that the holder is willing or able to lend/sell. Contract code and verified source must be inspected before classifying a contract as an acquisition route."]
    Path("artifacts/pt_usdat_holder_reconstruction.md").write_text("\n".join(md)+"\n")
    print("PT_HOLDER_SUMMARY")
    print(json.dumps({k:report[k] for k in ["deployment_block","snapshot_block","transfer_event_count","unique_addresses_seen","positive_balance_holders","total_supply","sum_positive_balances","supply_reconciliation_delta"]},indent=2))
    print("TOP_30")
    print(json.dumps(holder_rows[:30],indent=2))
    if abs(supply-verified_sum)>max(10**dec, supply//100000):
        raise SystemExit("Supply reconciliation failed; inspect missing events or nonstandard token behavior.")
def call_with_url(url,method):
    global RPC
    old=RPC; RPC=url
    try: return call(method,[])
    finally: RPC=old
if __name__=="__main__": main()
