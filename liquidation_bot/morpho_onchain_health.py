#!/usr/bin/env python3
"""Pinned-block, read-only on-chain health and liquidation-sizing verifier for Morpho Blue."""
from __future__ import annotations
import argparse, csv, json, time
from datetime import datetime, timezone
from pathlib import Path
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware

WAD=10**18
ORACLE_SCALE=10**36
VIRTUAL_ASSETS=1
VIRTUAL_SHARES=10**6
LIQUIDATION_CURSOR=3*10**17
MAX_LIF=115*10**16
MORPHO_BY_CHAIN={
  1:"0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb",
  8453:"0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb",
  42161:"0x6c247b1F6182318877311737BaC0844bAa518F5e",
  10:"0xce95AfbB8EA029495c66020883F87aaE8864AF92",
  137:"0x1bF0c2541F820E775182832f06c0B7Fc27A25f67",
}
RPCS={
  1:["https://ethereum-rpc.publicnode.com","https://eth.llamarpc.com"],
  42161:["https://arbitrum-one-rpc.publicnode.com","https://arbitrum.llamarpc.com"],
  8453:["https://base-rpc.publicnode.com","https://base.llamarpc.com"],
  10:["https://optimism-rpc.publicnode.com","https://optimism.llamarpc.com"],
  137:["https://polygon-bor-rpc.publicnode.com","https://polygon.llamarpc.com"],
}
MORPHO_ABI=[
 {"type":"function","name":"market","stateMutability":"view","inputs":[{"name":"id","type":"bytes32"}],"outputs":[{"name":"totalSupplyAssets","type":"uint128"},{"name":"totalSupplyShares","type":"uint128"},{"name":"totalBorrowAssets","type":"uint128"},{"name":"totalBorrowShares","type":"uint128"},{"name":"lastUpdate","type":"uint128"},{"name":"fee","type":"uint128"}]},
 {"type":"function","name":"idToMarketParams","stateMutability":"view","inputs":[{"name":"id","type":"bytes32"}],"outputs":[{"name":"","type":"tuple","components":[{"name":"loanToken","type":"address"},{"name":"collateralToken","type":"address"},{"name":"oracle","type":"address"},{"name":"irm","type":"address"},{"name":"lltv","type":"uint256"}]}]},
 {"type":"function","name":"position","stateMutability":"view","inputs":[{"name":"id","type":"bytes32"},{"name":"user","type":"address"}],"outputs":[{"name":"supplyShares","type":"uint256"},{"name":"borrowShares","type":"uint128"},{"name":"collateral","type":"uint128"}]},
]
ORACLE_ABI=[{"type":"function","name":"price","stateMutability":"view","inputs":[],"outputs":[{"type":"uint256"}]}]
IRM_ABI=[{"type":"function","name":"borrowRateView","stateMutability":"view","inputs":[{"name":"marketParams","type":"tuple","components":[{"name":"loanToken","type":"address"},{"name":"collateralToken","type":"address"},{"name":"oracle","type":"address"},{"name":"irm","type":"address"},{"name":"lltv","type":"uint256"}]},{"name":"market","type":"tuple","components":[{"name":"totalSupplyAssets","type":"uint128"},{"name":"totalSupplyShares","type":"uint128"},{"name":"totalBorrowAssets","type":"uint128"},{"name":"totalBorrowShares","type":"uint128"},{"name":"lastUpdate","type":"uint128"},{"name":"fee","type":"uint128"}]}],"outputs":[{"type":"uint256"}]}]
ERC20_ABI=[
 {"type":"function","name":"decimals","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]},
 {"type":"function","name":"symbol","stateMutability":"view","inputs":[],"outputs":[{"type":"string"}]},
 {"type":"function","name":"balanceOf","stateMutability":"view","inputs":[{"name":"account","type":"address"}],"outputs":[{"type":"uint256"}]},
]

def ceil_div(a:int,b:int)->int:
    if b<=0: raise ValueError("division denominator must be positive")
    return (a+b-1)//b

def mul_div_up(x:int,y:int,z:int)->int:
    return ceil_div(x*y,z)

def w_taylor_compounded(rate:int,elapsed:int)->int:
    first=rate*elapsed
    second=first*first//(2*WAD)
    third=second*first//(3*WAD)
    return first+second+third

def to_assets_down(shares:int,total_assets:int,total_shares:int)->int:
    return shares if total_shares==0 else shares*(total_assets+VIRTUAL_ASSETS)//(total_shares+VIRTUAL_SHARES)

def to_assets_up(shares:int,total_assets:int,total_shares:int)->int:
    return shares if total_shares==0 else mul_div_up(shares,total_assets+VIRTUAL_ASSETS,total_shares+VIRTUAL_SHARES)

def to_shares_up(assets:int,total_assets:int,total_shares:int)->int:
    return assets if total_assets==0 else mul_div_up(assets,total_shares+VIRTUAL_SHARES,total_assets+VIRTUAL_ASSETS)

def liquidation_incentive_factor(lltv:int)->int:
    denominator=WAD-(LIQUIDATION_CURSOR*(WAD-int(lltv))//WAD)
    return min(MAX_LIF,WAD*WAD//denominator)

def calculate_health(borrow_shares:int,collateral:int,market_state:tuple,lltv:int,
                     oracle_price:int,borrow_rate:int,block_timestamp:int)->dict:
    supply_assets,supply_shares,borrow_assets,borrow_total_shares,last_update,fee=map(int,market_state)
    elapsed=max(0,int(block_timestamp)-last_update)
    interest=0
    if elapsed and borrow_assets and borrow_rate:
        interest=borrow_assets*w_taylor_compounded(int(borrow_rate),elapsed)//WAD
    current_supply_assets=supply_assets+interest
    current_borrow_assets=borrow_assets+interest
    current_state=(current_supply_assets,supply_shares,current_borrow_assets,borrow_total_shares,block_timestamp,fee)
    debt=to_assets_up(int(borrow_shares),current_borrow_assets,borrow_total_shares)
    collateral_value=int(collateral)*int(oracle_price)//ORACLE_SCALE
    max_debt=collateral_value*int(lltv)//WAD
    health_wad=max_debt*WAD//debt if debt else None
    market_cash=current_supply_assets-current_borrow_assets
    return {"debt_assets":debt,"collateral_value_loan_assets":collateral_value,
            "max_debt_assets":max_debt,"health_factor_wad":health_wad,
            "interest_accrued_market_assets":interest,"elapsed_seconds":elapsed,
            "current_market_state":current_state,"market_cash_assets":market_cash,
            "is_liquidatable":bool(debt and health_wad is not None and health_wad<WAD)}

def calculate_liquidation_plan(borrow_shares:int,collateral:int,current_state:tuple,
                               lltv:int,oracle_price:int)->dict:
    supply_assets,supply_shares,borrow_assets,borrow_total_shares,last_update,fee=map(int,current_state)
    lif=liquidation_incentive_factor(lltv)
    full_debt=to_assets_down(int(borrow_shares),borrow_assets,borrow_total_shares)
    seize_for_full_debt=(full_debt*lif//WAD)*ORACLE_SCALE//int(oracle_price)
    seized=min(int(collateral),seize_for_full_debt)
    seized_quoted=mul_div_up(seized,int(oracle_price),ORACLE_SCALE)
    repay_quoted=mul_div_up(seized_quoted,WAD,lif)
    repay_shares=to_shares_up(repay_quoted,borrow_assets,borrow_total_shares)
    if repay_shares>int(borrow_shares):
        return {"plan_valid":False,"sizing_error":"repaid shares exceed borrower debt shares"}
    repay_assets=to_assets_up(repay_shares,borrow_assets,borrow_total_shares)
    remaining_user_shares=int(borrow_shares)-repay_shares
    remaining_market_assets=max(0,borrow_assets-repay_assets)
    remaining_market_shares=max(0,borrow_total_shares-repay_shares)
    bad_debt_assets=0
    if seized==int(collateral) and remaining_user_shares:
        bad_debt_assets=min(remaining_market_assets,to_assets_up(remaining_user_shares,remaining_market_assets,remaining_market_shares))
    cash=supply_assets-borrow_assets
    return {"plan_valid":True,"liquidation_incentive_factor_wad":lif,
            "liquidation_incentive_pct":(lif/WAD-1)*100,
            "seized_collateral_assets_raw":seized,
            "seized_collateral_value_loan_assets_raw":seized_quoted,
            "repaid_shares":repay_shares,"repaid_assets_raw":repay_assets,
            "gross_surplus_loan_assets_raw":seized_quoted-repay_assets,
            "remaining_borrow_shares":remaining_user_shares,
            "bad_debt_written_off_assets_raw":bad_debt_assets,
            "market_cash_assets_raw":cash,
            "collateral_fully_seized":seized==int(collateral)}

def connect(chain_id:int):
    errors=[]
    morpho_address=MORPHO_BY_CHAIN.get(chain_id)
    if not morpho_address: raise RuntimeError(f"No documented Morpho Blue deployment configured for chain {chain_id}")
    checksum=Web3.to_checksum_address(morpho_address)
    for url in RPCS.get(chain_id,[]):
        try:
            w3=Web3(Web3.HTTPProvider(url,request_kwargs={"timeout":20}))
            if chain_id==137:
                w3.middleware_onion.inject(ExtraDataToPOAMiddleware,layer=0)
            if w3.is_connected() and int(w3.eth.chain_id)==chain_id:
                code=w3.eth.get_code(checksum)
                if code and len(code)>0: return w3,url,checksum
                errors.append(f"{url}: documented Morpho contract has no code")
            else: errors.append(f"{url}: connection or chain-id mismatch")
        except Exception as exc: errors.append(f"{url}: {exc}")
    raise RuntimeError("No working public RPC: "+" | ".join(errors))

def load_candidates(path:Path):
    with path.open(newline="",encoding="utf-8-sig") as f: return list(csv.DictReader(f))

def load_markets(path:Path):
    with path.open(newline="",encoding="utf-8-sig") as f:
        return {(int(r["chain_id"]),r["market_id"].lower()):r for r in csv.DictReader(f)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--candidates-csv",default="artifacts/liquidation/morpho/morpho_borrower_candidates.csv")
    p.add_argument("--markets-csv",default="artifacts/liquidation/morpho/morpho_blue_markets.csv")
    p.add_argument("--out-dir",default="artifacts/liquidation/morpho")
    p.add_argument("--pause",type=float,default=0.03)
    a=p.parse_args()
    candidates=load_candidates(Path(a.candidates_csv)); markets=load_markets(Path(a.markets_csv))
    out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    by_chain={}
    for c in candidates:
        cid=int(c["chain_id"])
        try: positions=json.loads(c.get("markets_json") or "[]")
        except Exception: positions=[]
        for pos in positions:
            mid=str(pos.get("market_id","")).lower()
            meta=markets.get((cid,mid))
            if meta: by_chain.setdefault(cid,[]).append((c,pos,meta))
    results=[]; failures=[]; pinned={}; token_info_cache={}; flashloan_balance_cache={}
    for cid,items in sorted(by_chain.items()):
        try:
            w3,rpc,morpho_address=connect(cid)
            latest=int(w3.eth.block_number)
            block=max(0,latest-5)
            ts=int(w3.eth.get_block(block)["timestamp"])
            pinned[str(cid)]={"block_number":block,"block_timestamp":ts,"rpc":rpc,"chain_id":cid,"morpho_address":morpho_address}
            morpho=w3.eth.contract(address=morpho_address,abi=MORPHO_ABI)
        except Exception as exc:
            failures.append({"chain_id":cid,"stage":"rpc_connect","error":str(exc)})
            continue
        for candidate,pos,meta in items:
            mid=meta["market_id"]; borrower=candidate["borrower_address"]
            row={"chain_id":cid,"market_id":mid,"borrower_address":borrower,
                 "api_indexed_block":(candidate.get("indexed_blocks") or "").split(";")[0],
                 "verification_block":block,"verification_block_timestamp":ts,
                 "rpc":rpc,"morpho_address":morpho_address,"status":"ERROR"}
            try:
                market_id=bytes.fromhex(mid[2:])
                params=morpho.functions.idToMarketParams(market_id).call(block_identifier=block)
                state=morpho.functions.market(market_id).call(block_identifier=block)
                raw=morpho.functions.position(market_id,Web3.to_checksum_address(borrower)).call(block_identifier=block)
                loan,collateral,oracle,irm,lltv=params
                if int(lltv)!=int(meta["lltv_wad"]) or oracle.lower()!=meta["oracle_address"].lower():
                    raise ValueError("On-chain market parameters do not match discovery inventory")
                borrow_shares=int(raw[1]); collateral_amount=int(raw[2])
                row.update({"onchain_borrow_shares":str(borrow_shares),
                            "onchain_collateral_assets":str(collateral_amount),
                            "api_borrow_assets":str(pos.get("borrow_assets","")),
                            "api_collateral_assets":str(pos.get("collateral_assets","")),
                            "loan_token":loan,"collateral_token":collateral,
                            "oracle_address":oracle,"lltv_wad":str(lltv)})
                for addr in [loan,collateral]:
                    token_key=f"{cid}:{addr.lower()}"
                    if token_key not in token_info_cache:
                        token=w3.eth.contract(address=Web3.to_checksum_address(addr),abi=ERC20_ABI)
                        token_info_cache[token_key]={"symbol":token.functions.symbol().call(block_identifier=block),
                                                     "decimals":int(token.functions.decimals().call(block_identifier=block))}
                loan_info=token_info_cache[f"{cid}:{loan.lower()}"]
                coll_info=token_info_cache[f"{cid}:{collateral.lower()}"]
                loan_key=f"{cid}:{loan.lower()}"
                if loan_key not in flashloan_balance_cache:
                    loan_contract=w3.eth.contract(address=Web3.to_checksum_address(loan),abi=ERC20_ABI)
                    flashloan_balance_cache[loan_key]=int(loan_contract.functions.balanceOf(morpho_address).call(block_identifier=block))
                morpho_flashloan_balance=flashloan_balance_cache[loan_key]
                row.update({"loan_symbol":loan_info["symbol"],"loan_decimals":loan_info["decimals"],
                            "collateral_symbol":coll_info["symbol"],"collateral_decimals":coll_info["decimals"],
                            "morpho_flashloan_balance_raw":str(morpho_flashloan_balance),
                            "morpho_flashloan_balance":morpho_flashloan_balance/10**loan_info["decimals"]})
                if borrow_shares==0:
                    row.update({"status":"NO_DEBT_AT_VERIFICATION_BLOCK","health_factor":"","is_liquidatable":False})
                else:
                    if int(oracle,16)==0: raise ValueError("Zero oracle address")
                    oracle_contract=w3.eth.contract(address=Web3.to_checksum_address(oracle),abi=ORACLE_ABI)
                    price=int(oracle_contract.functions.price().call(block_identifier=block))
                    rate=0
                    if int(irm,16)!=0 and int(state[2])>0:
                        irm_contract=w3.eth.contract(address=Web3.to_checksum_address(irm),abi=IRM_ABI)
                        rate=int(irm_contract.functions.borrowRateView(params,state).call(block_identifier=block))
                    health=calculate_health(borrow_shares,collateral_amount,state,int(lltv),price,rate,ts)
                    row.update({"oracle_price_raw":str(price),"borrow_rate_per_second_wad":str(rate),
                                "debt_assets_raw":str(health["debt_assets"]),
                                "debt_assets":health["debt_assets"]/10**loan_info["decimals"],
                                "collateral_assets":collateral_amount/10**coll_info["decimals"],
                                "collateral_value_loan_assets_raw":str(health["collateral_value_loan_assets"]),
                                "max_debt_assets_raw":str(health["max_debt_assets"]),
                                "health_factor_wad":str(health["health_factor_wad"] or ""),
                                "health_factor":(health["health_factor_wad"]/WAD if health["health_factor_wad"] is not None else ""),
                                "interest_accrued_market_assets_raw":str(health["interest_accrued_market_assets"]),
                                "market_cash_assets_raw":str(health["market_cash_assets"]),
                                "is_liquidatable":health["is_liquidatable"],
                                "status":"ONCHAIN_LIQUIDATABLE" if health["is_liquidatable"] else "ONCHAIN_HEALTHY"})
                    if health["is_liquidatable"]:
                        plan=calculate_liquidation_plan(borrow_shares,collateral_amount,health["current_market_state"],int(lltv),price)
                        for k,v in plan.items(): row[k]=str(v) if isinstance(v,int) else v
                        if plan.get("plan_valid"):
                            row["repaid_assets"]=plan["repaid_assets_raw"]/10**loan_info["decimals"]
                            row["seized_collateral_assets"]=plan["seized_collateral_assets_raw"]/10**coll_info["decimals"]
                            row["gross_surplus_loan_assets"]=plan["gross_surplus_loan_assets_raw"]/10**loan_info["decimals"]
                            row["bad_debt_written_off_assets"]=plan["bad_debt_written_off_assets_raw"]/10**loan_info["decimals"]
                            row["morpho_flashloan_covers_repay"]=morpho_flashloan_balance>=plan["repaid_assets_raw"]
                            row["morpho_flashloan_shortfall_raw"]=max(0,plan["repaid_assets_raw"]-morpho_flashloan_balance)
                row["status"]=row.get("status","ONCHAIN_HEALTHY")
            except Exception as exc:
                row["error"]=str(exc); failures.append({"chain_id":cid,"market_id":mid,"borrower":borrower,"error":str(exc)})
            results.append(row); time.sleep(a.pause)
    fields=sorted({k for r in results for k in r})
    with (out/"morpho_onchain_health.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(results)
    liquidatable=[r for r in results if r.get("status")=="ONCHAIN_LIQUIDATABLE"]
    candidate_count=sum(len(v) for v in by_chain.values())
    verified_count=sum(r.get("status") in {"ONCHAIN_HEALTHY","ONCHAIN_LIQUIDATABLE","NO_DEBT_AT_VERIFICATION_BLOCK"} for r in results)
    report={"checked_at":datetime.now(timezone.utc).isoformat(),"status":"success" if not failures else ("partial" if verified_count else "failed"),
            "mode":"READ_ONLY_PINNED_BLOCK_ONCHAIN_HEALTH_AND_SIZING",
            "candidate_market_positions":candidate_count,
            "verified_positions":verified_count,"processed_rows":len(results),
            "onchain_liquidatable_positions":len(liquidatable),
            "healthy_positions":sum(r.get("status")=="ONCHAIN_HEALTHY" for r in results),
            "no_debt_at_verification_block":sum(r.get("status")=="NO_DEBT_AT_VERIFICATION_BLOCK" for r in results),
            "errors":len(failures),"unverified_positions":max(0,candidate_count-verified_count),
            "pinned_blocks":pinned,"failures":failures,
            "important_limitations":["A below-1 health factor is eligibility screening only; the sizing model reproduces Morpho Blue's current liquidation incentive and rounding, but is not an eth_call simulation of liquidate().",
            "Gross surplus is oracle-valued loan-token amount before gas, flash-loan fees, swap fees, price impact, and collateral liquidity constraints.",
            "Market cash is computed as accrued totalSupplyAssets minus accrued totalBorrowAssets. Public Allocator liquidity is not included.",
            "All on-chain reads for a chain use one pinned block number. The Morpho API candidate snapshot may be from another block; on-chain position() is authoritative for the verification block.",
            "No private keys, signed transactions, or liquidation transactions are used."]}
    (out/"morpho_onchain_health.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if results else 2

if __name__=="__main__": raise SystemExit(main())
