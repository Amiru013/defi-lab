#!/usr/bin/env python3
"""Same-slot dSOL/SOL sequence test on an isolated Surfpool fork."""
from __future__ import annotations
import base64, hashlib, json, os, struct, subprocess, time, urllib.request
from pathlib import Path
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.hash import Hash
from solders.instruction import Instruction, AccountMeta
from solders.transaction import Transaction
from solders.system_program import transfer, TransferParams

RPC=os.environ.get("SURFPOOL_RPC","http://127.0.0.1:8899")
OBLIGATION="HKnvCBatfDhLmaLxNKfF4mDWGntLmTkgjuEjvqFAm1RN"
STAKE_POOL="9mhGNSPArRMHpLDMSmxAvuoizBqtBGqYdT8WGuqgxNdn"
STAKE_POOL_PROGRAM="SP12tWFxD9oJsVWNavTTBZvMbA6gkAmxtVgxdqvyvhY"
SCOPE_PROGRAM="HFn8GnPADiny6XqUoWE8uRPPxb29ikn4yTuPa9MF2fWJ"
SCOPE_PRICES="3t4JZcueEzTbVP6kLxXrL3VpWx45jDer4eqysweBchNH"
SCOPE_MAPPINGS="4zh6bmb77qX2CL7t5AJYCqa6YqFafbz3QJNeFvZjLowg"
SCOPE_TWAPS="6L6vUts9tYqxHVUCEFVc2mzZw6yxMn8C6a44cp5ga7e9"
INSTRUCTIONS_SYSVAR="Sysvar1nstructions1111111111111111111111111"
SYSTEM_PROGRAM="11111111111111111111111111111111"
DSOL_RESERVE="StGKGcLQoTsWzQ1tFY2bWqrdiuBhqdFE4niiAutQxQB"
SOL_RESERVE="d4A2prbA2whesmvHaL88BH6Ewn5N4bTSU2Ze8P6Bc4Q"
TARGET_REF_BPS=900
LAMPORTS_PER_SOL=1_000_000_000

def call(method, params=None):
    body=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params or []}).encode()
    req=urllib.request.Request(RPC,data=body,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=45) as response:
        payload=json.loads(response.read())
    if payload.get("error"):
        raise RuntimeError(f"{method}: {payload['error']}")
    return payload.get("result")

def account(pubkey):
    result=call("getAccountInfo",[pubkey,{"encoding":"base64","commitment":"processed"}])
    if not result or not result.get("value"):
        raise RuntimeError(f"missing account {pubkey}")
    value=result["value"]
    return {**value,"raw":base64.b64decode(value["data"][0])}

def u64(raw, off):
    return struct.unpack_from("<Q",raw,off)[0]

def b58(data: bytes) -> str:
    alphabet="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n=int.from_bytes(data,"big"); out=""
    while n:
        n,rem=divmod(n,58); out=alphabet[rem]+out
    pad=len(data)-len(data.lstrip(b"\\0"))
    return "1"*pad+(out or ("" if pad else "1"))

def send_ixs(payer, blockhash, instructions, skip_preflight=False):
    tx=Transaction.new_signed_with_payer(instructions,payer.pubkey(),[payer],blockhash)
    return call("sendTransaction",[base64.b64encode(bytes(tx)).decode(),{
        "encoding":"base64","skipPreflight":skip_preflight,"preflightCommitment":"processed"
    }])

def to_ix(item):
    metas=[AccountMeta(Pubkey.from_string(a["pubkey"]),a["is_signer"],a["is_writable"])
           for a in item["accounts"]]
    return Instruction(Pubkey.from_string(item["program_id"]),bytes.fromhex(item["data_hex"]),metas)

def main():
    deadline=time.time()+180
    while True:
        try:
            call("getHealth")
            break
        except Exception:
            if time.time()>deadline: raise
            time.sleep(2)

    # Read the live fork state and compute the donation needed to reach the configured
    # 9% reference-price tolerance for Scope entry 213 (SplStake).
    stake=account(STAKE_POOL)["raw"]
    prices=account(SCOPE_PRICES)["raw"]
    mappings=account(SCOPE_MAPPINGS)["raw"]
    price_off=40+56*213
    price_value=u64(prices,price_off)
    price_exp=u64(prices,price_off+8)
    ref_index=struct.unpack_from("<H",mappings,18440+2*213)[0]
    tolerance_bps=struct.unpack_from("<H",mappings,16904+2*213)[0]
    if ref_index==65535 or TARGET_REF_BPS>tolerance_bps:
        raise RuntimeError(f"invalid reference/tolerance: ref={ref_index}, tolerance={tolerance_bps}")
    ref_off=40+56*ref_index
    ref_value=u64(prices,ref_off)
    ref_exp=u64(prices,ref_off+8)
    target_price=ref_value*(10**(price_exp-ref_exp))*(10_000+TARGET_REF_BPS)//10_000
    total_before=u64(stake,258)
    supply_before=u64(stake,266)
    target_total=target_price*supply_before//(10**price_exp)
    donation=max(0,target_total-total_before)
    if donation<=0:
        raise RuntimeError("computed donation is not positive")

    validator_list=b58(stake[98:130])
    reserve_stake=b58(stake[130:162])
    pool_mint=b58(stake[162:194])
    manager_fee=b58(stake[194:226])
    token_program=b58(stake[226:258])
    stake_pool_pk=Pubkey.from_string(STAKE_POOL)
    stake_program_pk=Pubkey.from_string(STAKE_POOL_PROGRAM)
    withdraw_authority,_=Pubkey.find_program_address([bytes(stake_pool_pk),b"withdraw"],stake_program_pk)

    payer=Keypair()
    payer_path="/tmp/surfpool-dsol-payer.json"
    Path(payer_path).write_text(json.dumps(list(bytes(payer))))
    call("surfnet_setAccount",[str(payer.pubkey()),{
        "lamports":int(donation+100*LAMPORTS_PER_SOL),
        "data":"",
        "owner":SYSTEM_PROGRAM,
        "executable":False,
        "rentEpoch":0
    }])

    # Ask the checked Rust client to build canonical Kamino reserve/obligation refresh IXs.
    bundle_text=subprocess.check_output([
        "tools/kamino_dsol_fork_probe/target/debug/snapshot_probe",
        RPC,payer_path,OBLIGATION,"export_refresh_bundle"
    ],text=True)
    bundle=json.loads(bundle_text)
    refresh_ixs=[to_ix(x) for x in bundle["instructions"]]
    if len(refresh_ixs)!=3:
        raise RuntimeError(f"expected three canonical refresh instructions, got {len(refresh_ixs)}")
    liquidation_text=subprocess.check_output([
        "tools/kamino_dsol_fork_probe/target/debug/snapshot_probe",
        RPC,payer_path,OBLIGATION,"export_liquidation_bundle","1000000000"
    ],text=True)
    liquidation_bundle=json.loads(liquidation_text)
    setup_ixs=[to_ix(x) for x in liquidation_bundle["setup_instructions"]]
    liquidation_ix=to_ix(liquidation_bundle["liquidation_instruction"])
    borrow_text=subprocess.check_output([
        "tools/kamino_dsol_fork_probe/target/debug/snapshot_probe",
        RPC,payer_path,OBLIGATION,"export_borrow_bundle","1000000000"
    ],text=True)
    borrow_bundle=json.loads(borrow_text)
    borrow_ix=to_ix(borrow_bundle["borrow_instruction"])
    borrow_source=borrow_bundle["borrow_instruction_accounts"][6]
    borrow_fee_vault=borrow_bundle["borrow_instruction_accounts"][7]
    borrow_source_info=account(borrow_source)
    borrow_fee_vault_info=account(borrow_fee_vault)
    if borrow_source!=borrow_bundle["expected_reserve_source_liquidity"]:
        raise RuntimeError(f"borrow helper source vault mismatch: {borrow_source} vs {borrow_bundle['expected_reserve_source_liquidity']}")
    if borrow_fee_vault!=borrow_bundle["expected_reserve_liquidity_fee_receiver"]:
        raise RuntimeError(f"borrow helper fee vault mismatch: {borrow_fee_vault} vs {borrow_bundle['expected_reserve_liquidity_fee_receiver']}")
    farms_program=account("FarmsPZpWu9i7Kky8tPN37rs2TpmMrAZrC7S7vJa91Hr")

    # Transaction 1: real SOL donation to the Stake Pool reserve + permissionless balance update.
    donation_ix=transfer(TransferParams(
        from_pubkey=payer.pubkey(),
        to_pubkey=Pubkey.from_string(reserve_stake),
        lamports=int(donation)
    ))
    update_ix=Instruction(
        stake_program_pk,
        bytes([7]),
        [
            AccountMeta(stake_pool_pk,False,True),
            AccountMeta(withdraw_authority,False,False),
            AccountMeta(Pubkey.from_string(validator_list),False,True),
            AccountMeta(Pubkey.from_string(reserve_stake),False,False),
            AccountMeta(Pubkey.from_string(manager_fee),False,True),
            AccountMeta(Pubkey.from_string(pool_mint),False,True),
            AccountMeta(Pubkey.from_string(token_program),False,False),
        ]
    )
    # Transaction 2: Scope refresh is a separate top-level transaction. This is necessary:
    # Scope rejects a refresh preceded by non-compute instructions in the same transaction.
    scope_disc=hashlib.sha256(b"global:refresh_price_list").digest()[:8]
    scope_data=scope_disc+struct.pack("<I",1)+struct.pack("<H",213)
    scope_ix=Instruction(
        Pubkey.from_string(SCOPE_PROGRAM),scope_data,[
            AccountMeta(Pubkey.from_string(SCOPE_PRICES),False,True),
            AccountMeta(Pubkey.from_string(SCOPE_MAPPINGS),False,False),
            AccountMeta(Pubkey.from_string(SCOPE_TWAPS),False,True),
            AccountMeta(Pubkey.from_string(INSTRUCTIONS_SYSVAR),False,False),
            AccountMeta(stake_pool_pk,False,False),
        ]
    )

    slot_before=int(call("getSlot",[{"commitment":"processed"}]))
    paused=call("surfnet_pauseClock",[])
    slot_paused=int(paused["absoluteSlot"])
    blockhash=Hash.from_string(call("getLatestBlockhash",[{"commitment":"processed"}])["value"]["blockhash"])

    specs=[
        ("liquidator_ata_setup",setup_ixs,True),
        ("donation_and_stake_pool_update",[donation_ix,update_ix],True),
        ("scope_splstake_refresh",[scope_ix],True),
        ("kamino_refresh_dsol",[refresh_ixs[0]],True),
        ("kamino_refresh_sol",[refresh_ixs[1]],True),
        ("kamino_refresh_obligation",[refresh_ixs[2]],True),
        ("liquidation_v2",[liquidation_ix],True),
        ("borrow_v2_non_owner",[borrow_ix],True),
    ]
    signatures={}
    submit_errors={}
    for name,ixs,skip_preflight in specs:
        try:
            signatures[name]=send_ixs(payer,blockhash,ixs,skip_preflight)
        except Exception as exc:
            submit_errors[name]=str(exc)
            break

    if submit_errors:
        raise RuntimeError(json.dumps({"submit_errors":submit_errors,"signatures":signatures},indent=2))

    advanced=call("surfnet_timeTravel",[{"absoluteSlot":slot_paused+1}])
    target_slot=int(advanced["absoluteSlot"])
    deadline=time.time()+45
    tx_info={}
    while time.time()<deadline:
        for name,sig in signatures.items():
            if name in tx_info: continue
            tx=call("getTransaction",[sig,{"encoding":"json","commitment":"processed","maxSupportedTransactionVersion":0}])
            if tx:
                tx_info[name]={"slot":int(tx["slot"]),"meta_err":tx.get("meta",{}).get("err"),"logs":tx.get("meta",{}).get("logMessages",[])}
        if len(tx_info)==len(signatures): break
        time.sleep(0.25)

    if len(tx_info)!=len(signatures):
        raise RuntimeError(f"not all queued transactions finalized: {tx_info}")
    slots={x["slot"] for x in tx_info.values()}
    same_slot=len(slots)==1 and next(iter(slots))==slot_paused
    refresh_names=["liquidator_ata_setup","donation_and_stake_pool_update","scope_splstake_refresh",
                   "kamino_refresh_dsol","kamino_refresh_sol","kamino_refresh_obligation"]
    refresh_ok=all(tx_info[name]["meta_err"] is None for name in refresh_names)
    liquidation_error=tx_info["liquidation_v2"]["meta_err"]
    liquidation_logs=tx_info["liquidation_v2"]["logs"]
    liquidation_blocked=(liquidation_error == {"InstructionError":[0,{"Custom":6016}]} and any("ObligationHealthy" in line for line in liquidation_logs))
    borrow_error=tx_info["borrow_v2_non_owner"]["meta_err"]
    borrow_logs=tx_info["borrow_v2_non_owner"]["logs"]
    borrow_blocked=(borrow_error is not None and any(
        token in line for line in borrow_logs
        for token in ("InvalidObligationOwner","ConstraintHasOne","has_one","owner")
    ))

    stake_after=account(STAKE_POOL)["raw"]
    prices_after=account(SCOPE_PRICES)["raw"]
    dsol_after=account(DSOL_RESERVE)["raw"]
    sol_after=account(SOL_RESERVE)["raw"]
    obligation_after=account(OBLIGATION)["raw"]
    after_price=u64(prices_after,price_off)/(10**price_exp)
    before_price=price_value/(10**price_exp)
    rate_before=total_before/supply_before
    rate_after=u64(stake_after,258)/u64(stake_after,266)
    dsol_status={"slot":u64(dsol_after,16),"stale":dsol_after[24],"price_status":dsol_after[25]}
    sol_status={"slot":u64(sol_after,16),"stale":sol_after[24],"price_status":sol_after[25]}
    debt=float(int.from_bytes(obligation_after[2208:2224],"little"))
    unhealthy=float(int.from_bytes(obligation_after[2256:2272],"little"))
    health_factor=(unhealthy/debt) if debt else None

    # Read flash-loan fee directly from the SOL reserve's ReserveConfig.
    flash_fee_sf=u64(sol_after,4824+48)
    flash_fee_fraction=flash_fee_sf/(2**60)
    flash_fee_lamports=int(donation*flash_fee_fraction)
    ltv=0.92
    max_extra_borrow=donation*ltv
    best_case_net=max_extra_borrow-donation-flash_fee_lamports

    result={
        "status":"success" if refresh_ok and same_slot and liquidation_blocked and borrow_blocked else "failed",
        "mainnet_transaction_submitted":False,
        "method":"isolated Surfpool fork; eight separate signed transactions queued and finalized in one slot",
        "slot_before":slot_before,"slot_paused":slot_paused,"manual_advanced_slot":target_slot,
        "transaction_slots":tx_info,"refresh_sequence_succeeded":refresh_ok,"all_transactions_same_slot":same_slot,
        "liquidation_v2_error":liquidation_error,"liquidation_v2_logs":liquidation_logs,
        "liquidation_blocked_by_protocol":liquidation_blocked,
        "borrow_v2_non_owner_error":borrow_error,"borrow_v2_non_owner_logs":borrow_logs,
        "borrow_blocked_by_owner_check":borrow_blocked,
        "borrow_owner":borrow_bundle.get("obligation_owner"),"attacker":borrow_bundle.get("attacker"),
        "borrow_source_vault":borrow_source,"borrow_source_vault_owner":borrow_source_info["owner"],
        "borrow_fee_vault":borrow_fee_vault,"borrow_fee_vault_owner":borrow_fee_vault_info["owner"],
        "donation_sol":donation/LAMPORTS_PER_SOL,
        "scope_splstake_price_before":before_price,"scope_splstake_price_after":after_price,
        "scope_price_delta_pct":(after_price/before_price-1)*100,
        "stake_pool_exchange_rate_before":rate_before,"stake_pool_exchange_rate_after":rate_after,
        "stake_pool_exchange_rate_delta_pct":(rate_after/rate_before-1)*100,
        "dsol_reserve_last_update":dsol_status,"sol_reserve_last_update":sol_status,
        "obligation_health_factor_after_refresh":health_factor,
        "flash_loan_fee_fraction":flash_fee_fraction,
        "flash_loan_fee_sol":flash_fee_lamports/LAMPORTS_PER_SOL,
        "ltv_assumption":ltv,
        "maximum_theoretical_extra_borrow_sol_if_attacker_owned_entire_pool":max_extra_borrow/LAMPORTS_PER_SOL,
        "best_case_net_after_donation_and_flash_fee_sol":best_case_net/LAMPORTS_PER_SOL,
        "flashloan_across_multiple_transactions_possible":False,
        "reason_flashloan_not_usable":"Scope refresh must be a separate top-level transaction after donation; a flash loan must be repaid within its own transaction.",
        "signatures":signatures,
    }
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/surfpool-dsol-scope-sequence.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    if result["status"]!="success":
        raise RuntimeError("same-slot refresh sequence or expected liquidation/borrow authorization rejection did not complete")

if __name__=="__main__":
    main()
