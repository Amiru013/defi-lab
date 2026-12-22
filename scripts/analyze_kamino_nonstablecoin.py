#!/usr/bin/env python3
"""Focused non-stablecoin risk model for Kamino SOL/BTC market dSOL collateral / SOL debt.
Read-only RPC enumeration plus offline stress analysis. No transaction submission.
"""
from __future__ import annotations
import argparse, csv, json, sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_kamino_obligations as base

MARKET = "7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF"
DSOL_RESERVE = "StGKGcLQoTsWzQ1tFY2bWqrdiuBhqdFE4niiAutQxQB"
SOL_RESERVE = "d4A2prbA2whesmvHaL88BH6Ewn5N4bTSU2Ze8P6Bc4Q"
DSOL_MINT = "Dso1bDeDjCQxTrWHqUUi63oBvV7Mdm6WaobLbQ7gnPQ"
SOL_MINT = "So11111111111111111111111111111111111111112"
D = Decimal

def read_csv(path):
    p=Path(path)
    if not p.exists(): return []
    with p.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--market",default=MARKET)
    ap.add_argument("--metadata",default="artifacts/solana/kamino_markets_batch_metadata.json")
    ap.add_argument("--stats",default="artifacts/solana/kamino_reserves_batch_stats.json")
    ap.add_argument("--oracle-traces",default="artifacts/solana/kamino_scope_reserve_traces.csv")
    ap.add_argument("--oracle-trees",default="artifacts/solana/kamino_scope_entry_trees.csv")
    ap.add_argument("--pairs",default="artifacts/solana/kamino_collateral_borrow_pairs_sample.csv")
    ap.add_argument("--out-dir",default="artifacts/solana/nonstable-solbtc")
    ap.add_argument("--shocks",default="0.01,0.02,0.05,0.10,0.20,0.30,0.40,0.50")
    a=ap.parse_args()
    out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    metadata=json.loads(Path(a.metadata).read_text())
    stats=json.loads(Path(a.stats).read_text())
    meta=metadata.get(a.market)
    if not meta: raise SystemExit("Target market absent from refreshed metadata")
    reserves=set(meta.get("reserves") or [])
    if DSOL_RESERVE not in reserves or SOL_RESERVE not in reserves:
        raise SystemExit("Expected dSOL and SOL reserves not both present in target market")
    ds=stats.get(DSOL_RESERVE); ss=stats.get(SOL_RESERVE)
    if not ds or not ss: raise SystemExit("Missing dSOL/SOL reserve stats")
    if ds.get("token") != DSOL_MINT or ss.get("token") != SOL_MINT:
        raise SystemExit("Reserve-to-mint mapping changed; refusing to run against stale assumptions")

    # Use public RPC failover with PublicNode first, then Solana mainnet-beta, then dRPC.
    base.RPCS=["https://solana-rpc.publicnode.com","https://api.mainnet-beta.solana.com","https://solana.drpc.org"]
    failures=[]
    endpoint,slot,accounts=base.get_program_accounts(requests.Session(),a.market,failures)
    if not accounts: raise SystemExit(json.dumps({"error":"No obligation accounts returned","failures":failures}))
    obligations=[]; decode_failures=0; owner_mismatches=0
    raw_layout={"has_debt_byte_nonzero":0,"nonzero_borrow_reserve_slots":0,"nonzero_deposit_reserve_slots":0,
                "has_debt_but_no_borrow_slots":0,"borrow_slots_but_has_debt_zero":0,"samples_with_borrows":[]}
    for item in accounts:
        acc=item.get("account") or {}
        if acc.get("owner") != base.KLEND_PROGRAM:
            owner_mismatches += 1
            continue
        try:
            raw=base.base64.b64decode((acc.get("data") or [])[0])
            flag=raw[2287]
            borrow_keys=[base.b58_encode(raw[1208+i*200:1240+i*200]) for i in range(5)
                         if raw[1208+i*200:1240+i*200] != b"\0"*32]
            deposit_keys=[base.b58_encode(raw[96+i*136:128+i*136]) for i in range(8)
                          if raw[96+i*136:128+i*136] != b"\0"*32]
            if flag: raw_layout["has_debt_byte_nonzero"]+=1
            raw_layout["nonzero_borrow_reserve_slots"]+=len(borrow_keys)
            raw_layout["nonzero_deposit_reserve_slots"]+=len(deposit_keys)
            if flag and not borrow_keys: raw_layout["has_debt_but_no_borrow_slots"]+=1
            if borrow_keys and not flag: raw_layout["borrow_slots_but_has_debt_zero"]+=1
            if borrow_keys and len(raw_layout["samples_with_borrows"])<5:
                raw_layout["samples_with_borrows"].append({"obligation":item.get("pubkey"),"has_debt_byte":flag,
                    "deposit_reserves":deposit_keys,"borrow_reserves":borrow_keys})
            obligations.append(base.parse_obligation(item["pubkey"],acc,a.market))
        except Exception: decode_failures += 1

    # Elevation group 2 has a reserve/debt-specific liquidation LTV.
    group_ltv=None
    for term in ds.get("elevationGroups") or []:
        if int(term.get("elevationGroup") or 0)==2 and term.get("debtReserve")==SOL_RESERVE:
            group_ltv=D(str(term.get("liquidationLtv")))
            break
    if group_ltv is None:
        raise SystemExit("Could not verify dSOL->SOL elevation-group liquidation LTV")
    group_borrow_factor=None
    for pair in read_csv(a.pairs):
        if pair.get("collateral_reserve")!=DSOL_RESERVE: continue
        try: terms=json.loads(pair.get("borrow_reserve_terms_json") or "[]")
        except Exception: terms=[]
        for term in terms:
            if term.get("reserve")==SOL_RESERVE and int(term.get("elevationGroup") or 0)==2:
                if term.get("borrowFactor") is not None:
                    group_borrow_factor=D(str(term["borrowFactor"]))
                    break
        if group_borrow_factor is not None: break
    if group_borrow_factor is None:
        group_borrow_factor=D(str(ss.get("borrowFactor") or "1"))
    group_borrow_factor_source="collateral_borrow_pair_terms" if group_borrow_factor!=D(str(ss.get("borrowFactor") or "1")) else "reserve_stats_fallback_or_same_value"
    dsol_price=D(str(ds.get("totalSupplyUsd") or "0"))/max(D(str(ds.get("totalSupply") or "0")),D("1e-30"))
    sol_price=D(str(ss.get("totalSupplyUsd") or "0"))/max(D(str(ss.get("totalSupply") or "0")),D("1e-30"))
    if dsol_price<=0 or sol_price<=0: raise SystemExit("Invalid reserve-derived spot price")

    shocks=[D(x.strip()) for x in a.shocks.split(",") if x.strip()]
    candidates=[]; pair_position_rows=[]
    diagnostics={"active_debt_obligations":0,"with_dsol_collateral":0,"with_sol_debt":0,"with_both_dsol_collateral_and_sol_debt":0,"fresh_pair_positions":0,"debt_reconciliation_pass":0,"unhealthy_reconciliation_pass":0,"target_unhealthy_positive":0,"rejected_stale_or_slot_age":0,"rejected_debt_reconciliation":0,"rejected_unhealthy_reconciliation":0}
    by_shock={str(x):{"valid_positions":0,"crossing_positions":0,"dsol_collateral_usd":D(0),"sol_debt_usd":D(0),"modeled_deficit_usd":D(0)} for x in shocks}
    for ob in obligations:
        if not ob["has_debt"] or not ob["borrows"]: continue
        diagnostics["active_debt_obligations"]+=1
        dsol_deposits=[x for x in ob["deposits"] if x["reserve"]==DSOL_RESERVE]
        sol_borrows=[x for x in ob["borrows"] if x["reserve"]==SOL_RESERVE]
        if dsol_deposits: diagnostics["with_dsol_collateral"]+=1
        if sol_borrows: diagnostics["with_sol_debt"]+=1
        if not dsol_deposits or not sol_borrows: continue
        diagnostics["with_both_dsol_collateral_and_sol_debt"]+=1
        debt=D(ob["borrow_factor_adjusted_debt_usd"])
        unhealthy=D(ob["unhealthy_borrow_value_usd"])
        calc_debt=sum((D(x["borrow_factor_adjusted_market_value_usd"]) for x in ob["borrows"]),D(0))
        calc_unhealthy=D(0)
        target_unhealthy=D(0)
        position_group=int(ob["elevation_group"])
        position_dsol_ltv=group_ltv if position_group==2 else D(str(ds.get("liqLTV") or "0"))
        position_sol_borrow_factor=group_borrow_factor if position_group==2 else D(str(ss.get("borrowFactor") or "1"))
        for dep in ob["deposits"]:
            reserve_stats=stats.get(dep["reserve"],{})
            ltv=D(str(reserve_stats.get("liqLTV") or "0"))
            if dep["reserve"]==DSOL_RESERVE:
                ltv=position_dsol_ltv
            elif int(ob["elevation_group"])>0:
                matches=[D(str(t.get("liquidationLtv") or "0")) for t in (reserve_stats.get("elevationGroups") or [])
                         if int(t.get("elevationGroup") or 0)==int(ob["elevation_group"])
                         and any(t.get("debtReserve")==b["reserve"] for b in ob["borrows"])]
                if matches: ltv=min(matches)
            contribution=D(dep["market_value_usd"])*ltv
            calc_unhealthy+=contribution
            if dep["reserve"]==DSOL_RESERVE: target_unhealthy+=contribution
        debt_err=abs(calc_debt-debt)/max(debt,D(1))
        unhealthy_err=abs(calc_unhealthy-unhealthy)/max(unhealthy,D(1))
        age=int(slot)-int(ob["last_update_slot"]) if slot is not None else None
        fresh=age is not None and 0<=age<=5000 and ob["last_update_stale"]==0
        if fresh: diagnostics["fresh_pair_positions"]+=1
        else: diagnostics["rejected_stale_or_slot_age"]+=1
        if debt_err<=D("0.01"): diagnostics["debt_reconciliation_pass"]+=1
        else: diagnostics["rejected_debt_reconciliation"]+=1
        if unhealthy_err<=D("0.01"): diagnostics["unhealthy_reconciliation_pass"]+=1
        else: diagnostics["rejected_unhealthy_reconciliation"]+=1
        if target_unhealthy>0: diagnostics["target_unhealthy_positive"]+=1
        valid=fresh and debt_err<=D("0.01") and unhealthy_err<=D("0.01") and target_unhealthy>0
        dsol_value=sum((D(x["market_value_usd"]) for x in dsol_deposits),D(0))
        sol_debt=sum((D(x["borrow_factor_adjusted_market_value_usd"]) for x in sol_borrows),D(0))
        raw_dsol_tokens=sum((D(x["deposited_amount"])/D(10**9) for x in dsol_deposits),D(0))
        dsol_tokens_after_exchange=raw_dsol_tokens*D(str(ds.get("tokensPerCToken") or "1"))
        current_dsol_value=dsol_tokens_after_exchange*dsol_price
        raw_sol_debt_sf=sum((D(x["borrowed_amount_sf"]) for x in sol_borrows),D(0))
        # The _sf amount is retained as a raw U68F60 fraction. Do not turn it into USD
        # until reserve mint decimals and amount-unit semantics are reconciled on a refreshed fork.
        pair_only=(len(ob["deposits"])==len(dsol_deposits) and len(ob["borrows"])==len(sol_borrows))
        current_pair_hf=None
        row={"obligation":ob["obligation"],"elevation_group":ob["elevation_group"],"referrer":ob.get("referrer"),
             "slot_age":age,"health_factor_current":str(unhealthy/debt if debt else D(0)),
             "dsol_collateral_usd":str(dsol_value),"sol_debt_adjusted_usd":str(sol_debt),
             "all_debt_adjusted_usd":str(debt),"dsol_liquidation_value_usd":str(target_unhealthy),
             "debt_reconciliation_error_pct":str(debt_err*100),
             "unhealthy_reconciliation_error_pct":str(unhealthy_err*100),
             "pair_position_valid_for_cached_stress":valid,"pair_only_assets":pair_only,
             "dsol_deposited_amount_raw":str(sum((D(x["deposited_amount"]) for x in dsol_deposits),D(0))),
             "dsol_underlying_tokens_estimate":str(dsol_tokens_after_exchange),
             "dsol_current_value_estimate_usd":str(current_dsol_value),
             "sol_borrowed_amount_sf_fraction":str(raw_sol_debt_sf),
             "sol_current_debt_estimate_usd_including_borrow_factor":None,
             "current_pair_health_factor_estimate":None,
             "amount_unit_status":"not converted to token/USD units; requires refreshed reserve-aware SDK reconciliation",
             "position_dsol_liquidation_ltv":str(position_dsol_ltv),
             "position_sol_borrow_factor":str(position_sol_borrow_factor),
             "deposit_reserves":";".join(x["reserve"] for x in ob["deposits"]),
             "borrow_reserves":";".join(x["reserve"] for x in ob["borrows"])}
        pair_position_rows.append(row.copy())
        if not valid: continue
        for shock in shocks:
            stressed=(unhealthy-target_unhealthy*shock)/debt if debt else D(0)
            deficit=max(D(0),debt-(unhealthy-target_unhealthy*shock))
            agg=by_shock[str(shock)]
            agg["valid_positions"]+=1
            agg["dsol_collateral_usd"]+=dsol_value
            agg["sol_debt_usd"]+=sol_debt
            if stressed<1:
                agg["crossing_positions"]+=1
                agg["modeled_deficit_usd"]+=deficit
            row["hf_after_dsol_shock_"+str(shock)]=str(stressed)
        candidates.append(row)

    trace_rows=[x for x in read_csv(a.oracle_traces) if x.get("reserve")==DSOL_RESERVE]
    trees=[]
    for x in read_csv(a.oracle_trees):
        if x.get("reserve")==DSOL_RESERVE:
            try: trees.append({"chain_kind":x.get("chain_kind"),"root_entry":x.get("root_entry"),"tree":json.loads(x.get("tree_json") or "{}")})
            except Exception: pass
    def compact_reserve(st):
        raw=st.get("raw") or {}
        return {"mint":st.get("token"),"supply_usd":st.get("totalSupplyUsd"),"borrow_usd":st.get("totalBorrowUsd"),
                "raw_liquidity_usd":st.get("liquidityAvailableUsd"),"cap_aware_borrowable_usd":st.get("actualAvailableLiquidityUsd"),
                "max_ltv":st.get("maxLTV"),"liquidation_ltv":st.get("liqLTV"),
                "flash_loan_fee_sf":raw.get("flashLoanFeeSf"),"oracle_status":st.get("oracleStatus"),
                "oracle":st.get("oracle")}
    summary={"started_at":base.now(),"market":a.market,"market_name":meta.get("name"),
      "rpc_endpoint":endpoint,"rpc_slot":slot,"obligation_accounts_returned":len(accounts),
      "decoded_obligations":len(obligations),"decode_failures":decode_failures,"owner_mismatches":owner_mismatches,
      "dsol_reserve":DSOL_RESERVE,"sol_reserve":SOL_RESERVE,"dsol_mint":DSOL_MINT,"sol_mint":SOL_MINT,
      "elevation_group":2,"verified_liquidation_ltv_dsol_to_sol":str(group_ltv),
      "elevation_group_2_sol_borrow_factor":str(group_borrow_factor),
      "elevation_group_2_sol_borrow_factor_source":group_borrow_factor_source,
      "dsol_price_usd_from_reserve_totals":str(dsol_price),"sol_price_usd_from_reserve_totals":str(sol_price),
      "dsol_reserve_state":compact_reserve(ds),"sol_reserve_state":compact_reserve(ss),
      "fresh_reconciled_positions_with_dsol_collateral_and_sol_debt":len(candidates),
      "pair_diagnostics":diagnostics,
      "raw_layout_diagnostics":raw_layout,
      "stress_summary":[{"dsol_price_shock_pct":str(D(k)*100),**{x:str(v) if isinstance(v,D) else v for x,v in val.items()}} for k,val in by_shock.items()],
      "position_rows":candidates,"all_dsol_sol_pair_positions":pair_position_rows,"dsol_oracle_trace_rows":trace_rows,"dsol_oracle_trees":trees,
      "rpc_failures":failures,
      "methodology":"Only obligations with dSOL collateral and SOL debt are enumerated. The cached position values are stale for all matched positions; no current health-factor or liquidation conclusion is drawn from them. _sf fields use U68F60 (2^60) scaling. Borrow amount units are not converted to USD until mint decimals and reserve-aware SDK reconciliation are completed. This is read-only enumeration, not an on-chain liquidation or proof of exploitability."}
    (out/"kamino_dsol_sol_obligation_stress.json").write_text(json.dumps(summary,indent=2))
    with (out/"kamino_dsol_sol_all_pair_positions.csv").open("w",newline="",encoding="utf-8") as f:
        cols=list(pair_position_rows[0].keys()) if pair_position_rows else ["obligation"]
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows(pair_position_rows)
    with (out/"kamino_dsol_sol_positions.csv").open("w",newline="",encoding="utf-8") as f:
        cols=list(candidates[0].keys()) if candidates else ["obligation"]
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows(candidates)
    print(json.dumps({k:v for k,v in summary.items() if k not in ("position_rows","dsol_oracle_trees")},indent=2))
    return 0 if trace_rows else 2

if __name__=="__main__": main()
