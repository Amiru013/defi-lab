#!/usr/bin/env python3
"""Prepare a local-only Solana fork manifest for Loopscale stale-Pyth health-path testing."""
import argparse,json,sys
from pathlib import Path
import requests
from solders.pubkey import Pubkey

LOOPSCALE_PROGRAM="1oopBoJG58DgkUVKkEzKgyG9dvRmpgeEm1AVjoHkF78"
PYTH_RECEIVER="rec5EKMGg6MxZYaMdyBfgwp4d5rB9T1VQH5pJv5LtFJ"
TOKENKEG="TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN2022="TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
ATA_PROGRAM="ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
SYSTEM_PROGRAM="11111111111111111111111111111111"
B58="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
BORROWER="8VoaHhpL1UwaTVo5NzdS1R6MvrFmxFSpDTtvJjMaSd7a"
LOAN="6CFE7Pxb2gJuETY65GYdaADPpaSak3Axow5kWQy6J4WT"
STRATEGY="2ZyJ7uT1dsyxGkYjUTn1gbERuA692CM7ATkcFNGeUA9G"
MARKET="EK6XyzmtAntYZ9jgpPsFSivoLdjMXrT3cpFGQ3UAYrjU"
PROTOCOL_ADMIN="CyNKPfqsSLAejjZtEeNG3pR4SkPhSPHXdGhuNTyudrNs"
PROTOCOL_ADMIN_STATE="HcgXEnEsgvGowVnSjMmrzSewdx9yGvfXixiuMJPhyW2z"
USDC="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
COLLATERAL_MINT="XsDoVfqeBukxuZHWhdvWHBhgEHjGNst4MLodqsJHzoB"
PRINCIPAL_ORACLE="Dpw1EAVrSB1ibxiDQyTAW6Zip3J4Btk2x4SgApQCeFbX"
COLLATERAL_ORACLE="E8WFH8brgP58arcuW2wwsPHiomYrSvrgWTsRLZLAEZUQ"

def rpc(session,urls,method,params):
    errors=[]
    for url in urls:
        try:
            r=session.post(url,json={"jsonrpc":"2.0","id":1,"method":method,"params":params},timeout=(8,35))
            r.raise_for_status();body=r.json()
            if body.get("error"):raise RuntimeError(body["error"])
            return body.get("result"),url,errors
        except Exception as e:errors.append({"url":url,"method":method,"error":str(e)})
    raise RuntimeError(json.dumps(errors))

def b58encode(raw):
    n=int.from_bytes(raw,"big");out=""
    while n:n,rem=divmod(n,58);out=B58[rem]+out
    zeros=len(raw)-len(raw.lstrip(b"\x00"))
    return "1"*zeros+(out or ("" if zeros else "1"))

def ata(owner,mint,token_program):
    pda,_=Pubkey.find_program_address(
      [bytes(Pubkey.from_string(owner)),bytes(Pubkey.from_string(token_program)),bytes(Pubkey.from_string(mint))],
      Pubkey.from_string(ATA_PROGRAM))
    return str(pda)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",default="artifacts/loopscale/local_fork/fork_manifest.json")
    ap.add_argument("--mainnet-rpc",default="https://api.mainnet-beta.solana.com")
    a=ap.parse_args()
    urls=[a.mainnet_rpc,"https://solana-rpc.publicnode.com"]
    session=requests.Session();session.headers.update({"User-Agent":"defi-lab-local-fork-research/1.0"})
    borrower_ta=ata(BORROWER,USDC,TOKENKEG)
    strategy_ta=ata(STRATEGY,USDC,TOKENKEG)
    loan_collateral_ta=ata(LOAN,COLLATERAL_MINT,TOKEN2022)
    addresses={
      "loopscale_program":LOOPSCALE_PROGRAM,"pyth_receiver_program":PYTH_RECEIVER,
      "tokenkeg_program":TOKENKEG,"token2022_program":TOKEN2022,"associated_token_program":ATA_PROGRAM,
      "borrower":BORROWER,"protocol_admin":PROTOCOL_ADMIN,"loan":LOAN,"strategy":STRATEGY,
      "market_information":MARKET,"protocol_admin_state":PROTOCOL_ADMIN_STATE,
      "principal_mint":USDC,"collateral_mint":COLLATERAL_MINT,
      "principal_pyth_oracle":PRINCIPAL_ORACLE,"collateral_pyth_oracle":COLLATERAL_ORACLE,
      "borrower_principal_ata":borrower_ta,"strategy_principal_ata":strategy_ta,
      "loan_collateral_ata":loan_collateral_ta
    }
    account_info={};failures=[];used_rpc=None;strategy_details=None
    market_asset_data=[]
    principal_asset_index=0
    collateral_asset_index=7
    for label,address in addresses.items():
        try:
            value,url,errs=rpc(session,urls,"getAccountInfo",[address,{"encoding":"base64","commitment":"finalized"}])
            used_rpc=url
            account=value.get("value") if value else None
            if errs:failures.extend(errs)
            raw=__import__("base64").b64decode(account["data"][0]) if account and account.get("data") else b""
            account_info[label]={"address":address,"exists":account is not None,
              "owner":account.get("owner") if account else None,"executable":account.get("executable") if account else None,
              "lamports":account.get("lamports") if account else None,"data_length":len(raw)}
            if label=="loan" and raw:
                account_info[label]["raw_data_base64"]=__import__("base64").b64encode(raw).decode()
            if label.endswith("_program") and raw:
                account_info[label]["raw_data_base64"]=__import__("base64").b64encode(raw).decode()
                if len(raw)==36 and raw[:4]==b"\\x02\\x00\\x00\\x00":
                    account_info[label]["programdata_address"]=b58encode(raw[4:36])
            if label=="strategy" and len(raw)>=8460:
                rows=[[int.from_bytes(raw[300+(i*5+j)*8:308+(i*5+j)*8],"little") for j in range(5)] for i in range(200)]
                strategy_details={"version":raw[8],"originations_enabled":bool(raw[106]),
                  "external_yield_source":raw[107],"last_accrued_timestamp":int.from_bytes(raw[132:140],"little"),
                  "liquidity_buffer_raw":str(int.from_bytes(raw[140:148],"little")),
                  "token_balance_raw":str(int.from_bytes(raw[148:156],"little")),
                  "origination_cap_raw":str(int.from_bytes(raw[180:188],"little")),
                  "external_yield_amount_raw":str(int.from_bytes(raw[188:196],"little")),
                  "current_deployed_amount_raw":str(int.from_bytes(raw[196:204],"little")),
                  "outstanding_interest_amount_raw":str(int.from_bytes(raw[204:212],"little")),
                  "active_loan_count":int.from_bytes(raw[260:268],"little"),
                  "market_information":b58encode(raw[268:300]),
                  "collateral_map_row_for_asset_index_7":list(map(str,rows[7])),
                  "supported_duration_indices_for_asset_7":[j for j,v in enumerate(rows[7]) if v not in (0,18446744073709551615)],
                  "supported_asset_indices_by_duration":{str(j):[i for i in range(200) if rows[i][j] not in (0,18446744073709551615)] for j in range(5)}}
            elif label=="market_information" and len(raw)>=25704:
                # MarketInformation: discriminator + 3 pubkeys, then 200 fixed 128-byte AssetData rows.
                for idx in range(200):
                    off=104+idx*128
                    identifier=b58encode(raw[off:off+32])
                    quote_mint=b58encode(raw[off+32:off+64])
                    oracle=b58encode(raw[off+64:off+96])
                    if identifier!="1"*32 or oracle!="1"*32:
                        market_asset_data.append({"index":idx,"asset_identifier":identifier,
                          "quote_mint":quote_mint,"oracle_account":oracle,
                          "oracle_type":raw[off+96],
                          "max_uncertainty_raw":int.from_bytes(raw[off+97:off+101],"little"),
                          "max_age_raw":int.from_bytes(raw[off+101:off+103],"little"),
                          "decimals":raw[off+103],
                          "ltv_raw":int.from_bytes(raw[off+104:off+108],"little"),
                          "liquidation_threshold_raw":int.from_bytes(raw[off+108:off+112],"little")})
        except Exception as e:
            account_info[label]={"address":address,"exists":False,"error":str(e)}
    programdata_addresses={}
    for label,row in list(account_info.items()):
        programdata=row.get("programdata_address")
        if not programdata: continue
        try:
            value,url,errs=rpc(session,urls,"getAccountInfo",[programdata,{"encoding":"base64","commitment":"finalized"}])
            used_rpc=url
            account=value.get("value") if value else None
            raw_pd=__import__("base64").b64decode(account["data"][0]) if account and account.get("data") else b""
            account_info[label+"_programdata"]={"address":programdata,"exists":account is not None,
              "owner":account.get("owner") if account else None,"executable":account.get("executable") if account else None,
              "lamports":account.get("lamports") if account else None,"data_length":len(raw_pd)}
            if account is not None: programdata_addresses[label]=programdata
            if errs: failures.extend(errs)
        except Exception as e:
            account_info[label+"_programdata"]={"address":programdata,"exists":False,"error":str(e)}
    principal_matches=[x for x in market_asset_data if x["oracle_account"]==PRINCIPAL_ORACLE]
    collateral_matches=[x for x in market_asset_data if x["oracle_account"]==COLLATERAL_ORACLE]
    loan_raw=__import__("base64").b64decode(account_info.get("loan",{}).get("raw_data_base64","") or "")
    loan_asset_indices_in_raw=[
      x["index"] for x in market_asset_data
      if bytes(Pubkey.from_string(x["asset_identifier"])) in loan_raw
    ] if loan_raw else []
    loan_expected_collateral_mint_present=(
      bytes(Pubkey.from_string(COLLATERAL_MINT)) in loan_raw if loan_raw else False)
    loan_borrower_matches=(
      bytes(Pubkey.from_string(BORROWER)) in loan_raw if loan_raw else False)
    if principal_matches: principal_asset_index=principal_matches[0]["index"]
    if collateral_matches: collateral_asset_index=collateral_matches[0]["index"]
    if strategy_details:
        by_duration=strategy_details.get("supported_asset_indices_by_duration",{})
        strategy_details["supported_duration_indices_for_collateral_asset"]=[
          int(d) for d,indices in by_duration.items() if collateral_asset_index in indices]
    clone_accounts=[];clone_upgradeable=[]
    loader_upgradeable="BPFLoaderUpgradeab1e11111111111111111111111"
    for label,row in account_info.items():
        if not row.get("exists"):continue
        address=row["address"]
        if row.get("executable") and row.get("owner")==loader_upgradeable:
            clone_upgradeable.append(address)
        elif row.get("executable") and address in (SYSTEM_PROGRAM,):
            continue
        else:
            clone_accounts.append(address)
    if LOOPSCALE_PROGRAM in clone_upgradeable:clone_upgradeable.remove(LOOPSCALE_PROGRAM)
    clone_upgradeable.insert(0,LOOPSCALE_PROGRAM)
    manifest={"created_at":__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
      "mainnet_commitment":"finalized","mainnet_rpc_used":used_rpc,"scope":"local-only simulation; no mainnet transaction submission",
      "program_id":LOOPSCALE_PROGRAM,"selected_loan":LOAN,"borrower":BORROWER,"strategy":STRATEGY,
      "market_information":MARKET,"principal_mint":USDC,"collateral_mint":COLLATERAL_MINT,
      "principal_oracle":PRINCIPAL_ORACLE,"collateral_oracle":COLLATERAL_ORACLE,
      "principal_asset_index":principal_asset_index,"collateral_slot_index":0,
      "collateral_asset_index":collateral_asset_index,
      "max_age_raw":next((x["max_age_raw"] for x in market_asset_data if x["index"]==collateral_asset_index),900),
      "borrower_principal_ata":borrower_ta,"strategy_principal_ata":strategy_ta,
      "loan_collateral_ata":loan_collateral_ta,"accounts":account_info,
      "market_asset_data":market_asset_data,"strategy_details":strategy_details,
      "clone_accounts":sorted(set(clone_accounts)),"clone_upgradeable_programs":sorted(set(clone_upgradeable)),
      "programdata_accounts":programdata_addresses,
      "failures":failures}
    Path(a.out).parent.mkdir(parents=True,exist_ok=True)
    Path(a.out).write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print(json.dumps({"out":a.out,"accounts_probed":len(account_info),
      "accounts_found":sum(x.get("exists") is True for x in account_info.values()),
      "clone_accounts":len(manifest["clone_accounts"]),
      "clone_upgradeable_programs":manifest["clone_upgradeable_programs"],
      "principal_asset_index":principal_asset_index,"collateral_asset_index":collateral_asset_index,
      "collateral_supported_durations":(strategy_details or {}).get("supported_duration_indices_for_collateral_asset",[]),
      "oracle_asset_matches":{"principal":len(principal_matches),"collateral":len(collateral_matches)},
      "loan_validation":{"expected_collateral_mint_present":loan_expected_collateral_mint_present,
        "borrower_matches":loan_borrower_matches,"asset_identifier_indices_found_in_loan":loan_asset_indices_in_raw},
      "missing":[k for k,v in account_info.items() if not v.get("exists")],
      "mainnet_rpc_used":used_rpc},indent=2))
    return 0 if account_info.get("loopscale_program",{}).get("exists") and account_info.get("loan",{}).get("exists") else 2
if __name__=="__main__":sys.exit(main())
