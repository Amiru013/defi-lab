#!/usr/bin/env python3
import csv, json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone
from decimal import Decimal, getcontext
getcontext().prec = 50

API = "https://openapi.just.network/lend/jtoken"
RPCS = [
    ("PublicNode FullNode", "https://tron-rpc.publicnode.com"),
    ("PublicNode Solidity", "https://tron-solidity-rpc.publicnode.com"),
    ("TronGrid", "https://api.trongrid.io"),
    ("Tatum FreeRPC", "https://tron-mainnet.gateway.tatum.io"),
]
OWNER = "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb"
ACTIVE = {
"TE2RzoSV3wFK99w6J9UnnZ4vLfXYoxvRwP":"jTRX",
"TXJgMdjVX5dKiQaUi9QobwNxtSQaFqccvd":"jUSDT",
"TKFRELGGoRgiayhwJTNNLqCNjFoLBh3Mnf":"jUSDD",
"TBEKggwqFkrc4KckQVR9BLucAmQugafEZf":"jUSD1",
"TSXv71Fy5XdL3Rh2QfBoUu3NAaM4sMif8R":"jTUSD",
"TD5SdLw5scR6mXgyMK2xKrFJpauDjpKqrW":"jwstUSDT",
"TJQ9rbVe9ei3nNtyGgBL22Fuu2xYjZaLAQ":"jsTRX",
"TLeEu311Cbw63BcmMHDgDLu7fnk9fqGcqT":"jBTC",
"TVyvpmaVmz25z2GaXBDDjzLZi5iR5dBzGd":"jWBTC",
"TR7BUFRQeq1w5jAZf1FKx85SHuX6PfMqsV":"jETH",
"TWBxQMb6RD3qmkXUXpNwVCYbL8SHNreru6":"jETHB",
"TWQhCXaWz4eHK4Kd1ErSDHjMFPoPc9czts":"jJST",
"TRg6MnpsFXc82ymUPgf5qbj59ibxiEDWvv":"jWIN",
"TFpPyDCKvNFgos3g3WVsAqMrdqhB81JXHE":"jNFT",
"TUaUHU9Dy8x5yNi1pKnFYqHWojot61Jfto":"jBTT",
"TPXDpkg9e3eZzxqxAUyke9S4z4pGJBJw9e":"jSUN",
"TDA1mWPyAjTRATMGA55UTswGAHhV2itEXR":"jHTX",
"TMz7vmyqoq4WKDiztrZpjAZPnzE9XgXaK4":"jU",
}

def request_json(url, payload=None, headers=None, timeout=25):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())

def api_markets():
    last = None
    for attempt in range(4):
        try:
            body = request_json(API)
            if body.get("code") != 0 or not isinstance(body.get("data",{}).get("tokenList"), list):
                raise RuntimeError(f"Unexpected API envelope: {body}")
            return body["data"]["tokenList"]
        except Exception as e:
            last = e
            time.sleep(2 ** attempt)
    raise RuntimeError(f"JustLend API failed after retries: {last}")

def rpc_call(endpoint, contract, selector):
    payload = {
        "contract_address": contract,
        "function_selector": selector,
        "parameter": "",
        "owner_address": OWNER,
        "visible": True
    }
    body = request_json(endpoint.rstrip("/") + "/wallet/triggerconstantcontract", payload, timeout=30)
    if body.get("result",{}).get("result") is False:
        raise RuntimeError(str(body.get("result")))
    vals = body.get("constant_result") or []
    if not vals:
        raise RuntimeError(f"No constant_result: {body}")
    return int(vals[0],16)

def read_onchain(contract):
    errors=[]
    for label, endpoint in RPCS:
        values={}
        try:
            for field, sig in [("cash_raw","getCash()"),("borrows_raw","totalBorrows()"),("supply_raw","totalSupply()"),("exchange_rate_raw","exchangeRateStored()")]:
                values[field]=rpc_call(endpoint,contract,sig)
            return values, label, errors
        except Exception as e:
            errors.append(f"{label}: {type(e).__name__}: {e}")
    return None, None, errors

def dec(v):
    try: return Decimal(str(v))
    except: return Decimal(0)

def main():
    markets=api_markets()
    stamp=datetime.now(timezone.utc).isoformat()
    rows=[]
    for m in markets:
        addr=m.get("address","")
        active=addr in ACTIVE
        row={
            "symbol":m.get("symbol"), "underlying":m.get("underlyingSymbol"),
            "status":"active" if active else "legacy_or_unclassified",
            "jtoken_address":addr, "underlying_address":m.get("underlyingAddress"),
            "underlying_decimals":m.get("underlyingDecimal"),
            "price_in_trx":m.get("underlyingPriceInTrx"),
            "collateral_factor":m.get("collateralFactor"),
            "reserve_factor":m.get("reserveFactor"),
            "api_cash":m.get("cash"), "api_total_borrows":m.get("totalBorrows"),
            "api_reserves":m.get("reserves"), "api_total_supply_jtoken":m.get("totalSupply"),
            "supply_rate":m.get("supplyRate"), "borrow_rate":m.get("borrowRate"),
            "exchange_rate":m.get("exchangeRate"),
            "snapshot_utc":stamp
        }
        onchain, provider, errors=read_onchain(addr)
        row["rpc_provider"]=provider or ""
        row["rpc_errors"]=" | ".join(errors)
        if onchain:
            d=int(m.get("underlyingDecimal",6))
            row["rpc_cash"]=str(Decimal(onchain["cash_raw"])/(Decimal(10)**d))
            row["rpc_total_borrows"]=str(Decimal(onchain["borrows_raw"])/(Decimal(10)**d))
            row["rpc_total_supply_jtoken"]=str(Decimal(onchain["supply_raw"])/(Decimal(10)**8))
            row["rpc_exchange_rate"]=str(Decimal(onchain["exchange_rate_raw"])/(Decimal(10)**18))
            cash=Decimal(row["rpc_cash"]); borrows=Decimal(row["rpc_total_borrows"])
            row["utilization_pct"]=str((borrows/(cash+borrows)*100) if cash+borrows else Decimal(0))
            row["rpc_verified"]=True
        else:
            row["rpc_cash"]=row["rpc_total_borrows"]=row["rpc_total_supply_jtoken"]=row["rpc_exchange_rate"]=""
            row["utilization_pct"]=""
            row["rpc_verified"]=False
        rows.append(row)
        print(f'{row["symbol"]:12} {row["status"]:22} RPC={row["rpc_provider"] or "FAILED"} cash={row["rpc_cash"] or row["api_cash"]} borrows={row["rpc_total_borrows"] or row["api_total_borrows"]}',flush=True)
        time.sleep(0.15)

    os.makedirs("reports/justlend_v1",exist_ok=True)
    with open("reports/justlend_v1/markets.json","w") as f: json.dump({"network":"TRON mainnet","snapshot_utc":stamp,"api":"JustLend OpenAPI","rpc_fallbacks":[x[1] for x in RPCS],"markets":rows},f,indent=2)
    if rows:
        with open("reports/justlend_v1/markets.csv","w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    active=[r for r in rows if r["status"]=="active"]
    verified=sum(1 for r in rows if r["rpc_verified"])
    summary={
        "snapshot_utc":stamp,"api_markets":len(rows),"active_markets_by_official_registry":len(active),
        "legacy_or_unclassified":len(rows)-len(active),"rpc_verified":verified,
        "rpc_failed":len(rows)-verified,
        "active_cash_total_underlying_units_not_aggregated_across_assets":None,
        "note":"Do not sum raw cash across different assets. USD valuation requires independently validated prices."
    }
    with open("reports/justlend_v1/summary.json","w") as f: json.dump(summary,f,indent=2)
    print("\nSUMMARY",json.dumps(summary),flush=True)
    if verified == 0: sys.exit("No markets were verified against public TRON RPC endpoints.")
if __name__=="__main__": main()
