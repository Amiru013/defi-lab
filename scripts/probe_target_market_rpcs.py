#!/usr/bin/env python3
"""Read-only public RPC reachability probe for the wsrUSD and PT-USDat markets."""
import json
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ENDPOINTS = {
    "ethereum": [
        "https://ethereum-rpc.publicnode.com",
        "https://eth.drpc.org",
        "https://1rpc.io/eth",
        "https://rpc.ankr.com/eth",
        "https://cloudflare-eth.com",
    ],
    "monad": [
        "https://rpc.monad.xyz",
        "https://rpc1.monad.xyz",
        "https://rpc2.monad.xyz",
        "https://monad.drpc.org",
        "https://rpc-mainnet.monadinfra.com",
    ],
}

def rpc(url, method):
    payload = json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":[]}).encode()
    req = urllib.request.Request(url, data=payload, headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-probe/1.0"})
    started = time.monotonic()
    with urllib.request.urlopen(req, timeout=15) as response:
        body = json.loads(response.read().decode())
    elapsed = round((time.monotonic() - started) * 1000, 1)
    if "error" in body:
        raise RuntimeError(str(body["error"]))
    return body.get("result"), elapsed

def probe(chain, url):
    row = {"chain":chain, "url":url, "ok":False}
    try:
        chain_id, t1 = rpc(url, "eth_chainId")
        block, t2 = rpc(url, "eth_blockNumber")
        row.update(ok=True, chain_id=chain_id, latest_block=int(block,16), latency_ms=round(t1+t2,1))
        expected = "0x1" if chain == "ethereum" else "0x8f"
        row["chain_id_match"] = chain_id.lower() == expected
        if chain_id.lower() != expected:
            row["warning"] = f"Expected chain id {expected}"
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"
    return row

def main():
    rows=[]
    for chain, urls in ENDPOINTS.items():
        for url in urls:
            row=probe(chain,url)
            rows.append(row)
            print(json.dumps(row, sort_keys=True), flush=True)
    summary={}
    for chain in ENDPOINTS:
        good=[x for x in rows if x["chain"]==chain and x["ok"] and x.get("chain_id_match")]
        summary[chain]={"tested":len(ENDPOINTS[chain]),"reachable_correct_chain":len(good),"working_endpoints":[x["url"] for x in good]}
    output={"checked_at":datetime.now(timezone.utc).isoformat(),"purpose":"RPC reachability only; no transactions or state changes","summary":summary,"endpoints":rows}
    Path("artifacts/target_market_rpc_probe.json").parent.mkdir(parents=True,exist_ok=True)
    Path("artifacts/target_market_rpc_probe.json").write_text(json.dumps(output,indent=2)+"\n")
    print("\nSUMMARY")
    print(json.dumps(summary,indent=2))
    if not any(x["ok"] and x.get("chain_id_match") for x in rows):
        raise SystemExit("No public RPC endpoint returned the expected chain ID.")

if __name__ == "__main__":
    main()
