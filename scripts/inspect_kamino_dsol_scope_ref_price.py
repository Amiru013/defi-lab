#!/usr/bin/env python3
"""Read-only decoder for dSOL Scope SplStake reference-price validation."""
from __future__ import annotations
import base64, json, struct, time, urllib.request, urllib.error

RPCS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com","https://solana.drpc.org"]
SCOPE_PRICES="3t4JZcueEzTbVP6kLxXrL3VpWx45jDer4eqysweBchNH"
SCOPE_MAPPINGS="4zh6bmb77qX2CL7t5AJYCqa6YqFafbz3QJNeFvZjLowg"
CLOCK="SysvarC1ock11111111111111111111111111111111"
SCOPE="HFn8GnPADiny6XqUoWE8uRPPxb29ikn4yTuPa9MF2fWJ"
PRICE_OFFSET=40
PRICE_SIZE=56
MAPPING_PRICE_INFO=8
MAPPING_PRICE_TYPES=16392
MAPPING_REF_TOLERANCE=16904
MAPPING_TWAP_ENABLED=17928
MAPPING_REF_PRICE=18440
MAPPING_GENERIC=19464
TYPES={5:"SplStake",23:"FixedPrice",26:"Chainlink",28:"MostRecentOf",29:"PythLazer",48:"PythLazerEMA"}

def rpc(method,params):
    errors=[]
    for endpoint in RPCS:
        try:
            body=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
            req=urllib.request.Request(endpoint,data=body,headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly"})
            with urllib.request.urlopen(req,timeout=25) as resp: data=json.loads(resp.read())
            if data.get("error"): raise RuntimeError(data["error"])
            return endpoint,data["result"]
        except Exception as e: errors.append({"rpc":endpoint,"error":str(e)})
    raise RuntimeError(json.dumps(errors))

def u16(b,o): return struct.unpack_from("<H",b,o)[0]
def u64(b,o): return struct.unpack_from("<Q",b,o)[0]
def entry(mapping,prices,idx,now):
    typ=mapping[MAPPING_PRICE_TYPES+idx]&0x7f
    mapping_pk=mapping[MAPPING_PRICE_INFO+32*idx:MAPPING_PRICE_INFO+32*(idx+1)].hex()
    tol_or_twap=u16(mapping,MAPPING_REF_TOLERANCE+2*idx)
    ref=u16(mapping,MAPPING_REF_PRICE+2*idx)
    twap_enabled=mapping[MAPPING_TWAP_ENABLED+idx]
    g=mapping[MAPPING_GENERIC+20*idx:MAPPING_GENERIC+20*(idx+1)]
    p=PRICE_OFFSET+PRICE_SIZE*idx
    value,exp=u64(prices,p),u64(prices,p+8)
    ts=u64(prices,p+24)
    return {"entry_id":idx,"oracle_type":TYPES.get(typ,str(typ)),"mapping_pubkey_hex":mapping_pk,
      "price_value":value,"price_exponent":exp,"price_decimal":value/(10**exp) if exp<80 else None,
      "last_updated_slot":u64(prices,p+16),"unix_timestamp":ts,"age_seconds":max(0,now-ts),
      "twap_source_or_ref_price_tolerance_bps":tol_or_twap,
      "ref_price_index":None if ref==65535 else ref,"twap_enabled_bitmask":twap_enabled,
      "generic_hex":g.hex()}

def main():
    endpoint,res=rpc("getMultipleAccounts",[[SCOPE_PRICES,SCOPE_MAPPINGS,CLOCK],{"encoding":"base64","commitment":"finalized"}])
    vals=res["value"]
    prices=base64.b64decode(vals[0]["data"][0]); mapping=base64.b64decode(vals[1]["data"][0]); clock=base64.b64decode(vals[2]["data"][0])
    now=u64(clock,32)
    result={"rpc":endpoint,"context_slot":res["context"]["slot"],"clock_unix_timestamp":now,
      "scope_prices_owner":vals[0]["owner"],"scope_mappings_owner":vals[1]["owner"],
      "scope_program":SCOPE,"entries":[entry(mapping,prices,i,now) for i in [213,253,1,2,3,455]]}
    by={x["entry_id"]:x for x in result["entries"]}
    result["splstake_213_ref_price"]=by[213]["ref_price_index"]
    result["splstake_213_ref_tolerance_bps"]=by[213]["twap_source_or_ref_price_tolerance_bps"]
    result["splstake_ref_comparison"]={"splstake_price":by[213]["price_decimal"],
      "reference_price":by[253]["price_decimal"],"relative_difference_bps":
        (by[213]["price_decimal"]/by[253]["price_decimal"]-1)*10000 if by[253]["price_decimal"] else None}
    print(json.dumps(result,indent=2))
if __name__=="__main__": main()
