#!/usr/bin/env python3
"""Read-only Kamino obligation enumeration and stablecoin-floor stress model.

This script uses getProgramAccounts for one specified KLend lending market, decodes
Obligation accounts using the public klend-interface layout, and models only
offline price scenarios. It never submits transactions.
"""
from __future__ import annotations
import argparse, base64, csv, hashlib, json, time, struct, re, sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
import requests

KLEND_PROGRAM="KLend2g3cP87fffoy8q1mQqGKjrxjC8boSyAYavgmjD"
DEFAULT_MARKET="7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF"
RPCS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"]
HEADERS={"User-Agent":"defi-lab-readonly-research/1.0","Content-Type":"application/json"}
OBLIGATION_ACCOUNT_SIZE=3344
OBLIGATION_DISCRIMINATOR=hashlib.sha256(b"account:Obligation").digest()[:8]
FIXED_SCALE=Decimal(2)**60

def now(): return datetime.now(timezone.utc).isoformat()
def b58_decode(s):
    alphabet="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n=0
    for ch in s:
        n=n*58+alphabet.index(ch)
    raw=n.to_bytes((n.bit_length()+7)//8,"big") if n else b""
    pad=len(s)-len(s.lstrip("1"))
    return b"\0"*pad+raw
def b58_encode(data):
    alphabet="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n=int.from_bytes(data,"big"); out=""
    while n:
        n,rem=divmod(n,58); out=alphabet[rem]+out
    pad=len(data)-len(data.lstrip(b"\0"))
    return "1"*pad+(out or ("" if pad else "1"))
def u64(b,o): return struct.unpack_from("<Q",b,o)[0]
def u128(b,o): return int.from_bytes(b[o:o+16],"little")
def sf(v): return Decimal(v)/FIXED_SCALE
def dec(v):
    try: return Decimal(str(v))
    except (InvalidOperation,TypeError): return Decimal(0)
def get_json(s,url,params=None):
    r=s.get(url,params=params,headers={"User-Agent":"defi-lab-readonly-research/1.0"},timeout=(10,45))
    r.raise_for_status(); return r.json()

def get_program_accounts(s,market,failures):
    filters=[{"dataSize":OBLIGATION_ACCOUNT_SIZE},{"memcmp":{"offset":32,"bytes":market}}]
    for endpoint in RPCS:
        for use_size in (True,False):
            cfg={"encoding":"base64","commitment":"finalized","withContext":True,
                 "filters":filters if use_size else [{"memcmp":{"offset":32,"bytes":market}}]}
            try:
                payload={"jsonrpc":"2.0","id":1,"method":"getProgramAccounts","params":[KLEND_PROGRAM,cfg]}
                r=s.post(endpoint,headers=HEADERS,json=payload,timeout=(15,150)); r.raise_for_status()
                body=r.json()
                if body.get("error"): raise ValueError(json.dumps(body["error"]))
                result=body.get("result") or {}
                values=result.get("value") or []
                if values:
                    return endpoint,result.get("context",{}).get("slot"),values
                failures.append({"rpc":endpoint,"filter":"dataSize+memcmp" if use_size else "memcmp-only",
                  "error":"empty result; trying next fallback","time":now()})
            except Exception as e:
                failures.append({"rpc":endpoint,"filter":"dataSize+memcmp" if use_size else "memcmp-only","error":str(e),"time":now()})
    return None,None,[]

def parse_obligation(pubkey,account,market):
    data_field=account.get("data")
    if not data_field: raise ValueError("missing account data")
    raw=base64.b64decode(data_field[0])
    if len(raw)!=OBLIGATION_ACCOUNT_SIZE: raise ValueError(f"obligation size mismatch {len(raw)}")
    if raw[:8]!=OBLIGATION_DISCRIMINATOR: raise ValueError("Obligation discriminator mismatch")
    if b58_encode(raw[32:64])!=market: raise ValueError("lending market memcmp mismatch")
    owner=b58_encode(raw[64:96])
    deposits=[]
    for i in range(8):
        o=96+i*136; reserve=raw[o:o+32]
        if reserve==b"\0"*32: continue
        deposits.append({"slot":i,"reserve":b58_encode(reserve),"deposited_amount":u64(raw,o+32),
          "market_value_usd":str(sf(u128(raw,o+40))),
          "borrowed_amount_against_this_collateral_in_elevation_group":u64(raw,o+56)})
    borrows=[]
    for i in range(5):
        o=1208+i*200; reserve=raw[o:o+32]
        if reserve==b"\0"*32: continue
        borrows.append({"slot":i,"reserve":b58_encode(reserve),
          "last_borrowed_timestamp":u64(raw,o+80),
          "borrowed_amount_sf":str(sf(u128(raw,o+88))),
          "market_value_usd":str(sf(u128(raw,o+104))),
          "borrow_factor_adjusted_market_value_usd":str(sf(u128(raw,o+120))),
          "borrowed_amount_outside_elevation_group":u64(raw,o+136)})
    deposited=sf(u128(raw,1192))
    borrowed_assets=sf(u128(raw,2224))
    debt_adjusted=sf(u128(raw,2208))
    allowed=sf(u128(raw,2240))
    unhealthy=sf(u128(raw,2256))
    hf=unhealthy/debt_adjusted if debt_adjusted else None
    return {"obligation":pubkey,"owner":owner,"lending_market":market,
      "last_update_slot":u64(raw,16),"last_update_stale":raw[24],"price_status":raw[25],
      "elevation_group":raw[2285],"has_debt":bool(raw[2287]),
      "referrer":b58_encode(raw[2288:2320]) if raw[2288:2320]!=b"\0"*32 else None,
      "borrowing_disabled":bool(raw[2320]),
      "deposited_value_usd":str(deposited),"borrowed_assets_market_value_usd":str(borrowed_assets),
      "borrow_factor_adjusted_debt_usd":str(debt_adjusted),"allowed_borrow_value_usd":str(allowed),
      "unhealthy_borrow_value_usd":str(unhealthy),"health_factor":str(hf) if hf is not None else None,
      "is_liquidatable":bool(debt_adjusted>unhealthy and unhealthy>0),
      "deposits":deposits,"borrows":borrows,"raw_size":len(raw)}

def parse_floor(x):
    for p in (x.get("oracle") or {}).get("priceChain") or []:
        if p.get("oracleType")=="CappedFloored" and p.get("nested",{}).get("floor"):
            name=p["nested"]["floor"].get("name","")
            m=re.search(r"([0-9]+(?:\.[0-9]+)?)",name)
            if m: return Decimal(m.group(1)),p.get("name")
    return None,None

def parse_pairs(path):
    out={}
    p=Path(path)
    if not p.exists(): return out
    with p.open(newline="",encoding="utf-8") as f:
        for row in csv.DictReader(f):
            collateral=row.get("collateral_reserve")
            try:
                terms=json.loads(row.get("borrow_reserve_terms_json") or "[]")
            except Exception:
                terms=[]
            for term in terms:
                try:
                    key=(collateral,term.get("reserve"),int(term.get("elevationGroup") or 0))
                    out[key]=Decimal(str(term.get("liquidationLtv") or "0"))
                except Exception: pass
    return out

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--market",default=DEFAULT_MARKET)
    ap.add_argument("--metadata",default="artifacts/solana/kamino_markets_batch_metadata.json")
    ap.add_argument("--stats",default="artifacts/solana/kamino_reserves_batch_stats.json")
    ap.add_argument("--pairs",default="artifacts/solana/kamino_collateral_borrow_pairs_sample.csv")
    ap.add_argument("--db",default="database/defi_intelligence.sqlite")
    ap.add_argument("--out-dir",default="artifacts/solana")
    ap.add_argument("--scenarios",default="0.95,0.90,0.85,0.80,0.70")
    a=ap.parse_args(); started=now(); out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    metadata=json.loads(Path(a.metadata).read_text(encoding="utf-8"))
    stats=json.loads(Path(a.stats).read_text(encoding="utf-8"))
    market_meta=metadata.get(a.market)
    if not market_meta: raise SystemExit(f"Market not found in metadata: {a.market}")
    market_reserves=set(market_meta.get("reserves") or [])
    failures=[]; s=requests.Session()
    endpoint,slot,accounts=get_program_accounts(s,a.market,failures)
    obligations=[]; account_owner_mismatch=0; invalid=0
    for item in accounts:
        pubkey=item.get("pubkey"); account=item.get("account") or {}
        if account.get("owner")!=KLEND_PROGRAM: account_owner_mismatch+=1; continue
        try:
            ob=parse_obligation(pubkey,account,a.market)
            ob["account_owner"]=account.get("owner")
            obligations.append(ob)
        except Exception as e:
            invalid+=1; failures.append({"source":"obligation_decode","obligation":pubkey,"error":str(e)})
    pair_ltv=parse_pairs(a.pairs)
    floor_by_reserve={}; floor_by_mint={}
    for reserve in market_reserves:
        st=stats.get(reserve)
        if not st: continue
        floor,name=parse_floor(st)
        if floor is not None:
            current=Decimal(str(st.get("totalSupplyUsd") or "0"))/max(Decimal(str(st.get("totalSupply") or "0")),Decimal("1e-30"))
            if current<=0:
                current=Decimal(str(st.get("totalBorrowUsd") or "0"))/max(Decimal(str(st.get("totalBorrow") or "0")),Decimal("1e-30"))
            if current<=0: current=Decimal("1")
            floor_by_reserve[reserve]={"floor":floor,"current_price":current,"mint":st.get("token"),
              "oracle_name":name,"liq_ltv":Decimal(str(st.get("liqLTV") or "0")),
              "max_ltv":Decimal(str(st.get("maxLTV") or "0"))}
            floor_by_mint.setdefault(st.get("token"),{"floor":floor,"current_price":current,"reserves":[]})
            floor_by_mint[st.get("token")]["reserves"].append(reserve)
    scenarios=[Decimal(x.strip()) for x in a.scenarios.split(",") if x.strip()]
    positions=[]; scenario_rows=[]; deposit_rows=[]; borrow_rows=[]
    aggregate=defaultdict(lambda:{"current_debt_usd":Decimal(0),"deposit_value_usd":Decimal(0),"positions":0})
    def ltv_for(deposit,ob):
        st=stats.get(deposit["reserve"],{})
        group=int(ob["elevation_group"])
        if group>0:
            # Kamino elevation-group terms are reserve-specific and debt-reserve-specific.
            # Prefer the official reserve-stats mapping; the pair CSV is only a sampled fallback.
            terms=[]
            for term in st.get("elevationGroups") or []:
                if int(term.get("elevationGroup") or 0)!=group:
                    continue
                for borrow in ob["borrows"]:
                    if term.get("debtReserve")==borrow["reserve"]:
                        value=Decimal(str(term.get("liquidationLtv") or "0"))
                        if value>0: terms.append(value)
            if terms: return min(terms)
            candidates=[]
            for borrow in ob["borrows"]:
                k=(deposit["reserve"],borrow["reserve"],group)
                if k in pair_ltv and pair_ltv[k]>0: candidates.append(pair_ltv[k])
            if candidates: return min(candidates)
        # maxLTV=0 disables new borrowing; it does not erase the liquidation
        # threshold for existing positions. Use liqLTV independently.
        return Decimal(str(st.get("liqLTV") or "0"))
    for ob in obligations:
        dep_total=Decimal(ob["deposited_value_usd"]); debt_total=Decimal(ob["borrow_factor_adjusted_debt_usd"])
        unhealthy=Decimal(ob["unhealthy_borrow_value_usd"])
        if not ob["has_debt"] or debt_total<=0: continue
        dep_items=[]; borrow_items=[]
        calc_unhealthy=Decimal(0); calc_debt=Decimal(0); stable_collateral_value=Decimal(0)
        stable_debt_value=Decimal(0)
        for d in ob["deposits"]:
            value=Decimal(d["market_value_usd"]); ltv=ltv_for(d,ob)
            meta=floor_by_reserve.get(d["reserve"])
            if meta and meta["max_ltv"]>0:
                stable_collateral_value+=value
                aggregate[d["reserve"]]["deposit_value_usd"]+=value
                aggregate[d["reserve"]]["positions"]+=1
            calc_unhealthy+=value*ltv
            dep_items.append({**d,"market_value_usd":str(value),"liq_ltv":str(ltv),"floor_asset":bool(meta)})
            deposit_rows.append({"obligation":ob["obligation"],"reserve":d["reserve"],"market_value_usd":str(value),
              "liq_ltv":str(ltv),"floor_asset":bool(meta),"elevation_group":ob["elevation_group"]})
        for b in ob["borrows"]:
            adj=Decimal(b["borrow_factor_adjusted_market_value_usd"])
            calc_debt+=adj
            meta=floor_by_reserve.get(b["reserve"])
            if meta: stable_debt_value+=adj
            borrow_items.append({**b,"borrow_factor_adjusted_market_value_usd":str(adj),"floor_asset":bool(meta)})
            borrow_rows.append({"obligation":ob["obligation"],"reserve":b["reserve"],
              "borrow_factor_adjusted_market_value_usd":str(adj),"floor_asset":bool(meta),
              "elevation_group":ob["elevation_group"]})
        debt_reconcile=abs(calc_debt-debt_total)/max(debt_total,Decimal("1"))
        unhealthy_reconcile=abs(calc_unhealthy-unhealthy)/max(unhealthy,Decimal("1"))
        position={k:v for k,v in ob.items() if k not in ("owner","deposits","borrows")}
        slot_age=int(slot)-int(ob["last_update_slot"]) if slot is not None else None
        fresh_by_slot=(slot_age is not None and 0<=slot_age<=5000 and ob["last_update_stale"]==0)
        model_valid=(debt_reconcile<=Decimal("0.01") and unhealthy_reconcile<=Decimal("0.01") and fresh_by_slot)
        position.update({"last_update_slot_age":slot_age,"fresh_by_slot":fresh_by_slot,
          "scenario_model_valid":model_valid,"stable_collateral_value_usd":str(stable_collateral_value),
          "stable_debt_adjusted_value_usd":str(stable_debt_value),
          "calculated_debt_usd":str(calc_debt),"calculated_unhealthy_value_usd":str(calc_unhealthy),
          "debt_reconciliation_error_pct":str(debt_reconcile*100),
          "unhealthy_reconciliation_error_pct":str(unhealthy_reconcile*100),
          "deposits":dep_items,"borrows":borrow_items})
        positions.append(position)
        for reserve in [d["reserve"] for d in ob["deposits"] if d["reserve"] in floor_by_reserve]:
            aggregate[reserve]["current_debt_usd"]+=debt_total
        # Offline scenarios: protocol price is clamped to the configured floor; true price is the scenario.
        for scenario in scenarios:
            for target_mint,target in list(floor_by_mint.items())+[("ALL_FLOOR_ASSETS",None)]:
                if target is None:
                    affected={r:m for r,m in floor_by_reserve.items()}
                    scenario_name=f"ALL_FLOOR_ASSETS_{scenario}"
                else:
                    affected={r:m for r,m in floor_by_reserve.items() if m["mint"]==target_mint}
                    scenario_name=f"{target_mint}_{scenario}"
                if not affected: continue
                protocol_unhealthy=unhealthy; economic_unhealthy=unhealthy
                protocol_debt=debt_total; economic_debt=debt_total
                affected_collateral=Decimal(0); affected_debt=Decimal(0)
                for d in ob["deposits"]:
                    meta=affected.get(d["reserve"])
                    if not meta: continue
                    value=Decimal(d["market_value_usd"]); ltv=ltv_for(d,ob)
                    if ltv<=0: continue
                    floor_ratio=meta["floor"]/meta["current_price"]
                    true_ratio=scenario/meta["current_price"]
                    protocol_unhealthy += value*ltv*(floor_ratio-1)
                    economic_unhealthy += value*ltv*(true_ratio-1)
                    affected_collateral+=value
                for b in ob["borrows"]:
                    meta=affected.get(b["reserve"])
                    if not meta: continue
                    value=Decimal(b["borrow_factor_adjusted_market_value_usd"])
                    floor_ratio=meta["floor"]/meta["current_price"]
                    true_ratio=scenario/meta["current_price"]
                    protocol_debt += value*(floor_ratio-1)
                    economic_debt += value*(true_ratio-1)
                    affected_debt+=value
                if affected_collateral<=0 and affected_debt<=0:
                    continue
                protocol_hf=protocol_unhealthy/protocol_debt if protocol_debt>0 else None
                economic_hf=economic_unhealthy/economic_debt if economic_debt>0 else None
                missed=bool(model_valid and economic_hf is not None and protocol_hf is not None and economic_hf<1 and protocol_hf>=1) if model_valid else None
                deficit=max(Decimal(0),economic_debt-economic_unhealthy) if model_valid else None
                scenario_rows.append({"obligation":ob["obligation"],"scenario":scenario_name,
                  "scenario_true_price":str(scenario),"affected_collateral_value_usd":str(affected_collateral),
                  "affected_debt_value_usd":str(affected_debt),"protocol_hf_with_floor":str(protocol_hf) if protocol_hf is not None else None,
                  "economic_hf_at_true_price":str(economic_hf) if economic_hf is not None else None,
                  "scenario_model_valid":model_valid,"missed_liquidation_under_floor":missed,
                  "economic_unhealthy_deficit_usd":str(deficit) if deficit is not None else None,
                  "current_hf":ob["health_factor"],"elevation_group":ob["elevation_group"]})
    # API-side aggregate debt exposure by collateral reserve (independent fallback/cross-check).
    api_exposure=[]
    for collateral,meta in floor_by_reserve.items():
        total=Decimal(0); rows=[]
        for debt_reserve in market_reserves:
            st=stats.get(debt_reserve,{})
            price=Decimal(str(st.get("totalBorrowUsd") or "0"))/max(Decimal(str(st.get("totalBorrow") or "0")),Decimal("1e-30"))
            for item in (st.get("borrowCaps") or {}).get("debtAgainstCollateral") or []:
                if item.get("collateralReserve")==collateral and Decimal(str(item.get("currentTotal") or "0"))>0:
                    usd=Decimal(str(item["currentTotal"]))*price; total+=usd
                    rows.append({"debt_reserve":debt_reserve,"debt_mint":st.get("token"),
                      "current_total":item.get("currentTotal"),"estimated_debt_usd":str(usd),
                      "elevation_group":item.get("elevationGroup")})
        api_exposure.append({"collateral_reserve":collateral,"token_mint":meta["mint"],
          "oracle_name":meta["oracle_name"],"estimated_active_debt_usd":str(total),
          "debt_rows":rows})
    def write_csv(name,rows):
        if not rows:return
        normalized=[]
        for row in rows:
            normalized.append({k:(json.dumps(v,separators=(",",":")) if isinstance(v,(dict,list)) else v) for k,v in row.items()})
        with (out/name).open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=list(normalized[0].keys())); w.writeheader(); w.writerows(normalized)
    write_csv("kamino_obligation_positions.csv",positions)
    write_csv("kamino_obligation_deposits.csv",deposit_rows)
    write_csv("kamino_obligation_borrows.csv",borrow_rows)
    write_csv("kamino_stablecoin_depeg_scenarios.csv",scenario_rows)
    write_csv("kamino_floor_collateral_api_exposure.csv",api_exposure)
    db=Path(a.db); con=sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS kamino_obligations(
      obligation TEXT PRIMARY KEY,market TEXT,last_update_slot INTEGER,last_update_stale INTEGER,
      price_status INTEGER,elevation_group INTEGER,has_debt INTEGER,borrowing_disabled INTEGER,
      deposited_value_usd TEXT,borrowed_assets_market_value_usd TEXT,borrow_factor_adjusted_debt_usd TEXT,
      allowed_borrow_value_usd TEXT,unhealthy_borrow_value_usd TEXT,health_factor TEXT,is_liquidatable INTEGER,
      stable_collateral_value_usd TEXT,stable_debt_adjusted_value_usd TEXT,debt_reconciliation_error_pct TEXT,
      unhealthy_reconciliation_error_pct TEXT,retrieved_at TEXT);
    CREATE TABLE IF NOT EXISTS kamino_depeg_scenarios(
      obligation TEXT,scenario TEXT,scenario_true_price TEXT,protocol_hf_with_floor TEXT,
      economic_hf_at_true_price TEXT,missed_liquidation_under_floor INTEGER,
      economic_unhealthy_deficit_usd TEXT,current_hf TEXT,elevation_group INTEGER,retrieved_at TEXT,
      PRIMARY KEY(obligation,scenario));
    """)
    con.execute("DELETE FROM kamino_obligations")
    con.execute("DELETE FROM kamino_depeg_scenarios")
    retrieved=now()
    for x in positions:
        con.execute("""INSERT INTO kamino_obligations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(obligation) DO UPDATE SET last_update_slot=excluded.last_update_slot,last_update_stale=excluded.last_update_stale,
          price_status=excluded.price_status,elevation_group=excluded.elevation_group,has_debt=excluded.has_debt,
          borrowing_disabled=excluded.borrowing_disabled,deposited_value_usd=excluded.deposited_value_usd,
          borrowed_assets_market_value_usd=excluded.borrowed_assets_market_value_usd,
          borrow_factor_adjusted_debt_usd=excluded.borrow_factor_adjusted_debt_usd,
          allowed_borrow_value_usd=excluded.allowed_borrow_value_usd,unhealthy_borrow_value_usd=excluded.unhealthy_borrow_value_usd,
          health_factor=excluded.health_factor,is_liquidatable=excluded.is_liquidatable,
          stable_collateral_value_usd=excluded.stable_collateral_value_usd,stable_debt_adjusted_value_usd=excluded.stable_debt_adjusted_value_usd,
          debt_reconciliation_error_pct=excluded.debt_reconciliation_error_pct,
          unhealthy_reconciliation_error_pct=excluded.unhealthy_reconciliation_error_pct,retrieved_at=excluded.retrieved_at""",
          tuple(x[k] for k in ["obligation","lending_market","last_update_slot","last_update_stale","price_status","elevation_group",
          "has_debt","borrowing_disabled","deposited_value_usd","borrowed_assets_market_value_usd",
          "borrow_factor_adjusted_debt_usd","allowed_borrow_value_usd","unhealthy_borrow_value_usd","health_factor",
          "is_liquidatable","stable_collateral_value_usd","stable_debt_adjusted_value_usd",
          "debt_reconciliation_error_pct","unhealthy_reconciliation_error_pct"])+(retrieved,))
    for x in scenario_rows:
        con.execute("""INSERT INTO kamino_depeg_scenarios VALUES(?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(obligation,scenario) DO UPDATE SET scenario_true_price=excluded.scenario_true_price,
          protocol_hf_with_floor=excluded.protocol_hf_with_floor,economic_hf_at_true_price=excluded.economic_hf_at_true_price,
          missed_liquidation_under_floor=excluded.missed_liquidation_under_floor,
          economic_unhealthy_deficit_usd=excluded.economic_unhealthy_deficit_usd,current_hf=excluded.current_hf,
          elevation_group=excluded.elevation_group,retrieved_at=excluded.retrieved_at""",
          tuple(x[k] for k in ["obligation","scenario","scenario_true_price","protocol_hf_with_floor",
          "economic_hf_at_true_price","missed_liquidation_under_floor","economic_unhealthy_deficit_usd","current_hf","elevation_group"])+(retrieved,))
    con.commit()
    con.execute("VACUUM")
    con.close()
    model_valid_positions=[x for x in positions if x["scenario_model_valid"]]
    active_debt_ids={x["obligation"] for x in positions if x["has_debt"]}
    def exposure_by_reserve(rows, value_key, collateral=False):
        grouped={}
        for row in rows:
            if row["obligation"] not in active_debt_ids:
                continue
            item=grouped.setdefault(row["reserve"], {
                "reserve":row["reserve"],"obligations":set(),"market_value_usd":Decimal(0),
                "weighted_liquidation_value_usd":Decimal(0),"liq_ltv_values":set(),
                "floor_asset":bool(row.get("floor_asset",False)),"elevation_groups":set()
            })
            item["obligations"].add(row["obligation"])
            value=Decimal(str(row.get(value_key) or 0))
            item["market_value_usd"]+=value
            if collateral:
                ltv=Decimal(str(row.get("liq_ltv") or 0))
                item["weighted_liquidation_value_usd"]+=value*ltv
                item["liq_ltv_values"].add(str(ltv))
            if row.get("elevation_group") not in (None,"",0,"0"):
                item["elevation_groups"].add(str(row["elevation_group"]))
        output=[]
        for item in grouped.values():
            output.append({
                "reserve":item["reserve"],"active_debt_obligations":len(item["obligations"]),
                "market_value_usd":str(item["market_value_usd"]),
                "weighted_liquidation_value_usd":str(item["weighted_liquidation_value_usd"]) if collateral else None,
                "liq_ltv_values":sorted(item["liq_ltv_values"]),
                "floor_asset":item["floor_asset"],"elevation_groups":sorted(item["elevation_groups"])
            })
        return sorted(output,key=lambda x:Decimal(x["market_value_usd"]),reverse=True)
    active_debt_collateral_exposure=exposure_by_reserve(deposit_rows,"market_value_usd",True)
    active_debt_borrow_exposure=exposure_by_reserve(borrow_rows,"borrow_factor_adjusted_market_value_usd",False)
    summary={
      "started_at":started,"completed_at":now(),"market":a.market,"market_name":market_meta.get("name"),
      "rpc_endpoint":endpoint,"rpc_slot":slot,"obligation_accounts_returned":len(accounts),
      "decoded_obligations":len(obligations),"active_debt_obligations":len(positions),
      "active_debt_collateral_exposure":active_debt_collateral_exposure,
      "active_debt_borrow_exposure":active_debt_borrow_exposure,
      "account_owner_mismatch":account_owner_mismatch,"decode_failures":invalid,
      "obligations_with_eligible_floor_collateral":sum(Decimal(x["stable_collateral_value_usd"])>0 for x in positions),
      "reconciled_fresh_obligations_with_eligible_floor_collateral":sum(x["scenario_model_valid"] and Decimal(x["stable_collateral_value_usd"])>0 for x in positions),
      "last_update_slot_freshness_threshold":5000,
      "active_debt_obligations_flag_clear":sum(x["last_update_stale"]==0 for x in positions),
      "active_debt_obligations_within_5000_slots":sum(x["fresh_by_slot"] for x in positions),
      "active_debt_obligations_outside_5000_slots_or_flag_stale":sum(not x["fresh_by_slot"] for x in positions),
      "reconciled_recent_active_debt_obligations":sum(x["scenario_model_valid"] for x in positions),
      "current_liquidatable_obligations_total_stored":sum(x["is_liquidatable"] for x in positions),
      "current_liquidatable_obligations_within_5000_slots":sum(x["is_liquidatable"] and x["fresh_by_slot"] for x in positions),
      "current_liquidatable_obligations_reconciled_recent":sum(x["is_liquidatable"] and x["scenario_model_valid"] for x in positions),
      "debt_reconciliation_max_error_pct":str(max((Decimal(x["debt_reconciliation_error_pct"]) for x in model_valid_positions),default=Decimal(0))),
      "unhealthy_reconciliation_max_error_pct":str(max((Decimal(x["unhealthy_reconciliation_error_pct"]) for x in model_valid_positions),default=Decimal(0))),
      "all_positions_debt_reconciliation_max_error_pct_including_stale":str(max((Decimal(x["debt_reconciliation_error_pct"]) for x in positions),default=Decimal(0))),
      "all_positions_unhealthy_reconciliation_max_error_pct_including_stale":str(max((Decimal(x["unhealthy_reconciliation_error_pct"]) for x in positions),default=Decimal(0))),
      "api_floor_collateral_exposure":api_exposure,
      "scenario_summary":[],
      "failures":failures,
      "methodology_note":"The model revalues stored deposit and borrow market values offline. A position is scenario-valid only when debt and unhealthy-value reconciliation are within 1%, the protocol stale flag is clear, and last_update_slot is within 5,000 slots of the getProgramAccounts context slot. This slot-age gate is a conservative research filter, not an on-chain protocol parameter. The protocol-floor path uses the configured CappedFloored floor; the economic path uses the assumed true depeg price. It is a conditional model, not an exploit or proof of realizable bad debt. Stored market values and debt may still require exact current reserve repricing and cumulative-interest accrual for transaction-level health.",
      "layout_reference":"https://github.com/Kamino-Finance/klend/blob/master/libs/klend-interface/src/state/obligation.rs"
    }
    for scenario in sorted(set(x["scenario"] for x in scenario_rows)):
        rows=[x for x in scenario_rows if x["scenario"]==scenario]
        missed_rows=[x for x in rows if x["missed_liquidation_under_floor"] is True]
        missed_rows.sort(key=lambda x:Decimal(x["economic_unhealthy_deficit_usd"] or "0"),reverse=True)
        summary["scenario_summary"].append({"scenario":scenario,"affected_positions":len(rows),
          "valid_positions":sum(x["scenario_model_valid"] for x in rows),
          "invalid_positions":sum(not x["scenario_model_valid"] for x in rows),
          "missed_liquidation_positions":len(missed_rows),
          "gross_unhealthy_deficit_usd":str(sum((Decimal(x["economic_unhealthy_deficit_usd"]) for x in rows if x["economic_unhealthy_deficit_usd"] is not None),Decimal(0))),
          "max_economic_deficit_usd":str(max((Decimal(x["economic_unhealthy_deficit_usd"]) for x in rows if x["economic_unhealthy_deficit_usd"] is not None),default=Decimal(0))),
          "top_missed_positions":[{k:x[k] for k in ["obligation","current_hf","protocol_hf_with_floor","economic_hf_at_true_price","economic_unhealthy_deficit_usd","elevation_group"]} for x in missed_rows[:10]]})
    (out/"kamino_obligations_snapshot.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))
    return 0 if obligations else 1

if __name__=="__main__": main()
