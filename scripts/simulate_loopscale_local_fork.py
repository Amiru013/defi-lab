#!/usr/bin/env python3
"""Simulate one Loopscale borrow health path on a local Solana test-validator fork only."""
import argparse,base64,json,struct,sys
from pathlib import Path
import requests
from solders.pubkey import Pubkey
from solders.instruction import AccountMeta,Instruction
from solders.message import Message
from solders.transaction import Transaction
from solders.hash import Hash

def rpc(session,url,method,params):
    r=session.post(url,json={"jsonrpc":"2.0","id":1,"method":method,"params":params},timeout=(5,45))
    r.raise_for_status();body=r.json()
    if body.get("error"):raise RuntimeError(str(body["error"]))
    return body.get("result")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--manifest",default="artifacts/loopscale/local_fork/fork_manifest.json")
    ap.add_argument("--local-rpc",default="http://127.0.0.1:8899")
    ap.add_argument("--amount",type=int,default=1000,help="raw USDC units; simulation only")
    ap.add_argument("--expected-apy",type=int,default=20000)
    ap.add_argument("--duration-index",type=int,default=-1,help="-1 tests all five duration indices")
    ap.add_argument("--out",default="artifacts/loopscale/local_fork/borrow_simulation.json")
    a=ap.parse_args()
    if not a.local_rpc.startswith(("http://127.0.0.1","http://localhost")):
        raise SystemExit("Refusing to simulate anywhere except the local test-validator.")
    m=json.loads(Path(a.manifest).read_text())
    p=lambda key:Pubkey.from_string(m["accounts"][key]["address"])
    program=Pubkey.from_string(m["program_id"])
    borrower=p("borrower");protocol_admin=p("protocol_admin")
    loan=p("loan");strategy=p("strategy");market=p("market_information")
    principal_mint=p("principal_mint");borrower_ta=p("borrower_principal_ata")
    strategy_ta=p("strategy_principal_ata");protocol_admin_state=p("protocol_admin_state")
    ata_program=p("associated_token_program");token_program=p("tokenkeg_program")
    system_program=Pubkey.from_string("11111111111111111111111111111111")
    principal_oracle=p("principal_pyth_oracle");collateral_oracle=p("collateral_pyth_oracle")
    metas=[
      AccountMeta(protocol_admin,True,False),
      AccountMeta(borrower,True,True), # fee payer
      AccountMeta(borrower,True,True), # borrower signer
      AccountMeta(loan,False,True),
      AccountMeta(strategy,False,True),
      AccountMeta(market,False,True),
      AccountMeta(principal_mint,False,False),
      AccountMeta(borrower_ta,False,True),
      AccountMeta(strategy_ta,False,True),
      AccountMeta(ata_program,False,False),
      AccountMeta(token_program,False,False),
      AccountMeta(system_program,False,False),
      AccountMeta(protocol_admin_state,False,False),
      # Deployed BorrowPrincipal handler consumes MarketInformation first in remaining accounts.
      AccountMeta(market,False,False),
      AccountMeta(principal_oracle,False,False),
      AccountMeta(collateral_oracle,False,False)
    ]
    # Compare slot-only five-byte guidance and a collateral-first six-byte form.
    # These are schema-shaped variants, not arbitrary byte fuzzing.
    guidance_candidates=[
      ("five_collateral_slots",bytes([m["collateral_asset_index"],0,0,0,0])),
      ("collateral_then_principal_plus_slots",bytes([m["collateral_asset_index"],m["principal_asset_index"],0,0,0,0]))
    ]
    if a.duration_index>=0:
        durations=[a.duration_index]
    else:
        supported=m.get("strategy_details",{}).get("supported_duration_indices_for_collateral_asset") or []
        durations=supported if supported else list(range(5))
    simulations=[]
    session=requests.Session()
    slot=rpc(session,a.local_rpc,"getSlot",[{"commitment":"processed"}])
    bh=rpc(session,a.local_rpc,"getLatestBlockhash",[{"commitment":"processed"}])["value"]["blockhash"]
    # Verify the local upgradeable-loader linkage, not just Program.executable=true.
    program_info=rpc(session,a.local_rpc,"getAccountInfo",[str(program),{"encoding":"base64","commitment":"processed"}])
    expected_programdata=m.get("programdata_accounts",{}).get("loopscale_program")
    program_raw=base64.b64decode(program_info["value"]["data"][0]) if program_info and program_info.get("value") else b""
    linked_programdata=str(Pubkey.from_bytes(program_raw[4:36])) if len(program_raw)>=36 and program_raw[:4]==bytes([2,0,0,0]) else None
    pd_info=rpc(session,a.local_rpc,"getAccountInfo",[expected_programdata,{"encoding":"base64","commitment":"processed"}]) if expected_programdata else None
    pd_raw=base64.b64decode(pd_info["value"]["data"][0]) if pd_info and pd_info.get("value") else b""
    program_deployment={"program_owner":program_info["value"].get("owner") if program_info and program_info.get("value") else None,
      "program_executable":program_info["value"].get("executable") if program_info and program_info.get("value") else None,
      "expected_programdata":expected_programdata,"linked_programdata":linked_programdata,
      "programdata_present":bool(pd_info and pd_info.get("value")),
      "programdata_owner":pd_info["value"].get("owner") if pd_info and pd_info.get("value") else None,
      "programdata_data_length":len(pd_raw),
      "programdata_state":int.from_bytes(pd_raw[:4],"little") if len(pd_raw)>=4 else None,
      "programdata_link_matches":linked_programdata==expected_programdata}
    for guidance_name,guidance in guidance_candidates:
      for duration in durations:
        data=(bytes.fromhex("6a0a26cc8bbc7c32")+struct.pack("<Q",a.amount)+
          struct.pack("<I",len(guidance))+guidance+bytes([duration])+
          struct.pack("<Q",a.expected_apy)+struct.pack("<5I",0,0,0,0,0)+bytes([0]))
        message=Message.new_with_blockhash([Instruction(program,data,metas)],borrower,Hash.from_string(bh))
        tx=Transaction.new_unsigned(message)
        encoded=base64.b64encode(bytes(tx)).decode()
        sim=rpc(session,a.local_rpc,"simulateTransaction",[encoded,{
          "encoding":"base64","sigVerify":False,"replaceRecentBlockhash":True,
          "commitment":"processed","accounts":{"encoding":"base64","addresses":[str(loan),str(market),str(strategy)]}
        }])
        value=sim.get("value",{})
        simulations.append({"guidance_mode":guidance_name,"guidance_bytes":list(guidance),
          "duration_index":duration,"instruction_data_hex":data.hex(),
          "simulation_error":value.get("err"),"logs":value.get("logs",[]),
          "units_consumed":value.get("unitsConsumed"),"return_data":value.get("returnData"),
          "post_simulation_accounts":value.get("accounts"),"simulation_context_slot":sim.get("context",{}).get("slot")})
    report={"scope":"local Solana test-validator fork only; simulateTransaction; never submitted",
      "local_rpc":a.local_rpc,"local_slot_before_simulation":slot,"blockhash":bh,
      "program_id":str(program),"loan":str(loan),"borrower":str(borrower),"strategy":str(strategy),
      "market_information":str(market),"principal_mint":str(principal_mint),
      "principal_oracle":str(principal_oracle),"collateral_oracle":str(collateral_oracle),
      "principal_asset_index":m["principal_asset_index"],"collateral_asset_index":m["collateral_asset_index"],
      "max_age_raw":m["max_age_raw"],"amount_raw":a.amount,"expected_apy_raw":a.expected_apy,
      "guidance_candidates":[{"mode":name,"bytes":list(value)} for name,value in guidance_candidates],
      "strategy_details":m.get("strategy_details"),"program_deployment":program_deployment,
      "instruction_accounts":[{"pubkey":str(x.pubkey),"is_signer":x.is_signer,"is_writable":x.is_writable} for x in metas],
      "simulations":simulations}
    Path(a.out).parent.mkdir(parents=True,exist_ok=True)
    Path(a.out).write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps({"out":a.out,"simulations":[{"duration_index":x["duration_index"],"error":x["simulation_error"],"units_consumed":x["units_consumed"],"log_tail":x["logs"][-8:]} for x in simulations]},indent=2))
    return 0
if __name__=="__main__":sys.exit(main())
