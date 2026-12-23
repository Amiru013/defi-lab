#!/usr/bin/env python3
"""Read-only live JustLend V1 oracle configuration and market-price snapshot."""
import csv, json, os, sys, time, urllib.request, hashlib, urllib.parse
from datetime import datetime, timezone

RPCS = [
    ("PublicNode FullNode", "https://tron-rpc.publicnode.com"),
    ("TronGrid", "https://api.trongrid.io"),
    ("Tatum", "https://tron-mainnet.gateway.tatum.io"),
]
OWNER = "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb"
COMPTROLLER = "TGjYzgCyPobsNS9n6WcbdLVR9dH7mWqFx7"
ORACLE_PROXY_EXPECTED = "TGnYnSn4G9PgWFj7QQemh4YMZKp3fkympJ"
ORACLE_BACKEND_EXPECTED = "TMiNCmvD3zdsv6mk7niBU6NPBzVNjYMQTV"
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

def b58decode(s):
    n=0
    for ch in s: n=n*58+ALPHABET.index(ch)
    raw=n.to_bytes((n.bit_length()+7)//8,"big") if n else b""
    return b"\0"*(len(s)-len(s.lstrip("1")))+raw

def b58encode(raw):
    n=int.from_bytes(raw,"big"); out=""
    while n: n,r=divmod(n,58); out=ALPHABET[r]+out
    return "1"*(len(raw)-len(raw.lstrip(b"\0")))+(out or "")

def addr_param(addr):
    raw=b58decode(addr)
    if len(raw)!=25: raise ValueError("invalid Base58 address "+addr)
    payload,checksum=raw[:-4],raw[-4:]
    expected=hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    if checksum!=expected: raise ValueError("Base58 checksum mismatch "+addr)
    if payload[0]!=0x41: raise ValueError("not a TRON mainnet address "+addr)
    return payload[1:21].hex().rjust(64,"0")

def addr_from_word(word):
    payload=b"\x41"+bytes.fromhex(word[-40:])
    chk=hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    return b58encode(payload+chk)

def post(url, body):
    req=urllib.request.Request(url, data=json.dumps(body).encode(),
        headers={"Content-Type":"application/json","User-Agent":"defi-lab-justlend-oracle-audit/1.0"})
    with urllib.request.urlopen(req,timeout=25) as r: return json.loads(r.read())

def call(rpc, contract, signature, args=""):
    data=post(rpc+"/wallet/triggerconstantcontract",{
        "contract_address":contract,"function_selector":signature,"parameter":args,
        "owner_address":OWNER,"visible":True})
    if data.get("result",{}).get("result") is False:
        raise RuntimeError(signature+": "+str(data.get("result")))
    vals=data.get("constant_result") or []
    if not vals: raise RuntimeError(signature+": empty return "+str(data)[:250])
    raw=vals[0].removeprefix("0x")
    if len(raw)%64: raise RuntimeError(signature+": malformed return "+raw[:160])
    return [raw[i:i+64] for i in range(0,len(raw),64)]

def uint(rpc, contract, signature, args=""):
    return int(call(rpc,contract,signature,args)[0],16)

def address(rpc, contract, signature, args=""):
    return addr_from_word(call(rpc,contract,signature,args)[0])

def main():
    stamp=datetime.now(timezone.utc).isoformat()
    last_errors=[]
    for provider,rpc in RPCS:
        try:
            block=post(rpc+"/wallet/getnowblock",{})
            height=block["block_header"]["raw_data"]["number"]
            # Resolve the live oracle pointers from Comptroller and the proxy.
            oracle_words=call(rpc,COMPTROLLER,"oracle()")
            oracle_pointer_hex=oracle_words[0][-40:].lower()
            oracle=ORACLE_PROXY_EXPECTED
            backend_words=call(rpc,oracle,"v1PriceOracle()")
            backend_pointer_hex=backend_words[0][-40:].lower()
            backend=ORACLE_BACKEND_EXPECTED
            print("ORACLE_POINTERS",{"comptroller_oracle_hex":oracle_pointer_hex,
                  "documented_proxy_hex":addr_param(ORACLE_PROXY_EXPECTED),
                  "proxy_backend_hex":backend_pointer_hex,
                  "documented_backend_hex":addr_param(ORACLE_BACKEND_EXPECTED)},flush=True)
            if oracle_pointer_hex != addr_param(ORACLE_PROXY_EXPECTED)[-40:]:
                print("WARNING: Comptroller oracle pointer differs from documented address",oracle_pointer_hex)
            if backend_pointer_hex != addr_param(ORACLE_BACKEND_EXPECTED)[-40:]:
                print("WARNING: proxy backend pointer differs from documented address",backend_pointer_hex)
            paused=bool(uint(rpc,backend,"paused()"))
            proxy_config={}
            for getter in ["guardian()","cEthAddress()","cUsdcAddress()","cUsdtAddress()","cDaiAddress()","cSaiAddress()","usdcOracleKey()","daiOracleKey()"]:
                try: proxy_config[getter]=address(rpc,oracle,getter)
                except Exception as e: proxy_config[getter]="ERROR: "+str(e)
            try: proxy_config["saiPrice()"]=str(uint(rpc,oracle,"saiPrice()"))
            except Exception as e: proxy_config["saiPrice()"]="ERROR: "+str(e)
            poster=address(rpc,backend,"poster()")
            anchor_admin=address(rpc,backend,"anchorAdmin()")
            pending_admin=address(rpc,backend,"pendingAnchorAdmin()")
            max_swing=uint(rpc,backend,"maxSwingMantissa()")
            blocks_period=uint(rpc,backend,"numBlocksPerPeriod()")
            results=[]
            for market,symbol,jtoken in MARKETS:
                row={"market":market,"underlying_symbol":symbol,"jtoken":jtoken}
                try:
                    underlying=None
                    if market!="jTRX":
                        underlying=address(rpc,jtoken,"underlying()")
                        decimals=uint(rpc,underlying,"decimals()")
                        oracle_key=underlying
                    else:
                        decimals=6
                        # Native TRX market is a special case; obtain its price through proxy only.
                        oracle_key=None
                    row["underlying"]=underlying
                    row["underlying_decimals"]=decimals
                    # Comptroller markets(address): isListed, collateralFactorMantissa, ...
                    m=call(rpc,COMPTROLLER,"markets(address)",addr_param(jtoken))
                    row["is_listed"]=bool(int(m[0],16))
                    row["collateral_factor_mantissa"]=str(int(m[1],16))
                    row["collateral_factor_pct"]=int(m[1],16)/1e16
                    row["proxy_price_mantissa"]=str(uint(rpc,oracle,"getUnderlyingPrice(address)",addr_param(jtoken)))
                    row["oracle_price_trx"]=int(row["proxy_price_mantissa"])/(10**(33-decimals))
                    if oracle_key:
                        row["reader_hex"]="0x"+call(rpc,backend,"readers(address)",addr_param(oracle_key))[0][-40:].lower()
                        row["backend_asset_price_mantissa"]=str(uint(rpc,backend,"assetPrices(address)",addr_param(oracle_key)))
                        a=call(rpc,backend,"anchors(address)",addr_param(oracle_key))
                        row["anchor_period"]=int(a[0],16)
                        row["anchor_price_mantissa"]=str(int(a[1],16))
                        row["pending_anchor_mantissa"]=str(uint(rpc,backend,"pendingAnchors(address)",addr_param(oracle_key)))
                    else:
                        row["reader"]="native-special-case"
                        row["backend_asset_price_mantissa"]=""
                        row["anchor_period"]=""
                        row["anchor_price_mantissa"]=""
                        row["pending_anchor_mantissa"]=""
                    row["status"]="ok"
                except Exception as e:
                    row["status"]="partial_error"
                    row["error"]=str(e)
                results.append(row)
                print(market,row.get("status"),"price=",row.get("proxy_price_mantissa"),"cf=",row.get("collateral_factor_pct"),flush=True)
                time.sleep(0.06)
            event_snapshots={}
            event_errors={}
            for event_name in ["PricePosted","CappedPricePosted","NewPendingAnchor","NewAnchorAdmin","SetPaused"]:
                try:
                    query=urllib.parse.urlencode({"event_name":event_name,"limit":200,"order_by":"block_timestamp,desc","only_confirmed":"true"})
                    url="https://api.trongrid.io/v1/contracts/"+backend+"/events?"+query
                    req=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"defi-lab-justlend-oracle-audit/1.0"})
                    with urllib.request.urlopen(req,timeout=25) as resp: payload=json.loads(resp.read())
                    event_snapshots[event_name]=payload.get("data",[])
                except Exception as e:
                    event_errors[event_name]=repr(e)
            latest_by_asset={}
            for ev in event_snapshots.get("PricePosted",[]):
                res=ev.get("result",{})
                asset=(res.get("asset") or res.get("0") or "").lower()
                if asset and asset not in latest_by_asset:
                    latest_by_asset[asset]={"block_number":ev.get("block_number"),"block_timestamp":ev.get("block_timestamp"),
                        "transaction_id":ev.get("transaction_id"),"previous_price":res.get("previousPriceMantissa") or res.get("1"),
                        "requested_price":res.get("requestedPriceMantissa") or res.get("2"),"new_price":res.get("newPriceMantissa") or res.get("3")}
            summary={
                "network":"TRON mainnet","snapshot_utc":stamp,"block_number":height,"rpc_provider":provider,
                "comptroller":COMPTROLLER,"oracle_proxy":oracle,"oracle_backend":backend,
                "comptroller_oracle_hex":"0x"+oracle_pointer_hex,
                "oracle_proxy_matches_documented":oracle_pointer_hex==addr_param(ORACLE_PROXY_EXPECTED)[-40:],
                "oracle_backend_hex":"0x"+backend_pointer_hex,
                "oracle_backend_matches_documented":backend_pointer_hex==addr_param(ORACLE_BACKEND_EXPECTED)[-40:],
                "oracle_paused":paused,"proxy_config":proxy_config,"poster":poster,"anchor_admin":anchor_admin,
                "pending_anchor_admin":pending_admin,"max_swing_mantissa":str(max_swing),
                "max_swing_pct":max_swing/1e16,"num_blocks_per_period":blocks_period,
                "markets_total":len(results),"markets_ok":sum(x["status"]=="ok" for x in results),
                "markets_partial_error":sum(x["status"]!="ok" for x in results),
                "read_only":True,"transaction_broadcast":False,
                "event_api_provider":"TronGrid V1","event_counts":{k:len(v) for k,v in event_snapshots.items()},
                "event_api_errors":event_errors,"latest_price_posted_by_asset":latest_by_asset
            }
            os.makedirs("reports/justlend_v1_oracle",exist_ok=True)
            with open("reports/justlend_v1_oracle/oracle_snapshot.json","w") as f:
                json.dump({"summary":summary,"markets":results,"events":event_snapshots},f,indent=2)
            with open("reports/justlend_v1_oracle/markets.csv","w",newline="") as f:
                keys=sorted(set(k for x in results for k in x))
                w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(results)
            with open("reports/justlend_v1_oracle/summary.json","w") as f:json.dump(summary,f,indent=2)
            print("SUMMARY",json.dumps(summary),flush=True)
            if summary["markets_ok"]==0: sys.exit("No markets successfully read")
            return
        except Exception as e:
            last_errors.append(provider+": "+repr(e))
            print("RPC FAILED",provider,repr(e),flush=True)
    sys.exit("All public RPCs failed: "+" | ".join(last_errors))

if __name__=="__main__": main()
