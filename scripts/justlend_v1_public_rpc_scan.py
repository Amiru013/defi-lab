#!/usr/bin/env python3
"""Read-only JustLend V1 market inventory via public TRON full-node RPCs."""
import csv, json, os, sys, time, urllib.request
from datetime import datetime, timezone
from decimal import Decimal, getcontext
getcontext().prec = 50

RPCS = [
    ("PublicNode FullNode", "https://tron-rpc.publicnode.com"),
    ("PublicNode Solidity", "https://tron-solidity-rpc.publicnode.com"),
    ("TronGrid", "https://api.trongrid.io"),
    ("Tatum FreeRPC", "https://tron-mainnet.gateway.tatum.io"),
]
OWNER = "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb"
# Official JustLend V1 active jToken registry; legacy markets are deliberately excluded.
MARKETS = [
("jTRX","TRX","TE2RzoSV3wFK99w6J9UnnZ4vLfXYoxvRwP"),
("jUSDT","USDT","TXJgMdjVX5dKiQaUi9QobwNxtSQaFqccvd"),
("jUSDD","USDD","TKFRELGGoRgiayhwJTNNLqCNjFoLBh3Mnf"),
("jUSD1","USD1","TBEKggwqFkrc4KckQVR9BLucAmQugafEZf"),
("jTUSD","TUSD","TSXv71Fy5XdL3Rh2QfBoUu3NAaM4sMif8R"),
("jwstUSDT","wstUSDT","TD5SdLw5scR6mXgyMK2xKrFJpauDjpKqrW"),
("jsTRX","sTRX","TJQ9rbVe9ei3nNtyGgBL22Fuu2xYjZaLAQ"),
("jBTC","BTC","TLeEu311Cbw63BcmMHDgDLu7fnk9fqGcqT"),
("jWBTC","WBTC","TVyvpmaVmz25z2GaXBDDjzLZi5iR5dBzGd"),
("jETH","ETH","TR7BUFRQeq1w5jAZf1FKx85SHuX6PfMqsV"),
("jETHB","ETHB","TWBxQMb6RD3qmkXUXpNwVCYbL8SHNreru6"),
("jJST","JST","TWQhCXaWz4eHK4Kd1ErSDHjMFPoPc9czts"),
("jWIN","WIN","TRg6MnpsFXc82ymUPgf5qbj59ibxiEDWvv"),
("jNFT","NFT","TFpPyDCKvNFgos3g3WVsAqMrdqhB81JXHE"),
("jBTT","BTT","TUaUHU9Dy8x5yNi1pKnFYqHWojot61Jfto"),
("jSUN","SUN","TPXDpkg9e3eZzxqxAUyke9S4z4pGJBJw9e"),
("jHTX","HTX","TDA1mWPyAjTRATMGA55UTswGAHhV2itEXR"),
("jU","U","TMz7vmyqoq4WKDiztrZpjAZPnzE9XgXaK4"),
]
ALPHABET="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

def b58encode(raw):
    n=int.from_bytes(raw,"big"); out=""
    while n:
        n,rem=divmod(n,58); out=ALPHABET[rem]+out
    pad=len(raw)-len(raw.lstrip(b"\0"))
    return "1"*pad+(out or "")

def b58decode(text):
    n=0
    for ch in text: n=n*58+ALPHABET.index(ch)
    raw=n.to_bytes((n.bit_length()+7)//8,"big") if n else b""
    return b"\0"*(len(text)-len(text.lstrip("1")))+raw

def address_parameter(base58):
    raw=b58decode(base58)
    if len(raw)!=25: raise ValueError(f"bad Base58 address length: {base58}")
    return raw[1:21].hex().rjust(64,"0")

def tron_from_abi(hexword):
    raw=bytes.fromhex(hexword[-40:])
    payload=b"\x41"+raw
    import hashlib
    checksum=hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    return b58encode(payload+checksum)

def http_json(url,payload,timeout=25):
    req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly/1.0"})
    with urllib.request.urlopen(req,timeout=timeout) as r: return json.loads(r.read().decode())

def rpc_call(endpoint,contract,selector,parameter=""):
    body=http_json(endpoint.rstrip("/")+"/wallet/triggerconstantcontract",{
        "contract_address":contract,"function_selector":selector,"parameter":parameter,
        "owner_address":OWNER,"visible":True
    },30)
    if body.get("result",{}).get("result") is False: raise RuntimeError(str(body.get("result")))
    values=body.get("constant_result") or []
    if not values: raise RuntimeError("empty constant_result: "+str(body)[:300])
    value=values[0].removeprefix("0x")
    if len(value) != 64:
        raise RuntimeError(f"non-uint256 return ({len(value)} hex chars): {value[:180]}")
    return value

def read_uint(endpoint,contract,signature,parameter=""):
    value=rpc_call(endpoint,contract,signature,parameter)
    if len(value)!=64: raise RuntimeError(f"{signature} returned {len(value)} hex chars: {value[:120]}")
    return int(value,16)

def read_market(addr,is_native=False):
    errors=[]
    for provider,endpoint in RPCS:
        try:
            if is_native:
                underlying=None; decimals=6
                cash=read_uint(endpoint,addr,"getCash()")
            else:
                underlying=tron_from_abi(rpc_call(endpoint,addr,"underlying()"))
                decimals=read_uint(endpoint,underlying,"decimals()")
                cash=read_uint(endpoint,underlying,"balanceOf(address)",address_parameter(addr))
            borrows=read_uint(endpoint,addr,"totalBorrows()")
            supply=read_uint(endpoint,addr,"totalSupply()")
            reserves=read_uint(endpoint,addr,"totalReserves()")
            return {"cash":cash,"borrows":borrows,"supply":supply,"reserves":reserves},underlying,decimals,provider,errors
        except Exception as e:
            errors.append(f"{provider}: {type(e).__name__}: {e}")
    return None,None,None,None,errors

def main():
    stamp=datetime.now(timezone.utc).isoformat()
    rows=[]
    for symbol,underlying_symbol,addr in MARKETS:
        raw,underlying,decimals,provider,errors=read_market(addr,is_native=(symbol=="jTRX"))
        row={"market":symbol,"underlying":underlying_symbol,"status":"active","jtoken_address":addr,
             "underlying_address":underlying,"underlying_decimals":decimals,"rpc_provider":provider or "",
             "rpc_verified":raw is not None,"rpc_errors":" | ".join(errors),"snapshot_utc":stamp}
        if raw:
            scale=Decimal(10)**decimals
            cash=Decimal(raw["cash"])/scale; borrows=Decimal(raw["borrows"])/scale; reserves=Decimal(raw["reserves"])/scale
            row.update({"cash":str(cash),"total_borrows":str(borrows),
                        "total_supply_jtoken":str(Decimal(raw["supply"])/(Decimal(10)**8)),
                        "total_reserves":str(Decimal(raw["reserves"])/(Decimal(10)**decimals)),
                        "exchange_rate":str((cash+borrows-Decimal(raw["reserves"])/(Decimal(10)**decimals))/(Decimal(raw["supply"])/(Decimal(10)**8))) if raw["supply"] else "0",
                        "utilization_pct":str((borrows/(cash+borrows-reserves)*100) if cash+borrows-reserves else Decimal(0))})
        else:
            row.update({"cash":"","total_borrows":"","total_supply_jtoken":"","exchange_rate":"","utilization_pct":""})
        rows.append(row)
        print(f'{symbol:12} {provider or "ALL RPCs FAILED":22} cash={row["cash"] or "-"} borrows={row["total_borrows"] or "-"}',flush=True)
        time.sleep(0.1)
    os.makedirs("reports/justlend_v1",exist_ok=True)
    with open("reports/justlend_v1/markets.json","w") as f:
        json.dump({"network":"TRON mainnet","snapshot_utc":stamp,"source":"public TRON FullNode/Solidity RPC","markets":rows},f,indent=2)
    with open("reports/justlend_v1/markets.csv","w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    ok=sum(r["rpc_verified"] for r in rows)
    summary={"snapshot_utc":stamp,"active_markets":len(rows),"rpc_verified":ok,"rpc_failed":len(rows)-ok,
             "rpc_fallback_order":[x[1] for x in RPCS],
             "note":"Cash and borrows are in each underlying token's units; do not sum across different assets. USD values and oracle configuration require a separate validated price pass."}
    with open("reports/justlend_v1/summary.json","w") as f: json.dump(summary,f,indent=2)
    print("SUMMARY "+json.dumps(summary),flush=True)
    if ok==0: sys.exit("No markets verified through public TRON RPC endpoints.")
if __name__=="__main__": main()
