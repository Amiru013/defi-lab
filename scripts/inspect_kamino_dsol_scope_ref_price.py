#!/usr/bin/env python3
"""Read-only dSOL Scope reference-price and stake-pool donation economics."""
from __future__ import annotations
import base64, json, struct, urllib.request

RPCS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com","https://solana.drpc.org"]
SCOPE_PRICES="3t4JZcueEzTbVP6kLxXrL3VpWx45jDer4eqysweBchNH"
SCOPE_MAPPINGS="4zh6bmb77qX2CL7t5AJYCqa6YqFafbz3QJNeFvZjLowg"
CLOCK="SysvarC1ock11111111111111111111111111111111"
SCOPE="HFn8GnPADiny6XqUoWE8uRPPxb29ikn4yTuPa9MF2fWJ"
STAKE_POOL="9mhGNSPArRMHpLDMSmxAvuoizBqtBGqYdT8WGuqgxNdn"
DSOL_RESERVE="StGKGcLQoTsWzQ1tFY2bWqrdiuBhqdFE4niiAutQxQB"
TARGET_OBLIGATION="HKnvCBatfDhLmaLxNKfF4mDWGntLmTkgjuEjvqFAm1RN"
PRICE_OFFSET=40
PRICE_SIZE=56
MAPPING_PRICE_INFO=8
MAPPING_PRICE_TYPES=16392
MAPPING_REF_TOLERANCE=16904
MAPPING_TWAP_ENABLED=17928
MAPPING_REF_PRICE=18440
MAPPING_GENERIC=19464
TYPES={5:"SplStake",23:"FixedPrice",26:"Chainlink",28:"MostRecentOf",29:"PythLazer",48:"PythLazerEMA"}
CURRENT_DEBT_USD=32244018.851643264
CURRENT_UNHEALTHY_USD=33814012.68764324
GROUP2_MAX_LTV=0.87
GROUP2_LIQ_LTV=0.92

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
def b58_decode(s):
    alphabet="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n=0
    for ch in s: n=n*58+alphabet.index(ch)
    raw=n.to_bytes((n.bit_length()+7)//8,"big") if n else b""
    return b"\0"*(len(s)-len(s.lstrip("1")))+raw

def b58_encode(raw):
    alphabet="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n=int.from_bytes(raw,"big"); out=""
    while n: n,r=divmod(n,58); out=alphabet[r]+out
    return "1"*(len(raw)-len(raw.lstrip(b"\\0")))+(out or ("1" if not raw else ""))

def entry(mapping,prices,idx,now):
    typ=mapping[MAPPING_PRICE_TYPES+idx]&0x7f
    ref=u16(mapping,MAPPING_REF_PRICE+2*idx)
    p=PRICE_OFFSET+PRICE_SIZE*idx
    value,exp=u64(prices,p),u64(prices,p+8)
    ts=u64(prices,p+24)
    return {"entry_id":idx,"oracle_type":TYPES.get(typ,str(typ)),
      "price_value":value,"price_exponent":exp,
      "price_decimal":value/(10**exp) if exp<80 else None,
      "last_updated_slot":u64(prices,p+16),"unix_timestamp":ts,"age_seconds":max(0,now-ts),
      "twap_source_or_ref_price_tolerance_bps":u16(mapping,MAPPING_REF_TOLERANCE+2*idx),
      "ref_price_index":None if ref==65535 else ref,
      "twap_enabled_bitmask":mapping[MAPPING_TWAP_ENABLED+idx],
      "generic_hex":mapping[MAPPING_GENERIC+20*idx:MAPPING_GENERIC+20*(idx+1)].hex()}

def main():
    addresses=[SCOPE_PRICES,SCOPE_MAPPINGS,CLOCK,STAKE_POOL,TARGET_OBLIGATION]
    endpoint,res=rpc("getMultipleAccounts",[addresses,{"encoding":"base64","commitment":"finalized"}])
    vals=res["value"]
    prices=base64.b64decode(vals[0]["data"][0])
    mapping=base64.b64decode(vals[1]["data"][0])
    clock=base64.b64decode(vals[2]["data"][0])
    stake=base64.b64decode(vals[3]["data"][0])
    obligation=base64.b64decode(vals[4]["data"][0])
    now=u64(clock,32)
    entries=[entry(mapping,prices,i,now) for i in [213,253,1,2,3,455]]
    by={x["entry_id"]:x for x in entries}
    current_rate=by[213]["price_decimal"]
    ref_price=by[253]["price_decimal"]
    sol_usd=by[3]["price_decimal"]
    tolerance_bps=by[213]["twap_source_or_ref_price_tolerance_bps"]
    max_rate=ref_price*(1+tolerance_bps/10000)
    total_lamports=u64(stake,258)
    pool_token_supply=u64(stake,266)
    reserve_stake=stake[130:162]
    dsol_raw=b58_decode(DSOL_RESERVE)
    dsol_amount=0
    for i in range(8):
        off=96+i*136
        if obligation[off:off+32]==dsol_raw:
            dsol_amount=u64(obligation,off+32)
            break
    pool_supply_tokens=pool_token_supply/1e9
    dsol_tokens=dsol_amount/1e9
    target_share=dsol_amount/pool_token_supply if pool_token_supply else 0
    donation_lamports=max(0,int(max_rate*pool_token_supply-total_lamports))
    donation_sol=donation_lamports/1e9
    donation_usd=donation_sol*sol_usd
    collateral_delta=dsol_tokens*(max_rate-current_rate)*sol_usd
    rate_ratio=max_rate/current_rate if current_rate else 1
    unhealthy_at_ceiling=CURRENT_UNHEALTHY_USD*rate_ratio
    extra_health_margin=max(0,unhealthy_at_ceiling-CURRENT_DEBT_USD)
    max_withdraw_value_at_ceiling=extra_health_margin/GROUP2_LIQ_LTV
    max_withdraw_true_value=max_withdraw_value_at_ceiling/rate_ratio
    twap_endpoint,twap_accounts=rpc("getProgramAccounts",[SCOPE,{"encoding":"base64","commitment":"finalized",
      "filters":[{"memcmp":{"offset":8,"bytes":SCOPE_PRICES}},{"memcmp":{"offset":40,"bytes":SCOPE_MAPPINGS}}],
      "dataSlice":{"offset":0,"length":8}}])
    oracle_twaps=[{"pubkey":x["pubkey"],"data_length":x["account"].get("space")} for x in twap_accounts]
    config_endpoint,config_accounts=rpc("getProgramAccounts",[SCOPE,{"encoding":"base64","commitment":"finalized",
      "filters":[{"memcmp":{"offset":40,"bytes":SCOPE_MAPPINGS}},{"memcmp":{"offset":72,"bytes":SCOPE_PRICES}}],
      "dataSlice":{"offset":104,"length":32}}])
    config_twaps=[]
    for x in config_accounts:
        config_twaps.append({"configuration_pubkey":x["pubkey"],
          "oracle_twaps_pubkey":b58_encode(base64.b64decode(x["account"]["data"][0]))})
    twap_pubkeys=[x["pubkey"] for x in oracle_twaps]+[x["oracle_twaps_pubkey"] for x in config_twaps]
    twap_details=[]
    if twap_pubkeys:
        detail_endpoint,detail_res=rpc("getMultipleAccounts",[twap_pubkeys,{"encoding":"base64","commitment":"finalized"}])
        for pubkey,acct in zip(twap_pubkeys,detail_res["value"]):
            raw=base64.b64decode(acct["data"][0]) if acct else b""
            twap_details.append({"pubkey":pubkey,"owner":acct.get("owner") if acct else None,
              "space":len(raw),"first_72_bytes_hex":raw[:72].hex()})
    result={"rpc":endpoint,"context_slot":res["context"]["slot"],"clock_unix_timestamp":now,
      "oracle_twaps_lookup_rpc":twap_endpoint,"oracle_twaps_candidates":oracle_twaps,
      "configuration_lookup_rpc":config_endpoint,"configuration_oracle_twaps":config_twaps,
      "oracle_twaps_account_details":twap_details,
      "scope_prices_owner":vals[0]["owner"],"scope_mappings_owner":vals[1]["owner"],
      "stake_pool_owner":vals[3]["owner"],"target_obligation_owner":vals[4]["owner"],
      "scope_program":"HFn8GnPADiny6XqUoWE8uRPPxb29ikn4yTuPa9MF2fWJ",
      "entries":entries,
      "splstake_213_ref_comparison":{"splstake_price":current_rate,"reference_price":ref_price,
        "relative_difference_bps":(current_rate/ref_price-1)*10000 if ref_price else None,
        "ref_price_tolerance_bps":tolerance_bps,"max_accepted_rate":max_rate},
      "stake_pool":{"total_lamports":total_lamports,"pool_token_supply":pool_token_supply,
        "total_lamports_sol":total_lamports/1e9,"pool_token_supply_tokens":pool_supply_tokens,
        "exchange_rate":total_lamports/pool_token_supply if pool_token_supply else None,
        "validator_list":b58_encode(stake[98:130]),"reserve_stake":b58_encode(reserve_stake),
        "pool_mint":b58_encode(stake[162:194]),"manager_fee_account":b58_encode(stake[194:226]),
        "token_program_id":b58_encode(stake[226:258])},
      "target_obligation":{"pubkey":TARGET_OBLIGATION,"dsol_deposited_amount_raw":dsol_amount,
        "dsol_tokens":dsol_tokens,"share_of_pool_token_supply":target_share,
        "current_dsol_collateral_value_usd":dsol_tokens*current_rate*sol_usd,
        "collateral_value_at_ref_tolerance_ceiling_usd":dsol_tokens*max_rate*sol_usd,
        "collateral_value_delta_usd":collateral_delta},
      "donation_economics_to_max_ref_tolerance":{"max_accepted_splstake_rate":max_rate,
        "required_donation_lamports":donation_lamports,"required_donation_sol":donation_sol,
        "required_donation_usd":donation_usd,
        "target_position_share_of_donation_usd":target_share*donation_usd,
        "target_position_group2_max_borrow_capacity_increase_usd":GROUP2_MAX_LTV*collateral_delta,
        "target_position_group2_liquidation_threshold_increase_usd":GROUP2_LIQ_LTV*collateral_delta,
        "net_cost_after_pro_rata_dsol_value_gain_usd":donation_usd-target_share*donation_usd,
        "refreshed_target_debt_usd":CURRENT_DEBT_USD,
        "refreshed_target_unhealthy_value_usd":CURRENT_UNHEALTHY_USD,
        "max_true_value_of_dsol_withdrawable_at_ceiling_usd":max_withdraw_true_value},
      "caveat":"Donation calculation assumes a direct reserve-stake lamport donation is fully reflected in StakePool.total_lamports after update_balance. This is a sizing model, not proof that the Stake Pool instruction path permits or preserves such a donation."}
    print(json.dumps(result,indent=2))
if __name__=="__main__": main()
