#!/usr/bin/env python3
"""Read-only local-fork smoke test for Kamino dSOL/SOL. No transaction is submitted."""
from __future__ import annotations
import argparse, base64, json, os, struct, subprocess, time, urllib.request, urllib.error
from pathlib import Path

KLEND="KLend2g3cP87fffoy8q1mQqGKjrxjC8boSyAYavgmjD"
FARMS_PROGRAM="FarmsPZpWu9i7Kky8tPN37rs2TpmMrAZrC7S7vJa91Hr"
MARKET="7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF"
DSOL_RESERVE="StGKGcLQoTsWzQ1tFY2bWqrdiuBhqdFE4niiAutQxQB"
SOL_RESERVE="d4A2prbA2whesmvHaL88BH6Ewn5N4bTSU2Ze8P6Bc4Q"
SCOPE_PROGRAM="HFn8GnPADiny6XqUoWE8uRPPxb29ikn4yTuPa9MF2fWJ"
SCOPE_PRICES="3t4JZcueEzTbVP6kLxXrL3VpWx45jDer4eqysweBchNH"
SCOPE_MAPPINGS="4zh6bmb77qX2CL7t5AJYCqa6YqFafbz3QJNeFvZjLowg"
SCOPE_TWAPS="6L6vUts9tYqxHVUCEFVc2mzZw6yxMn8C6a44cp5ga7e9"
STAKE_PROGRAM_ID="Stake11111111111111111111111111111111111111"
TOKEN_PROGRAM_ID="TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
STAKE_POOL="9mhGNSPArRMHpLDMSmxAvuoizBqtBGqYdT8WGuqgxNdn"
STAKE_POOL_PROGRAM="SP12tWFxD9oJsVWNavTTBZvMbA6gkAmxtVgxdqvyvhY"
LOADER="BPFLoaderUpgradeab1e11111111111111111111111"
CLOCK_SYSVAR="SysvarC1ock11111111111111111111111111111111"
RPCS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com","https://solana.drpc.org"]

def b58(data: bytes) -> str:
    alphabet="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n=int.from_bytes(data,"big"); out=""
    while n:
        n,rem=divmod(n,58); out=alphabet[rem]+out
    pad=len(data)-len(data.lstrip(b"\0"))
    return "1"*pad+(out or ("" if pad else "1"))

def rpc(url, method, params=None):
    body=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params or []}).encode()
    req=urllib.request.Request(url,data=body,headers={"Content-Type":"application/json","User-Agent":"defi-lab-local-fork-smoke/1.0"})
    with urllib.request.urlopen(req,timeout=20) as r: payload=json.loads(r.read())
    if payload.get("error"): raise RuntimeError(json.dumps(payload["error"]))
    return payload.get("result")

def decode_clock(value):
    raw=base64.b64decode(value["data"][0])
    if len(raw)<40: raise RuntimeError("Clock sysvar data too short")
    return {"slot":struct.unpack_from("<Q",raw,0)[0],
      "epoch_start_timestamp":struct.unpack_from("<q",raw,8)[0],
      "epoch":struct.unpack_from("<Q",raw,16)[0],
      "leader_schedule_epoch":struct.unpack_from("<Q",raw,24)[0],
      "unix_timestamp":struct.unpack_from("<q",raw,32)[0]}

def write_account_override(pubkey,value,path,mutator):
    raw=bytearray(base64.b64decode(value["data"][0]))
    mutator(raw)
    account_json={"pubkey":pubkey,"account":{
      "lamports":value["lamports"],
      "data":[base64.b64encode(raw).decode(),"base64"],
      "owner":value["owner"],"executable":value["executable"],
      "rentEpoch":value.get("rentEpoch",0)}}
    Path(path).write_text(json.dumps(account_json))
    return {"pubkey":pubkey,"path":str(path),"data_length":len(raw),"owner":value["owner"]}

def normalize_last_update(raw):
    if len(raw)<32: raise RuntimeError("Reserve/Obligation account too short for LastUpdate")
    # Both Reserve and Obligation place an 8-byte version/tag before LastUpdate.
    # LastUpdate therefore starts at account-data offset 16 (after Anchor discriminator).
    raw[16:24]=struct.pack("<Q",0)
    raw[24]=1
    raw[25]=0

def normalize_stake_pool_epoch(raw):
    if len(raw)<282: raise RuntimeError("Stake Pool account too short")
    raw[274:282]=struct.pack("<Q",0)

def preflight_local_clock(solana_bin, source, slot, ledger):
    """Measure the test-validator Clock after --warp-slot before building oracle overrides."""
    url="http://127.0.0.1:8898"
    cmd=[solana_bin,"--reset","--quiet","--url",source,"--ledger",ledger,
         "--rpc-port","8898","--warp-slot",str(slot)]
    proc=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
    try:
        wait_health(url,proc)
        return decode_clock(account(url,CLOCK_SYSVAR))
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)

def wait_health(url, proc, seconds=240):
    deadline=time.time()+seconds
    last=None
    while time.time()<deadline:
        if proc.poll() is not None: raise RuntimeError(f"validator exited {proc.returncode}")
        try:
            if rpc(url,"getHealth")== "ok": return
        except Exception as e: last=str(e)
        time.sleep(2)
    raise TimeoutError(f"validator health timeout: {last}")

def account(url,address):
    result=rpc(url,"getAccountInfo",[address,{"encoding":"base64","commitment":"confirmed"}])
    value=result.get("value") if result else None
    if value is None: raise RuntimeError(f"missing fork account {address}")
    return value

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--solana-bin",default=os.environ.get("SOLANA_BIN","solana-test-validator"))
    ap.add_argument("--ledger",default="/tmp/kamino-dsol-fork-ledger")
    ap.add_argument("--out",default="artifacts/solana/nonstable-solbtc/kamino_dsol_local_fork_smoke.json")
    ap.add_argument("--obligation",default=None)
    ap.add_argument("--probe",action="store_true")
    ap.add_argument("--withdraw-authz-probe",action="store_true")
    ap.add_argument("--liquidation-sim-probe",action="store_true")
    ap.add_argument("--probe-out",default="artifacts/solana/nonstable-solbtc/kamino_dsol_refresh_probe.json")
    ap.add_argument("--splstake-shock-bps",type=int,default=0)
    ap.add_argument("--sol-usd-shock-bps",type=int,default=0)
    ap.add_argument("--donation-probe",action="store_true")
    ap.add_argument("--donation-target-ref-bps",type=int,default=900)
    ap.add_argument("--donation-probe-out",default="artifacts/solana/nonstable-solbtc/kamino_dsol_donation_probe.json")
    a=ap.parse_args()
    Path(a.out).parent.mkdir(parents=True,exist_ok=True)
    records=[]; final_error=None
    payer_keypair_path="/tmp/kamino-dsol-fork-payer.json"
    payer_account_path="/tmp/kamino-dsol-fork-payer-account.json"
    subprocess.run(["solana-keygen","new","--no-bip39-passphrase","--silent","--force","--outfile",payer_keypair_path],check=True)
    payer_pubkey=subprocess.check_output(["solana-keygen","pubkey",payer_keypair_path],text=True).strip()
    if a.probe or a.donation_probe or a.withdraw_authz_probe or a.liquidation_sim_probe:
        # Compile before starting the local validator so source and local Clock timestamps stay aligned.
        subprocess.run(["cargo","build","--manifest-path","tools/kamino_dsol_fork_probe/Cargo.toml"],check=True)
    for source in RPCS:
        withdraw_pda_info=None
        log_path=Path("/tmp/kamino-dsol-validator.log")
        log=log_path.open("w")
        try:
            addresses=[DSOL_RESERVE,SOL_RESERVE,STAKE_POOL]
            if a.obligation: addresses.append(a.obligation)
            source_batch=rpc(source,"getMultipleAccounts",[addresses,{"encoding":"base64","commitment":"finalized"}])
            source_context_slot=source_batch["context"]["slot"]
            source_values=source_batch["value"]
            source_clock=decode_clock(account(source,CLOCK_SYSVAR))
            stake_raw=base64.b64decode(source_values[2]["data"][0])
            validator_list=b58(stake_raw[98:130])
            reserve_stake=b58(stake_raw[130:162])
            pool_mint=b58(stake_raw[162:194])
            manager_fee_account=b58(stake_raw[194:226])
            token_program=b58(stake_raw[226:258])
            repay_pda_info=None
            if a.withdraw_authz_probe or a.liquidation_sim_probe:
                pda_bin="tools/kamino_dsol_fork_probe/target/debug/pda_probe"
                withdraw_pda_info=json.loads(subprocess.check_output(
                    [pda_bin,source,DSOL_RESERVE,a.obligation],text=True))
                repay_pda_info=json.loads(subprocess.check_output(
                    [pda_bin,source,SOL_RESERVE,a.obligation],text=True))
            donation_lamports=0
            donation_context={}
            payer_lamports=100_000_000_000
            if a.donation_probe:
                scope_price_source=account(source,SCOPE_PRICES)
                scope_mapping_source=account(source,SCOPE_MAPPINGS)
                price_raw=base64.b64decode(scope_price_source["data"][0])
                mapping_raw=base64.b64decode(scope_mapping_source["data"][0])
                price_off=40+56*213
                price_exp=struct.unpack_from("<Q",price_raw,price_off+8)[0]
                ref_index=struct.unpack_from("<H",mapping_raw,18440+2*213)[0]
                tolerance_bps=struct.unpack_from("<H",mapping_raw,16904+2*213)[0]
                if ref_index==65535 or a.donation_target_ref_bps>tolerance_bps:
                    raise RuntimeError("invalid SplStake reference-price tolerance inputs")
                ref_off=40+56*ref_index
                ref_value=struct.unpack_from("<Q",price_raw,ref_off)[0]
                ref_exp=struct.unpack_from("<Q",price_raw,ref_off+8)[0]
                if price_exp<ref_exp: raise RuntimeError("unexpected Scope price exponent ordering")
                target_rate_raw=ref_value*(10**(price_exp-ref_exp))*(10000+a.donation_target_ref_bps)//10000
                total_lamports=struct.unpack_from("<Q",stake_raw,258)[0]
                pool_supply=struct.unpack_from("<Q",stake_raw,266)[0]
                target_total_lamports=target_rate_raw*pool_supply//(10**price_exp)
                donation_lamports=max(0,target_total_lamports-total_lamports)
                if donation_lamports<=0: raise RuntimeError("computed donation is not positive")
                payer_lamports=donation_lamports+100_000_000_000
                donation_context={"target_ref_tolerance_bps":a.donation_target_ref_bps,
                  "splstake_ref_tolerance_bps":tolerance_bps,"ref_price_index":ref_index,
                  "target_rate":target_rate_raw/(10**price_exp),"donation_lamports":donation_lamports,
                  "donation_sol":donation_lamports/1e9}
            payer_account={"pubkey":payer_pubkey,"account":{"lamports":payer_lamports,"data":["","base64"],
              "owner":"11111111111111111111111111111111","executable":False,"rentEpoch":0}}
            Path(payer_account_path).write_text(json.dumps(payer_account))
            override_dir=Path("/tmp/kamino-dsol-overrides"); override_dir.mkdir(exist_ok=True)
            overrides=[]
            for index,(address,label) in enumerate([(DSOL_RESERVE,"dsol-reserve"),(SOL_RESERVE,"sol-reserve")]):
                overrides.append(write_account_override(address,source_values[index],override_dir/f"{label}.json",normalize_last_update))
            overrides.append(write_account_override(STAKE_POOL,source_values[2],override_dir/"dsol-stake-pool.json",normalize_stake_pool_epoch))
            if a.obligation:
                overrides.append(write_account_override(a.obligation,source_values[3],override_dir/"target-obligation.json",normalize_last_update))
            programdata_addresses={}
            def add_local_programdata_override(program_id,label):
                program_value=account(source,program_id)
                program_raw=base64.b64decode(program_value["data"][0])
                if len(program_raw)<36: raise RuntimeError(f"{label} Program account data too short")
                programdata_address=b58(program_raw[4:36])
                programdata_value=account(source,programdata_address)
                # Load the executable Program and ProgramData accounts as local
                # overrides instead of asking test-validator to refetch them via
                # its separate clone client (which has hit provider 403s).
                overrides.append(write_account_override(
                    program_id,program_value,
                    override_dir/f"{label.lower()}-program.json",
                    lambda raw: None))
                def reset_programdata_deployment_slot(raw):
                    if len(raw)<45: raise RuntimeError(f"{label} ProgramData too short")
                    struct.pack_into("<Q",raw,4,0)
                overrides.append(write_account_override(
                    programdata_address,programdata_value,
                    override_dir/f"{label.lower()}-programdata.json",
                    reset_programdata_deployment_slot))
                programdata_addresses[label]=programdata_address
            add_local_programdata_override(KLEND,"Kamino")
            add_local_programdata_override(SCOPE_PROGRAM,"Scope")
            if a.liquidation_sim_probe:
                add_local_programdata_override(FARMS_PROGRAM,"Farms")
            if a.donation_probe:
                add_local_programdata_override(STAKE_POOL_PROGRAM,"StakePool")
            # --warp-slot advances the local validator Clock from its own genesis
            # epoch start. Measure that actual Clock instead of using runner time.time(),
            # which can be ~10h different after warping to a high mainnet slot.
            preflight_clock=preflight_local_clock(
                a.solana_bin,source,source_context_slot,"/tmp/kamino-dsol-clock-preflight")
            clock_delta_seconds=int(preflight_clock["unix_timestamp"])-int(source_clock["unix_timestamp"])
            scope_value=account(source,SCOPE_PRICES)
            twap_value=account(source,SCOPE_TWAPS)
            def align_scope_price_timestamps(raw):
                if len(raw)<40 or (len(raw)-40)%56!=0:
                    raise RuntimeError("unexpected Scope OraclePrices account layout")
                for entry_id in range((len(raw)-40)//56):
                    off=40+56*entry_id
                    timestamp=struct.unpack_from("<Q",raw,off+24)[0]
                    if timestamp:
                        shifted=timestamp+clock_delta_seconds
                        if shifted<0 or shifted>2**64-1: raise RuntimeError("Scope price timestamp overflow")
                        struct.pack_into("<Q",raw,off+24,shifted)
                for entry_id,bps in ((213,a.splstake_shock_bps),(3,a.sol_usd_shock_bps)):
                    if not bps: continue
                    off=40+56*entry_id
                    old=struct.unpack_from("<Q",raw,off)[0]
                    new=int(old*(10000+bps)/10000)
                    if new<=0 or new>2**64-1: raise RuntimeError(f"invalid shocked price for entry {entry_id}")
                    struct.pack_into("<Q",raw,off,new)
            def align_scope_twap_timestamps(raw):
                if len(raw)<72 or (len(raw)-72)%672!=0:
                    raise RuntimeError("unexpected Scope OracleTwaps account layout")
                for entry_id in range((len(raw)-72)//672):
                    off=72+672*entry_id
                    timestamp=struct.unpack_from("<Q",raw,off+8)[0]
                    if timestamp:
                        shifted=timestamp+clock_delta_seconds
                        if shifted<0 or shifted>2**64-1: raise RuntimeError("Scope TWAP timestamp overflow")
                        struct.pack_into("<Q",raw,off+8,shifted)
            scope_price_override=write_account_override(SCOPE_PRICES,scope_value,override_dir/"scope-prices-local-clock.json",align_scope_price_timestamps)
            scope_twap_override=write_account_override(SCOPE_TWAPS,twap_value,override_dir/"scope-twaps-local-clock.json",align_scope_twap_timestamps)
            overrides.extend([scope_price_override,scope_twap_override])
        except Exception as e:
            records.append({"source_rpc":source,"error":f"source account normalization failed: {e}"})
            log.close()
            continue
        cmd=[a.solana_bin,"--reset","--quiet","--url",source,"--ledger",a.ledger,"--rpc-port","8899",
             "--warp-slot",str(source_context_slot),
             "--account",payer_pubkey,payer_account_path,
             "--clone",MARKET,"--clone",SCOPE_MAPPINGS]
        farms_program_owner=None
        if a.withdraw_authz_probe or a.liquidation_sim_probe:
            # Clone token mints and reserve vaults. The non-owner check is performed
            # before optional Farms CPI account validation, so no Farms execution is needed.
            dsol_raw=base64.b64decode(source_values[0]["data"][0])
            sol_raw=base64.b64decode(source_values[1]["data"][0])
            dsol_fee_vault=b58(dsol_raw[192:224])
            sol_liquidity_mint=b58(sol_raw[128:160])
            sol_liquidity_supply=b58(sol_raw[160:192])
            sol_fee_vault=b58(sol_raw[192:224])
            farm_accounts=[]
            for info in (withdraw_pda_info,repay_pda_info):
                for key in ("farm_collateral","farm_debt",
                            "collateral_obligation_farm_user_state","debt_obligation_farm_user_state"):
                    address=info.get(key)
                    if address and address!="11111111111111111111111111111111" and address not in farm_accounts:
                        farm_accounts.append(address)
            # Prefetch each state account through the same RPC client used by the
            # probes, then inject it as a local account override. The validator's
            # internal --clone fetch path can fail independently (403/429 or transient
            # provider errors) even when getAccountInfo succeeds.
            clone_addresses = [
                withdraw_pda_info["liquidity_mint"],withdraw_pda_info["liquidity_token_program"],
                withdraw_pda_info["collateral_supply_vault"],
                withdraw_pda_info["collateral_mint"],
                withdraw_pda_info["liquidity_supply_vault"],dsol_fee_vault,
                sol_liquidity_mint,sol_liquidity_supply,sol_fee_vault,*farm_accounts
            ]
            optional_farm_accounts = set(farm_accounts)
            unavailable_farm_accounts = set()
            for clone_address in dict.fromkeys(clone_addresses):
                try:
                    clone_value = account(source, clone_address)
                except RuntimeError as exc:
                    # Some farm-state PDAs are not initialized for this position.
                    # Record them as unavailable and omit them from local-fork
                    # verification; do not later require an account we skipped.
                    if clone_address in optional_farm_accounts and "missing fork account" in str(exc):
                        unavailable_farm_accounts.add(clone_address)
                        continue
                    raise
                clone_override = write_account_override(
                    clone_address, clone_value,
                    override_dir / f"clone-{clone_address}.json",
                    lambda raw: None,
                )
                overrides.append(clone_override)
        if a.donation_probe:
            stake_program_info=account(source,STAKE_POOL_PROGRAM)
            # Fetch Stake Pool dependencies with the same RPC client as the
            # primary snapshot, then inject them as local overrides. The
            # validator's separate --clone client has failed on public RPCs.
            donation_accounts=[
                (validator_list,"Stake Pool validator list"),
                (reserve_stake,"Stake Pool reserve stake"),
                (pool_mint,"Stake Pool pool mint"),
                (manager_fee_account,"Stake Pool manager fee account"),
                (token_program,"SPL Token program"),
            ]
            for clone_address,label in donation_accounts:
                try:
                    clone_value=account(source,clone_address)
                except Exception as exc:
                    raise RuntimeError(f"unable to prefetch {label} ({clone_address}): {exc}") from exc
                clone_override=write_account_override(
                    clone_address,clone_value,
                    override_dir/f"donation-{label.lower().replace(' ','-')}.json",
                    lambda raw: None,
                )
                overrides.append(clone_override)
        # Scope prices and TWAPs are timestamp-aligned local overrides above.
        for item in overrides:
            cmd += ["--account",item["pubkey"],item["path"]]
        proc=None
        try:
            proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT)
            local="http://127.0.0.1:8899"
            wait_health(local,proc)
            program=account(local,KLEND)
            if not program.get("executable") or program.get("owner")!=LOADER:
                raise RuntimeError("Kamino program clone is not executable under upgradeable loader")
            def verify_upgradeable_program(program_id,label):
                prog=account(local,program_id)
                if not prog.get("executable") or prog.get("owner")!=LOADER:
                    raise RuntimeError(f"{label} clone is not executable under upgradeable loader")
                raw=base64.b64decode(prog["data"][0])
                if len(raw)<36: raise RuntimeError(f"{label} program account data too short")
                pd_address=b58(raw[4:36])
                pd_account=account(local,pd_address)
                pd_data=base64.b64decode(pd_account["data"][0])
                if pd_account.get("owner")!=LOADER or len(pd_data)<=45:
                    raise RuntimeError(f"{label} ProgramData account missing or invalid")
                return {"program_id":program_id,"programdata":pd_address,"programdata_length":len(pd_data),"executable":True}
            kamino_program_info=verify_upgradeable_program(KLEND,"Kamino")
            scope_program_info=verify_upgradeable_program(SCOPE_PROGRAM,"Scope")
            farms_program_info=verify_upgradeable_program(FARMS_PROGRAM,"Farms") if a.liquidation_sim_probe else None
            stake_pool_program_info_local=None
            if a.donation_probe:
                stake_prog=account(local,STAKE_POOL_PROGRAM)
                if not stake_prog.get("executable"): raise RuntimeError("Stake Pool program clone is not executable")
                stake_pool_program_info_local={"program_id":STAKE_POOL_PROGRAM,"owner":stake_prog.get("owner"),"executable":True}
            programdata=kamino_program_info["programdata"]
            pd=account(local,programdata)
            checks=[
              (MARKET,KLEND,"market"),
              (DSOL_RESERVE,KLEND,"dSOL reserve"),
              (SOL_RESERVE,KLEND,"SOL reserve"),
              (SCOPE_PROGRAM,LOADER,"Scope program"),
              (SCOPE_PRICES,SCOPE_PROGRAM,"Scope OraclePrices"),
              (SCOPE_TWAPS,SCOPE_PROGRAM,"Scope OracleTwaps"),
              (SCOPE_MAPPINGS,SCOPE_PROGRAM,"Scope OracleMappings"),
              (STAKE_POOL,STAKE_POOL_PROGRAM,"dSOL stake pool")
            ]
            if a.obligation:
                checks.append((a.obligation,KLEND,"target dSOL/SOL obligation"))
            if a.withdraw_authz_probe or a.liquidation_sim_probe:
                checks += [
                  (withdraw_pda_info["liquidity_mint"],withdraw_pda_info["liquidity_token_program"],"dSOL pool mint"),
                  (withdraw_pda_info["collateral_supply_vault"],withdraw_pda_info["liquidity_token_program"],"dSOL collateral supply vault"),
                  (withdraw_pda_info["collateral_mint"],withdraw_pda_info["liquidity_token_program"],"dSOL collateral mint"),
                  (withdraw_pda_info["liquidity_supply_vault"],withdraw_pda_info["liquidity_token_program"],"dSOL liquidity supply vault"),
                  (sol_liquidity_mint,withdraw_pda_info["liquidity_token_program"],"SOL/WSOL mint"),
                  (sol_liquidity_supply,withdraw_pda_info["liquidity_token_program"],"SOL liquidity supply vault"),
                  (sol_fee_vault,withdraw_pda_info["liquidity_token_program"],"SOL liquidity fee vault"),
                  (dsol_fee_vault,withdraw_pda_info["liquidity_token_program"],"dSOL liquidity fee vault")
                ]
                checks += [(address,FARMS_PROGRAM,f"Kamino farm account {address}")
                           for address in farm_accounts if address not in unavailable_farm_accounts]
            if a.donation_probe:
                checks += [(SCOPE_TWAPS,SCOPE_PROGRAM,"Scope OracleTwaps"),
                  (validator_list,STAKE_POOL_PROGRAM,"Stake Pool validator list"),
                  (reserve_stake,STAKE_PROGRAM_ID,"Stake Pool reserve stake"),
                  (pool_mint,token_program,"Stake Pool mint"),
                  (manager_fee_account,token_program,"Stake Pool manager fee account")]
            verified=[]
            for address,owner,label in checks:
                try:
                    value=account(local,address)
                except Exception as lookup_error:
                    raise RuntimeError(f"{label} ({address}) missing or unreadable on local fork: {lookup_error}") from lookup_error
                if value.get("owner")!=owner: raise RuntimeError(f"{label} ({address}) owner mismatch: {value.get('owner')}")
                verified.append({"label":label,"address":address,"owner":value.get("owner"),"data_length":len(base64.b64decode(value["data"][0]))})
            donation_result=None
            if a.donation_probe:
                donation_cmd=["tools/kamino_dsol_fork_probe/target/debug/donation_probe",local,payer_keypair_path,
                  str(donation_lamports),STAKE_POOL,STAKE_POOL_PROGRAM,validator_list,reserve_stake,pool_mint,
                  manager_fee_account,token_program,SCOPE_PRICES,SCOPE_MAPPINGS,SCOPE_TWAPS,SCOPE_PROGRAM,a.donation_probe_out]
                subprocess.run(donation_cmd,check=True)
                donation_result=json.loads(Path(a.donation_probe_out).read_text())
            probe_result=None
            if a.probe:
                if not a.obligation: raise RuntimeError("--probe requires --obligation")
                probe_cmd=["tools/kamino_dsol_fork_probe/target/debug/kamino-dsol-fork-probe",local,a.obligation,a.probe_out,payer_keypair_path]
                subprocess.run(probe_cmd,check=True)
                probe_result=json.loads(Path(a.probe_out).read_text())
            withdraw_authz_result=None
            if a.withdraw_authz_probe:
                if not a.obligation: raise RuntimeError("--withdraw-authz-probe requires --obligation")
                withdraw_cmd=["tools/kamino_dsol_fork_probe/target/debug/withdraw_probe",local,payer_keypair_path,
                  a.obligation,"10000",a.out+".withdraw-authz.json"]
                subprocess.run(withdraw_cmd,check=True)
                withdraw_authz_result=json.loads(Path(a.out+".withdraw-authz.json").read_text())
            liquidation_sim_result=None
            if a.liquidation_sim_probe:
                if not a.obligation: raise RuntimeError("--liquidation-sim-probe requires --obligation")
                liquidation_cmd=["tools/kamino_dsol_fork_probe/target/debug/snapshot_probe",local,payer_keypair_path,
                  a.obligation,"liquidate_v2_sim","1000000000"]
                liquidation_text=subprocess.check_output(liquidation_cmd,text=True)
                liquidation_sim_result=json.loads(liquidation_text)
            local_payer=account(local,payer_pubkey)
            local_slot=rpc(local,"getSlot",[{"commitment":"processed"}])
            local_clock=decode_clock(account(local,CLOCK_SYSVAR))
            actual_clock_delta=int(local_clock["unix_timestamp"])-int(source_clock["unix_timestamp"])
            clock_drift_warning=abs(actual_clock_delta-clock_delta_seconds)>90
            local_scope_raw=base64.b64decode(account(local,SCOPE_PRICES)["data"][0])
            aligned_price_ages={}
            for entry_id in (213,3):
                off=40+56*entry_id
                price_ts=struct.unpack_from("<q",local_scope_raw,off+24)[0]
                aligned_price_ages[str(entry_id)]=int(local_clock["unix_timestamp"])-price_ts
            scope_spot_prices_fresh=all(0<=age<=120 for age in aligned_price_ages.values())
            result={"status":"success","source_rpc":source,"source_context_slot":source_context_slot,"source_clock":source_clock,
              "preflight_local_clock":preflight_clock,
              "local_rpc":local,"local_slot":local_slot,"local_clock":local_clock,
              "clock_alignment_delta_seconds":clock_delta_seconds,
              "clock_timestamp_delta_seconds":actual_clock_delta,"clock_drift_warning":clock_drift_warning,
              "aligned_scope_price_ages_seconds":aligned_price_ages,"scope_spot_prices_fresh":scope_spot_prices_fresh,
              "local_payer_pubkey":payer_pubkey,"local_payer_balance_lamports":local_payer.get("lamports"),
              "kamino_program":KLEND,"kamino_program_executable":True,"programdata":programdata,
              "programdata_owner":pd.get("owner"),"programdata_length":len(base64.b64decode(pd["data"][0])),
              "scope_program":scope_program_info,"farms_program":farms_program_info,"stake_pool_program":stake_pool_program_info_local,
              "cloned_accounts":verified,"normalized_cache_accounts":overrides,
              "donation_context":donation_context,"donation_probe":donation_result,
              "withdraw_authz_probe":withdraw_authz_result,"liquidation_sim_probe":liquidation_sim_result,"withdraw_reserve_accounts":withdraw_pda_info,"repay_reserve_accounts":repay_pda_info,
              "oracle_price_shocks":{"splstake_entry_213_bps":a.splstake_shock_bps,"sol_usd_entry_3_bps":a.sol_usd_shock_bps},
              "mainnet_transaction_submitted":False,"local_fork_refresh_transaction_submitted":bool(probe_result),"refresh_probe":probe_result,
              "methodology":"Cloned the deployed Kamino, Scope and (when requested) SPL Stake Pool programs and current dSOL/SOL market/oracle state into a local validator. Only non-economic cache metadata was normalized for the local clock. Any donation, Stake Pool balance update, Scope price refresh and Kamino refresh in this run were executed only on the local fork; no Mainnet transaction was submitted."}
            Path(a.out).write_text(json.dumps(result,indent=2))
            print(json.dumps(result,indent=2))
            return 0
        except Exception as e:
            final_error=str(e)
            failure_record={"source_rpc":source,"error":final_error}
            try:
                log.flush()
                failure_record["validator_log_tail"]=log_path.read_text(errors="replace")[-16000:]
            except Exception as log_error:
                failure_record["validator_log_error"]=str(log_error)
            failure_record["farms_program_owner"]=farms_program_owner
            failure_record["withdraw_pda_info"]=withdraw_pda_info
            records.append(failure_record)
        finally:
            if proc and proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=15)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)
            log.close()
    result={"status":"failed","attempts":records,"transaction_submitted":False}
    Path(a.out).write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    return 2

if __name__=="__main__": raise SystemExit(main())
