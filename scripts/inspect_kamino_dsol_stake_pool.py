#!/usr/bin/env python3
"""Read-only validation of the SPL Stake Pool input used by Kamino dSOL's Scope price chain."""
from __future__ import annotations
# Fee serialization order follows the SPL Stake Pool Borsh struct: denominator, then numerator.
import argparse, base64, csv, json, struct
from decimal import Decimal
from pathlib import Path
import requests

DSOL_RESERVE = "StGKGcLQoTsWzQ1tFY2bWqrdiuBhqdFE4niiAutQxQB"
EXPECTED_STAKE_POOL_PROGRAM = "SP12tWFxD9oJsVWNavTTBZvMbA6gkAmxtVgxdqvyvhY"  # Sanctum Single Validator SPL Stake Pool
CLOCK_SYSVAR = "SysvarC1ock11111111111111111111111111111111"
RPCS = ["https://api.mainnet-beta.solana.com", "https://solana-rpc.publicnode.com", "https://solana.drpc.org"]

def b58(data: bytes) -> str:
    alphabet="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n=int.from_bytes(data,"big"); out=""
    while n:
        n,rem=divmod(n,58); out=alphabet[rem]+out
    pad=len(data)-len(data.lstrip(b"\0"))
    return "1"*pad+(out or ("" if pad else "1"))

def u64(data, off): return struct.unpack_from("<Q",data,off)[0]
def i64(data, off): return struct.unpack_from("<q",data,off)[0]

def read_fee(data, off):
    den=u64(data,off); num=u64(data,off+8)
    return {"numerator":num,"denominator":den,"bps":str(Decimal(num)*Decimal(10000)/Decimal(den)) if den else None},off+16

def read_future_fee(data, off):
    tag=data[off]
    if tag==0: return {"variant":"None","fee":None},off+1
    if tag in (1,2):
        fee,nxt=read_fee(data,off+1)
        return {"variant":"One" if tag==1 else "Two","fee":fee},nxt
    raise ValueError(f"unknown FutureEpoch tag {tag} at {off}")

def read_option_pubkey(data, off):
    tag=data[off]
    if tag==0: return None,off+1
    if tag==1: return b58(data[off+1:off+33]),off+33
    raise ValueError(f"unknown Option<Pubkey> tag {tag} at {off}")

def rpc_accounts(addresses):
    failures=[]
    for endpoint in RPCS:
        try:
            body={"jsonrpc":"2.0","id":1,"method":"getMultipleAccounts","params":[addresses,{"encoding":"base64","commitment":"finalized"}]}
            r=requests.post(endpoint,json=body,headers={"Content-Type":"application/json","User-Agent":"defi-lab-readonly-research/1.0"},timeout=(10,60))
            r.raise_for_status(); result=r.json()
            if result.get("error"): raise RuntimeError(json.dumps(result["error"]))
            return endpoint,result["result"]["context"]["slot"],result["result"]["value"],failures
        except Exception as e: failures.append({"rpc":endpoint,"error":str(e)})
    raise RuntimeError(json.dumps(failures))

def decode_pool(raw):
    if len(raw)<282: raise ValueError(f"stake pool account too short: {len(raw)}")
    if raw[0]!=1: raise ValueError(f"account type is {raw[0]}, expected StakePool=1")
    out={
      "manager":b58(raw[1:33]),"staker":b58(raw[33:65]),
      "stake_deposit_authority":b58(raw[65:97]),"stake_withdraw_bump_seed":raw[97],
      "validator_list":b58(raw[98:130]),"reserve_stake":b58(raw[130:162]),
      "pool_mint":b58(raw[162:194]),"manager_fee_account":b58(raw[194:226]),
      "token_program_id":b58(raw[226:258]),"total_lamports":u64(raw,258),
      "pool_token_supply":u64(raw,266),"last_update_epoch":u64(raw,274)
    }
    off=330
    out["epoch_fee"],off=read_fee(raw,off)
    out["next_epoch_fee"],off=read_future_fee(raw,off)
    out["preferred_deposit_validator_vote_address"],off=read_option_pubkey(raw,off)
    out["preferred_withdraw_validator_vote_address"],off=read_option_pubkey(raw,off)
    out["stake_deposit_fee"],off=read_fee(raw,off)
    out["stake_withdrawal_fee"],off=read_fee(raw,off)
    out["next_stake_withdrawal_fee"],off=read_future_fee(raw,off)
    out["stake_referral_fee_pct"]=raw[off]; off+=1
    out["sol_deposit_authority"],off=read_option_pubkey(raw,off)
    out["sol_deposit_fee"],off=read_fee(raw,off)
    out["sol_referral_fee_pct"]=raw[off]; off+=1
    out["sol_withdraw_authority"],off=read_option_pubkey(raw,off)
    out["sol_withdrawal_fee"],off=read_fee(raw,off)
    out["next_sol_withdrawal_fee"],off=read_future_fee(raw,off)
    out["last_epoch_pool_token_supply"]=u64(raw,off); off+=8
    out["last_epoch_total_lamports"]=u64(raw,off); off+=8
    out["decoded_bytes"]=off
    out["rate_total_lamports_per_pool_token"]=str(Decimal(out["total_lamports"])/Decimal(out["pool_token_supply"])) if out["pool_token_supply"] else None
    return out

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--trees",default="artifacts/solana/kamino_scope_entry_trees.csv")
    ap.add_argument("--out",default="artifacts/solana/nonstable-solbtc/kamino_dsol_stake_pool_validation.json")
    a=ap.parse_args()
    matches=[]
    with open(a.trees,newline="",encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("reserve")!=DSOL_RESERVE or row.get("chain_kind")!="price": continue
            tree=json.loads(row.get("tree_json") or "{}")
            if tree.get("oracle_type_name")=="SplStake":
                matches.append(tree)
    if not matches: raise SystemExit("No SplStake price-chain entry found for dSOL reserve")
    pool_key=matches[0]["mapping_identifier"]
    endpoint,slot,values,failures=rpc_accounts([pool_key,CLOCK_SYSVAR])
    if not values[0] or not values[0].get("data"): raise SystemExit("Stake pool account missing")
    if not values[1] or not values[1].get("data"): raise SystemExit("Clock sysvar account missing")
    pool_raw=base64.b64decode(values[0]["data"][0])
    clock_raw=base64.b64decode(values[1]["data"][0])
    pool=decode_pool(pool_raw)
    if len(clock_raw)<40: raise SystemExit(f"Clock sysvar too short: {len(clock_raw)}")
    clock={"slot":u64(clock_raw,0),"epoch_start_timestamp":i64(clock_raw,8),
           "epoch":u64(clock_raw,16),"leader_schedule_epoch":u64(clock_raw,24),"unix_timestamp":i64(clock_raw,32)}
    elapsed=clock["unix_timestamp"]-clock["epoch_start_timestamp"]
    stale_condition=((pool["last_update_epoch"]+1==clock["epoch"] and elapsed>=3600) or (pool["last_update_epoch"]+1<clock["epoch"]))
    fees=[pool[k] for k in ("stake_deposit_fee","stake_withdrawal_fee","sol_deposit_fee","sol_withdrawal_fee")]
    max_fee_bps=max((Decimal(x["bps"]) for x in fees if x.get("bps") is not None),default=Decimal(0))
    scope_price=Decimal(str(matches[0].get("price_decimal")))
    result={"reserve":DSOL_RESERVE,"scope_splstake_entry":matches[0]["entry_id"],"stake_pool_account":pool_key,
      "rpc_endpoint":endpoint,"rpc_context_slot":slot,"stake_pool_owner":values[0].get("owner"),
      "stake_pool_owner_matches_expected":values[0].get("owner")==EXPECTED_STAKE_POOL_PROGRAM,
      "stake_pool_space":values[0].get("space"),"stake_pool":pool,"clock":clock,
      "seconds_since_epoch_start":elapsed,"scope_reported_splstake_rate":str(scope_price),
      "decoded_pool_rate":pool["rate_total_lamports_per_pool_token"],
      "rate_matches_scope_within_1e-12":bool(pool["rate_total_lamports_per_pool_token"] and abs(Decimal(pool["rate_total_lamports_per_pool_token"])-scope_price)<Decimal("1e-12")),
      "stake_pool_epoch_update_is_stale_by_scope_rule":stale_condition,
      "max_deposit_withdraw_fee_bps":str(max_fee_bps),"fee_check_passes_60_bps":max_fee_bps<=Decimal(60),
      "scope_splstake_price_valid_by_epoch_rule":not stale_condition,"rpc_failures":failures,
      "methodology":"Read-only decode of the exact SPL Stake Pool account referenced by Scope. Mirrors Scope SplStake epoch freshness rule and 60 bps fee ceiling; does not mutate or submit transactions."}
    Path(a.out).parent.mkdir(parents=True,exist_ok=True)
    Path(a.out).write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    return 0 if result["stake_pool_owner_matches_expected"] and result["rate_matches_scope_within_1e-12"] is True else 2

if __name__=="__main__": main()
