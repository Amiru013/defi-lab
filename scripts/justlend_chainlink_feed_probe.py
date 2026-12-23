#!/usr/bin/env python3
"""Read-only TRON oracle feed probe for Chainlink and WINkLink. No transaction is broadcast."""
import hashlib, json, os, time, urllib.request
from datetime import datetime, timezone

FEEDS = {
    # Chainlink Data Feeds (EVM-style addresses published for TRON)
    "CHAINLINK_WIN_USD": "0x4CCC0a3a5652DE406E287d5F26D0Eaa3Bb3BD977",
    "CHAINLINK_BTT_USD": "0xBafaA605aa4614A3257A10E527528338f2C6C3Aa",
    # WINkLink Mainnet pairs, from the provider's published feed registry
    "WINKLINK_TRX_USD": "TR5HtpPK4gX4RFC4DCBUHfFgsGkGFEzSAb",
    "WINKLINK_WIN_TRX": "THrLvtop6pv3dwmcNzxh5ArVjYpe4wUBaX",
    "WINKLINK_WIN_USD": "TC3fqP3wRRorkxvcxpHNNCLD3asyDLZGHC",
    "WINKLINK_BTT_TRX": "TS26cn4GmmipyGTcgvRRwqL6AyEU6vK4rw",
    "WINKLINK_BTT_USD": "TBAAW545oJ6iTxqzezGvagrSUzCpz1S8eR",
    "WINKLINK_NFT_TRX": "TKtc1V6QAY1Gpy511QjzXkLUphG8Dre8CY",
    "WINKLINK_NFT_USD": "TEC8b2oL6sAQFMiea73tTgjtTLwyV1GuZU",
    "WINKLINK_USDD_TRX": "TWW4P2pck8rFcxx3H8NfnH4qhNPu1V35Pb",
    "WINKLINK_USDD_USD": "TJ7jEgoYVaeymVfYZ3bS57dYArwVDS1mhW",
    "WINKLINK_USDT_TRX": "TUfV7S4RYtdmBvtHzedfFPVsK9nvndtETp",
    "WINKLINK_USDT_USD": "TKePc46n5CiUCR8LL788TFeKA4kjvNnuem",
    "WINKLINK_ETH_TRX": "TXZ9AUk6nC2454NSDGUWvPB72JxSNJrezX",
    "WINKLINK_ETH_USD": "TR2yWYWovJaSM7TfZq7L7sT7ZRugdJJQmL",
    "WINKLINK_BTC_TRX": "TX4rin6u2SaF3TqANqRgzfSCGi95azQNVY",
    "WINKLINK_WBTC_USD": "TCYS6aj9shB6rZNpTCqSkN1aTwkSnz1wHq",
    "WINKLINK_JST_TRX": "TC19QPF2mjP1ZhXxD8JNKJs4ksxMZkCuNP",
    "WINKLINK_JST_USD": "TE5rKoDzKmpVAQp1sn7x6V8biivR3d5r47",
    "WINKLINK_SUN_TRX": "TLLyqXr5cbYEMjzeThe1esss1SVBbxxubu",
    "WINKLINK_SUN_USD": "TRMgzSPsuWEcVpd5hv19XtLeCk8Z799sZa",
    "WINKLINK_HTX_TRX": "TJCCcAqSc1hK5DrJF8v26QW5LQbmXayPhJ",
    "WINKLINK_STRX_TRX": "TW9bNueyJZA9iZnNXGYkJuPJJ7KFN3o5qw",
    "WINKLINK_WSTUSDT_TRX": "TKcTU5vCPqBBfuULEGXg9kkLx6Tzs2Zo3x",
    "WINKLINK_U_TRX": "TJyXgoVxr6a5uaBMaT8TazZMaK9fsSFNw3",
    "WINKLINK_U_USD": "TX6DsYNoMurRqnY9tRHuj4MnBoW76jVKa3",
    "WINKLINK_USD1_TRX": "TVRD5vMZDnmBXF3AxBiHVJYeykVFzC8eLB",
}
RPCS = [
    ("PublicNode", "https://tron-rpc.publicnode.com"),
    ("TronGrid", "https://api.trongrid.io"),
    ("DRPC", "https://tron.drpc.org"),
]
OWNER = "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb"
ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

def b58encode(raw):
    n = int.from_bytes(raw, "big"); out = ""
    while n:
        n, r = divmod(n, 58); out = ALPHABET[r] + out
    return "1" * (len(raw) - len(raw.lstrip(b"\0"))) + (out or "")

def tron_address(evm_hex):
    h = evm_hex.lower().removeprefix("0x")
    if len(h) != 40: raise ValueError("Expected 20-byte feed address")
    payload = b"\x41" + bytes.fromhex(h)
    checksum = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    return b58encode(payload + checksum)

def post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
        headers={"Content-Type":"application/json","Accept":"application/json","User-Agent":"defi-lab-readonly-feed-probe/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r: return json.loads(r.read())

def call(rpc, address, data):
    result = post(rpc + "/wallet/triggerconstantcontract", {
        "owner_address": OWNER, "contract_address": address,
        "data": data, "visible": True
    })
    if not result.get("result", {}).get("result"):
        raise RuntimeError("constant call failed: " + json.dumps(result.get("result", {})))
    values = result.get("constant_result") or []
    if not values: raise RuntimeError("empty constant_result")
    return bytes.fromhex(values[0].removeprefix("0x"))

def words(raw):
    if len(raw) < 160: raise ValueError("latestRoundData returned fewer than 5 ABI words")
    return [int.from_bytes(raw[i:i+32], "big") for i in range(0,160,32)]

def main():
    report = {"network":"TRON Mainnet","observed_at_utc":datetime.now(timezone.utc).isoformat(),
              "read_only":True,"transaction_broadcast":False,"feeds":[],"rpc_errors":[]}
    for provider, rpc in RPCS:
        try:
            block = post(rpc + "/wallet/getnowblock", {})
            report["block_number"] = block["block_header"]["raw_data"]["number"]
            report["rpc_provider"] = provider
            report["block_timestamp_ms"] = block["block_header"]["raw_data"]["timestamp"]
            break
        except Exception as e:
            report["rpc_errors"].append({"provider":provider,"error":repr(e)})
    else:
        raise SystemExit("All RPC providers failed for block height: " + json.dumps(report["rpc_errors"]))
    for symbol, evm_addr in FEEDS.items():
        row = {"feed":symbol,"published_address":evm_addr}
        try:
            row["tron_address"] = evm_addr if evm_addr.startswith("T") else tron_address(evm_addr)
            last_error = None
            for provider, rpc in RPCS:
                try:
                    raw = call(rpc, row["tron_address"], "feaf968c")
                    round_id, answer_u, started_at, updated_at, answered_in_round = words(raw)
                    answer = answer_u if answer_u < 2**255 else answer_u - 2**256
                    decimals_raw = call(rpc, row["tron_address"], "313ce567")
                    decimals = int.from_bytes(decimals_raw[-32:], "big")
                    row.update({"rpc_provider":provider,"round_id":str(round_id),"answer_raw":str(answer),
                        "decimals":decimals,"answer":answer/(10**decimals) if answer > 0 else None,
                        "started_at":started_at,"updated_at":updated_at,"answered_in_round":str(answered_in_round),
                        "age_seconds":max(0,int(time.time())-updated_at) if updated_at else None,
                        "is_positive":answer>0,"answered_round_valid":answered_in_round>=round_id,
                        "status":"ok"})
                    break
                except Exception as e:
                    last_error = repr(e)
            else:
                raise RuntimeError(last_error or "all RPC providers failed")
        except Exception as e:
            row.update({"status":"error","error":repr(e)})
        report["feeds"].append(row)
    os.makedirs("reports/justlend_v1_oracle", exist_ok=True)
    with open("reports/justlend_v1_oracle/chainlink_feed_health.json","w") as f:
        json.dump(report,f,indent=2)
    print(json.dumps(report,indent=2))
    if not any(x["status"]=="ok" for x in report["feeds"]):
        raise SystemExit("No Chainlink feed was successfully read")

if __name__ == "__main__":
    main()
