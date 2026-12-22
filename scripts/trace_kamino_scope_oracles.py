#!/usr/bin/env python3
"""Decode live Kamino Reserve -> Scope OraclePrices -> OracleMappings dependency chains.

Read-only Solana RPC. No transactions are created or submitted. Layout offsets are
pinned to the public Kamino klend-interface and Scope source references in output.
"""
from __future__ import annotations
import argparse, base64, csv, hashlib, json, sqlite3, struct, time
from collections import defaultdict, Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import requests

KLEND_PROGRAM="KLend2g3cP87fffoy8q1mQqGKjrxjC8boSyAYavgmjD"
SCOPE_PROGRAM="HFn8GnPADiny6XqUoWE8uRPPxb29ikn4yTuPa9MF2fWJ"
RPCS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"]
HEADERS={"User-Agent":"defi-lab-readonly-research/1.0","Content-Type":"application/json"}
MAX_ENTRIES=512
RESERVE_SIZE=8616
RESERVE_SCOPE_CONFIG_OFFSET=5112  # includes the 8-byte Anchor discriminator
ORACLE_PRICES_DATA_OFFSET=40      # discriminator(8) + oracle_mappings Pubkey(32)
ORACLE_PRICES_ENTRY_SIZE=56       # Price(16) + slot(8) + timestamp(8) + generic(24)
ORACLE_MAPPINGS_ACCOUNT_SIZE=29704
MAPPING_PRICE_INFO_OFFSET=8
MAPPING_PRICE_TYPES_OFFSET=16392
MAPPING_TWAP_SOURCE_OFFSET=16904
MAPPING_TWAP_ENABLED_OFFSET=17928
MAPPING_REF_PRICE_OFFSET=18440
MAPPING_GENERIC_OFFSET=19464

TYPE_NAMES={
  0:"Unused",5:"SplStake",8:"MsolStake",11:"JupiterLpFetch",12:"ScopeTwap1h",
  13:"OrcaWhirlpoolAtoB",14:"OrcaWhirlpoolBtoA",15:"RaydiumAmmV3AtoB",16:"RaydiumAmmV3BtoA",
  18:"MeteoraDlmmAtoB",19:"MeteoraDlmmBtoA",23:"FixedPrice",25:"JitoRestaking",
  26:"Chainlink",27:"DiscountToMaturity",28:"MostRecentOf",29:"PythLazer",30:"RedStone",
  31:"AdrenaLp",32:"Securitize",33:"CappedFloored",34:"ChainlinkRWA",35:"ChainlinkNAV",
  36:"FlashtradeLp",37:"ChainlinkX",38:"ChainlinkExchangeRate",39:"CappedMostRecentOf",
  40:"ScopeTwap8h",41:"ScopeTwap24h",42:"ScopeTwap7d",43:"MultiplicationChain",
  44:"SplBalance",45:"StakedSolBalance",46:"TotalMintSupply",47:"Conditional",
  48:"PythLazerEMA",49:"KlendCTokenExchangeRate",50:"Token2022Multiplier",
  51:"Canary",52:"ExponentTranching",53:"CanaryBreakers"
}
ZERO_KEY=b"\0"*32

def now(): return datetime.now(timezone.utc).isoformat()
def b58(data:bytes)->str:
    alphabet="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n=int.from_bytes(data,"big"); out=""
    while n:
        n,rem=divmod(n,58); out=alphabet[rem]+out
    pad=len(data)-len(data.lstrip(b"\0"))
    return "1"*pad+(out or ("" if pad else "1"))
def u16(b,o): return struct.unpack_from("<H",b,o)[0]
def u32(b,o): return struct.unpack_from("<I",b,o)[0]
def u64(b,o): return struct.unpack_from("<Q",b,o)[0]
def price_value(b,o):
    value=u64(b,o); exp=u64(b,o+8)
    return value,exp,(Decimal(value)/(Decimal(10)**exp) if exp<80 else None)
def disc(name): return hashlib.sha256(("account:"+name).encode()).digest()[:8]

def get_multiple(s,addresses):
    errors=[]
    for endpoint in RPCS:
        try:
            p={"jsonrpc":"2.0","id":1,"method":"getMultipleAccounts","params":[addresses,{"encoding":"base64","commitment":"finalized"}]}
            r=s.post(endpoint,headers=HEADERS,json=p,timeout=(10,60)); r.raise_for_status()
            b=r.json()
            if b.get("error"): raise ValueError(json.dumps(b["error"]))
            return endpoint,(b.get("result") or {}).get("context",{}).get("slot"),(b.get("result") or {}).get("value") or [],errors
        except Exception as e:
            errors.append({"rpc":endpoint,"error":str(e),"time":now()})
    return None,None,[],errors

def fetch_accounts(s,addresses,failures,batch=80):
    out={}; slot_max=None
    unique=sorted(set(a for a in addresses if a and a!="11111111111111111111111111111111"))
    for i in range(0,len(unique),batch):
        chunk=unique[i:i+batch]
        endpoint,slot,values,errs=get_multiple(s,chunk)
        for e in errs: failures.append({"source":"solana_rpc","error":json.dumps(e)})
        if slot is not None: slot_max=max(slot_max or 0,slot)
        for j,key in enumerate(chunk):
            v=values[j] if j<len(values) else None
            if v and v.get("data"):
                try: raw=base64.b64decode(v["data"][0])
                except Exception: raw=b""
            else: raw=None
            out[key]={"rpc":endpoint,"slot":slot,"owner":v.get("owner") if v else None,
              "executable":v.get("executable") if v else None,"space":v.get("space") if v else None,
              "data":raw,"found":v is not None}
        time.sleep(0.08)
    return out,slot_max

def decode_reserve(raw):
    if not raw or len(raw)!=RESERVE_SIZE+8: raise ValueError(f"Reserve account size mismatch: {len(raw) if raw else 0}")
    if raw[:8]!=disc("Reserve"): raise ValueError("Reserve discriminator mismatch")
    o=RESERVE_SCOPE_CONFIG_OFFSET
    feed=raw[o:o+32]
    pc=list(struct.unpack_from("<4H",raw,o+32))
    tc=list(struct.unpack_from("<4H",raw,o+40))
    token_info_start=o-80
    return {
      "price_feed":b58(feed),"price_chain":pc,"twap_chain":tc,
      "max_twap_divergence_bps":u64(raw,token_info_start+56),
      "max_age_price_seconds":u64(raw,token_info_start+64),
      "max_age_twap_seconds":u64(raw,token_info_start+72),
      "reserve_last_update_slot":u64(raw,16),
      "reserve_last_update_stale":raw[24],"price_status":raw[25],
      "price_loaded":bool(raw[25]&1),"price_age_checked":bool(raw[25]&2),
      "twap_checked":bool(raw[25]&4),"twap_age_checked":bool(raw[25]&8),
      "heuristic_checked":bool(raw[25]&16),"price_usage_allowed":bool(raw[25]&32),
      "borrow_checks_pass":(raw[25]&63)==63,"liquidation_checks_pass":(raw[25]&35)==35,
      "heuristic_lower":u64(raw,token_info_start+32),"heuristic_upper":u64(raw,token_info_start+40),
      "heuristic_exp":u64(raw,token_info_start+48),"block_price_usage":raw[token_info_start+224],
      "reserve_last_update_timestamp":u32(raw,28),
      "reserve_version":u64(raw,8)
    }

def decode_mapping_account(raw):
    if not raw or len(raw)<ORACLE_MAPPINGS_ACCOUNT_SIZE: raise ValueError("OracleMappings account data too short")
    if raw[:8]!=disc("OracleMappings"): raise ValueError("OracleMappings discriminator mismatch")
    return raw

def mapping_entry(raw,idx):
    if idx<0 or idx>=MAX_ENTRIES: raise ValueError("entry index out of range")
    pk=raw[MAPPING_PRICE_INFO_OFFSET+32*idx:MAPPING_PRICE_INFO_OFFSET+32*(idx+1)]
    raw_type=raw[MAPPING_PRICE_TYPES_OFFSET+idx]
    generic=raw[MAPPING_GENERIC_OFFSET+20*idx:MAPPING_GENERIC_OFFSET+20*(idx+1)]
    return {"entry_id":idx,"raw_type":raw_type,"oracle_type":raw_type&0x7f,
      "oracle_type_name":TYPE_NAMES.get(raw_type&0x7f,"Unknown"),
      "frozen":bool(raw_type&0x80),"mapping_identifier":b58(pk),
      "generic_hex":generic.hex(),"twap_source":u16(raw,MAPPING_TWAP_SOURCE_OFFSET+2*idx),
      "twap_enabled":raw[MAPPING_TWAP_ENABLED_OFFSET+idx],
      "ref_price":u16(raw,MAPPING_REF_PRICE_OFFSET+2*idx)}

def price_entry(raw,idx):
    o=ORACLE_PRICES_DATA_OFFSET+ORACLE_PRICES_ENTRY_SIZE*idx
    if len(raw)<o+ORACLE_PRICES_ENTRY_SIZE: raise ValueError("OraclePrices entry out of bounds")
    value,exp,p=price_value(raw,o)
    return {"entry_id":idx,"price_value":value,"price_exp":exp,"price_decimal":str(p) if p is not None else None,
      "last_updated_slot":u64(raw,o+16),"unix_timestamp":u64(raw,o+24),
      "generic_data_hex":raw[o+32:o+56].hex()}

def decode_generic(kind,g):
    if kind=="CappedFloored":
        source=u16(g,0); cap_tag=g[2]; cap=u16(g,3) if cap_tag==1 else None
        floor_tag=g[5]; floor=u16(g,6) if floor_tag==1 else None
        return {"source_entry":source,"cap_entry":cap,"floor_entry":floor,
          "sources_max_age_s":u64(g,8),"cap_option_tag":cap_tag,"floor_option_tag":floor_tag}
    if kind=="MostRecentOf":
        src=list(struct.unpack_from("<4H",g,0))
        return {"source_entries":[x for x in src if x<MAX_ENTRIES],
          "max_divergence_bps":u16(g,8),"sources_max_age_s":u64(g,10)}
    if kind=="CappedMostRecentOf":
        src=list(struct.unpack_from("<4H",g,0))
        return {"source_entries":[x for x in src if x!=65535],
          "max_divergence_bps":u16(g,8),"sources_max_age_s":u64(g,10),"cap_entry":u16(g,18)}
    if kind=="FixedPrice":
        v,e,p=price_value(g,0); return {"fixed_price_value":v,"fixed_price_exp":e,"fixed_price":str(p)}
    if kind=="PythLazer":
        return {"feed_id":u16(g,0),"exponent":g[2],"bid_ask_spread_factor":u32(g,3),
          "ema_enabled":bool(g[7]),"ema_confidence_factor":u32(g,8),"price_confidence_factor":u32(g,12)}
    if kind=="PythLazerEMA":
        return {"source_entry":u16(g,0)}
    return {"generic_raw_hex":g.hex()}

def resolve_tree(idx,mapping_raw,prices_raw,now_ts,seen=None,depth=0):
    if seen is None: seen=set()
    if idx in seen or depth>8: return {"entry_id":idx,"error":"cycle_or_depth_limit"}
    seen=set(seen); seen.add(idx)
    m=mapping_entry(mapping_raw,idx); p=price_entry(prices_raw,idx)
    generic=bytes.fromhex(m["generic_hex"])
    decoded=decode_generic(m["oracle_type_name"],generic)
    kind=m["oracle_type_name"]
    age=max(0,now_ts-p["unix_timestamp"]) if p["unix_timestamp"] else None
    node={**m,**p,"age_seconds":age,"decoded":decoded,"children":[]}
    if kind=="PythLazer":
        gd=bytes.fromhex(p["generic_data_hex"])
        node["pyth_lazer_stored"]={"spot_feed_update_timestamp_us":u64(gd,0),
          "ema_price_value":u64(gd,8),"ema_feed_update_timestamp_us":u64(gd,16)}
    if kind=="Chainlink":
        gd=bytes.fromhex(p["generic_data_hex"])
        node["chainlink_observations_timestamp"]=u64(gd,0)
    child_ids=[]
    if kind=="CappedFloored":
        child_ids=[decoded["source_entry"]]+[x for x in (decoded["cap_entry"],decoded["floor_entry"]) if x is not None]
    elif kind in ("MostRecentOf","CappedMostRecentOf"):
        child_ids=list(decoded["source_entries"])
        if kind=="CappedMostRecentOf": child_ids.append(decoded["cap_entry"])
    elif kind=="PythLazerEMA":
        child_ids=[decoded["source_entry"]]
    elif kind in ("ScopeTwap1h","ScopeTwap8h","ScopeTwap24h","ScopeTwap7d"):
        child_ids=[m["twap_source"]] if m["twap_source"]!=65535 else []
    for child in child_ids:
        try:
            node["children"].append(resolve_tree(child,mapping_raw,prices_raw,now_ts,seen,depth+1))
        except Exception as e:
            node["children"].append({"entry_id":child,"error":str(e)})
    # Recompute composite output from stored current inputs as an offline consistency check.
    if kind=="CappedFloored" and node["children"]:
        by={x["entry_id"]:x for x in node["children"]}
        src=by.get(decoded["source_entry"])
        expected=Decimal(src["price_decimal"]) if src and src.get("price_decimal") else None
        if expected is not None and decoded["cap_entry"] is not None:
            cap=by.get(decoded["cap_entry"])
            if cap and cap.get("price_decimal"): expected=min(expected,Decimal(cap["price_decimal"]))
        if expected is not None and decoded["floor_entry"] is not None:
            floor=by.get(decoded["floor_entry"])
            if floor and floor.get("price_decimal"): expected=max(expected,Decimal(floor["price_decimal"]))
        node["recomputed_price"]=str(expected) if expected is not None else None
        node["recomputed_matches_stored"]=abs(expected-Decimal(p["price_decimal"]))<Decimal("0.000000000001") if expected is not None and p.get("price_decimal") else None
        max_age=decoded["sources_max_age_s"]
        node["source_age_check_pass"]=(max_age>0 and all(x.get("age_seconds") is not None and x["age_seconds"]<=max_age for x in node["children"])) if max_age>0 else None
        node["source_age_check_disabled"]=(max_age==0)
    if kind in ("MostRecentOf","CappedMostRecentOf") and node["children"]:
        sources=[x for x in node["children"] if x["entry_id"] in decoded["source_entries"] and x.get("price_decimal")]
        if sources:
            minp=min(Decimal(x["price_decimal"]) for x in sources)
            maxp=max(Decimal(x["price_decimal"]) for x in sources)
            spread=(maxp-minp)/minp*Decimal(10000) if minp else None
            recent=max(sources,key=lambda x:x["unix_timestamp"])
            node["source_spread_bps"]=str(spread) if spread is not None else None
            node["max_divergence_bps"]=decoded["max_divergence_bps"]
            node["source_divergence_pass"]=spread<=decoded["max_divergence_bps"] if spread is not None else None
            max_age=decoded["sources_max_age_s"]
            age_nodes=sources
            if kind=="CappedMostRecentOf":
                cap_node=next((x for x in node["children"] if x["entry_id"]==decoded["cap_entry"]),None)
                if cap_node: age_nodes=age_nodes+[cap_node]
            node["source_age_check_pass"]=(max_age>0 and all(x.get("age_seconds") is not None and x["age_seconds"]<=max_age for x in age_nodes)) if max_age>0 else None
            node["source_age_check_disabled"]=(max_age==0)
            node["most_recent_source_entry"]=recent["entry_id"]
            node["latest_source_timestamp"]=recent["unix_timestamp"]
            node["composite_refresh_lag_seconds"]=recent["unix_timestamp"]-p["unix_timestamp"]
            expected=Decimal(recent["price_decimal"])
            if kind=="CappedMostRecentOf":
                cap=next((x for x in node["children"] if x["entry_id"]==decoded["cap_entry"]),None)
                if cap and cap.get("price_decimal"): expected=min(expected,Decimal(cap["price_decimal"]))
            node["recomputed_price"]=str(expected)
            node["recomputed_matches_stored"]=abs(expected-Decimal(p["price_decimal"]))<Decimal("0.000000000001") if p.get("price_decimal") else None
    return node

def walk_nodes(node):
    if "oracle_type" not in node: return
    yield node
    for x in node.get("children",[]): yield from walk_nodes(x)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--metadata",default="artifacts/solana/kamino_markets_batch_metadata.json")
    ap.add_argument("--stats",default="artifacts/solana/kamino_reserves_batch_stats.json")
    ap.add_argument("--db",default="database/defi_intelligence.sqlite")
    ap.add_argument("--out-dir",default="artifacts/solana")
    a=ap.parse_args(); started=now(); now_ts=int(datetime.now(timezone.utc).timestamp())
    out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    metadata=json.loads(Path(a.metadata).read_text(encoding="utf-8"))
    stats=json.loads(Path(a.stats).read_text(encoding="utf-8"))
    reserve_to_market={r:m for m,v in metadata.items() for r in (v.get("reserves") or [])}
    s=requests.Session(); failures=[]
    reserve_accounts,slot1=fetch_accounts(s,list(reserve_to_market),failures)
    reserve_cfg={}; price_feeds=set(); source_mints={}
    for reserve,info in reserve_accounts.items():
        try:
            cfg=decode_reserve(info["data"])
            cfg.update({"reserve":reserve,"market":reserve_to_market.get(reserve),"reserve_owner":info["owner"],
              "reserve_slot":info["slot"],"reserve_owner_match":info["owner"]==KLEND_PROGRAM})
            reserve_cfg[reserve]=cfg
            if cfg["price_feed"] not in ("11111111111111111111111111111111",): price_feeds.add(cfg["price_feed"])
        except Exception as e:
            failures.append({"source":"reserve_decode","reserve":reserve,"error":str(e)})
    price_accounts,slot2=fetch_accounts(s,list(price_feeds),failures)
    mappings=set(); price_account_info={}
    for feed,info in price_accounts.items():
        try:
            raw=info["data"]
            if not raw or len(raw)<ORACLE_PRICES_DATA_OFFSET+MAX_ENTRIES*ORACLE_PRICES_ENTRY_SIZE or raw[:8]!=disc("OraclePrices"): raise ValueError("OraclePrices discriminator/size mismatch")
            mapping=b58(raw[8:40])
            price_account_info[feed]={"oracle_mappings":mapping,"owner":info["owner"],"slot":info["slot"],
              "owner_match":info["owner"]==SCOPE_PROGRAM,"raw":raw}
            if mapping!="11111111111111111111111111111111": mappings.add(mapping)
        except Exception as e:
            related=[reserve for reserve,cfg in reserve_cfg.items() if cfg["price_feed"]==feed]
            failures.append({"source":"oracle_prices_decode","feed":feed,"reserves":related,"error":str(e)})
    mapping_accounts,slot3=fetch_accounts(s,list(mappings),failures)
    mapping_raws={}; mapping_meta={}
    for key,info in mapping_accounts.items():
        try:
            raw=decode_mapping_account(info["data"])
            mapping_raws[key]=raw
            mapping_meta[key]={"owner":info["owner"],"owner_match":info["owner"]==SCOPE_PROGRAM,"slot":info["slot"],"space":info["space"]}
        except Exception as e: failures.append({"source":"oracle_mappings_decode","mapping":key,"error":str(e)})
    # Resolve each reserve's price and TWAP chains against the exact on-chain mappings and prices.
    reserve_rows=[]; entry_rows=[]; tree_rows=[]
    for reserve,cfg in reserve_cfg.items():
        feed=cfg["price_feed"]; pa=price_account_info.get(feed)
        if not pa: continue
        mapping_key=pa["oracle_mappings"]; mapping_raw=mapping_raws.get(mapping_key); prices_raw=pa.get("raw")
        if not mapping_raw or not prices_raw: continue
        for chain_kind,ids,max_age in [
            ("price",cfg["price_chain"],cfg["max_age_price_seconds"]),
            ("twap",cfg["twap_chain"],cfg["max_age_twap_seconds"])
        ]:
            valid_ids=[i for i in ids if i!=65535]
            for idx in valid_ids:
                try:
                    tree=resolve_tree(idx,mapping_raw,prices_raw,now_ts)
                    nodes=list(walk_nodes(tree))
                    for n in nodes:
                        entry_rows.append({"reserve":reserve,"market":cfg["market"],"chain_kind":chain_kind,
                          "root_entry":idx,"entry_id":n["entry_id"],"oracle_type":n["oracle_type_name"],
                          "raw_type":n["raw_type"],"frozen":n["frozen"],"mapping_identifier":n["mapping_identifier"],
                          "price":n.get("price_decimal"),"price_exp":n.get("price_exp"),
                          "unix_timestamp":n.get("unix_timestamp"),"age_seconds":n.get("age_seconds"),
                          "reserve_max_age_seconds":max_age,"reserve_age_check_pass":
                            (n.get("age_seconds") is not None and (max_age==0 or n["age_seconds"]<=max_age)) if n["entry_id"]==idx else None,
                          "decoded_json":json.dumps(n.get("decoded"),separators=(",",":")),
                          "composite_check_json":json.dumps({k:v for k,v in n.items() if k.startswith("recomputed") or k in ("source_spread_bps","source_divergence_pass","max_divergence_bps","most_recent_source_entry","source_age_check_pass","source_age_check_disabled")},separators=(",",":"))})
                    tree_rows.append({"reserve":reserve,"market":cfg["market"],"chain_kind":chain_kind,
                      "root_entry":idx,"tree_json":json.dumps(tree,separators=(",",":"))})
                except Exception as e:
                    failures.append({"source":"oracle_tree_decode","reserve":reserve,"chain_kind":chain_kind,"entry":idx,"error":str(e)})
        api=stats.get(reserve,{})
        api_oracle=api.get("oracle") or {}
        api_price_ids=[int(x["priceId"]) for x in (api_oracle.get("priceChain") or []) if x.get("priceId") is not None]
        api_twap_ids=[int(x["priceId"]) for x in (api_oracle.get("twapChain") or []) if x.get("priceId") is not None]
        onchain_price_ids=[x for x in cfg["price_chain"] if x!=65535]
        onchain_twap_ids=[x for x in cfg["twap_chain"] if x!=65535]
        price_chain_trees=[json.loads(t["tree_json"]) for t in tree_rows
          if t["reserve"]==reserve and t["chain_kind"]=="price" and t["root_entry"] in onchain_price_ids]
        twap_chain_trees=[json.loads(t["tree_json"]) for t in tree_rows
          if t["reserve"]==reserve and t["chain_kind"]=="twap" and t["root_entry"] in onchain_twap_ids]
        def compose_scope_chain(nodes):
            values=[Decimal(str(n["price_decimal"])) for n in nodes if n.get("price_decimal") is not None]
            if not values or len(values)!=len(nodes): return None
            result=Decimal(1)
            for value in values: result*=value
            return result
        live_price=compose_scope_chain(price_chain_trees)
        live_twap=compose_scope_chain(twap_chain_trees)
        live_price_age=max((int(n["age_seconds"]) for n in price_chain_trees if n.get("age_seconds") is not None),default=None)
        live_twap_age=max((int(n["age_seconds"]) for n in twap_chain_trees if n.get("age_seconds") is not None),default=None)
        live_div_bps=(abs(live_price-live_twap)/live_price*Decimal(10000)) if live_price and live_twap else None
        exp=cfg["heuristic_exp"]
        lower=Decimal(cfg["heuristic_lower"])/(Decimal(10)**exp) if cfg["heuristic_lower"] else Decimal(0)
        upper=Decimal(cfg["heuristic_upper"])/(Decimal(10)**exp) if cfg["heuristic_upper"] else Decimal(0)
        live_loaded=bool(live_price is not None and live_price>0)
        live_price_age_pass=bool(live_loaded and live_price_age is not None and live_price_age<=cfg["max_age_price_seconds"])
        # Mirror TokenInfo::is_twap_enabled(): max_twap_divergence_bps == 0 disables TWAP validation,
        # even when the Reserve still stores a non-empty TWAP chain.
        twap_validation_enabled=cfg["max_twap_divergence_bps"]>0
        twap_chain_configured=bool(onchain_twap_ids)
        live_twap_age_pass=(not twap_validation_enabled) or bool(live_twap is not None and live_twap_age is not None and live_twap_age<=cfg["max_age_twap_seconds"])
        live_twap_pass=(not twap_validation_enabled) or bool(live_price is not None and live_twap is not None and live_div_bps is not None and live_div_bps<cfg["max_twap_divergence_bps"])
        live_heuristic_pass=bool(live_price is not None and (not lower or live_price>=lower) and (not upper or live_price<=upper))
        live_usage_allowed=cfg["block_price_usage"]==0
        live_borrow_pass=all([live_loaded,live_price_age_pass,live_twap_pass,live_twap_age_pass,live_heuristic_pass,live_usage_allowed])
        live_liquidation_pass=all([live_loaded,live_price_age_pass,live_usage_allowed])
        live_checks={"live_price":str(live_price) if live_price is not None else None,
          "live_twap":str(live_twap) if live_twap is not None else None,
          "live_price_age_seconds":live_price_age,"live_twap_age_seconds":live_twap_age,
          "live_twap_divergence_bps":str(live_div_bps) if live_div_bps is not None else None,
          "twap_chain_configured":twap_chain_configured,"twap_validation_enabled":twap_validation_enabled,
          "live_price_loaded":live_loaded,"live_price_age_pass":live_price_age_pass,
          "live_twap_age_pass":live_twap_age_pass,"live_twap_check_pass":live_twap_pass,
          "live_heuristic_pass":live_heuristic_pass,"live_price_usage_allowed":live_usage_allowed,
          "live_refresh_would_pass_borrow":live_borrow_pass,
          "live_refresh_would_pass_liquidation":live_liquidation_pass,
          "cached_vs_live_status_mismatch":bool((live_borrow_pass and not cfg["borrow_checks_pass"]) or
            (live_liquidation_pass and not cfg["liquidation_checks_pass"]))}
        reserve_rows.append({"reserve":reserve,"market":cfg["market"],"price_feed":feed,"oracle_mappings":mapping_key,
          "reserve_owner_match":cfg["reserve_owner_match"],"scope_prices_owner_match":pa["owner_match"],
          "scope_prices_owner":pa["owner"],"scope_prices_slot":pa["slot"],
          "scope_mappings_owner_match":mapping_meta.get(mapping_key,{}).get("owner_match"),
          "scope_mappings_owner":mapping_meta.get(mapping_key,{}).get("owner"),
          "scope_mappings_slot":mapping_meta.get(mapping_key,{}).get("slot"),
          "price_chain":";".join(str(x) for x in onchain_price_ids),
          "twap_chain":";".join(str(x) for x in onchain_twap_ids),
          "api_price_chain":";".join(str(x) for x in api_price_ids),"api_twap_chain":";".join(str(x) for x in api_twap_ids),
          "api_price_chain_matches_onchain":api_price_ids==onchain_price_ids,
          "api_twap_chain_matches_onchain":api_twap_ids==onchain_twap_ids,
          "max_age_price_seconds":cfg["max_age_price_seconds"],"max_age_twap_seconds":cfg["max_age_twap_seconds"],
          "max_twap_divergence_bps":cfg["max_twap_divergence_bps"],
          "twap_chain_configured":twap_chain_configured,"twap_validation_enabled":twap_validation_enabled,
          "reserve_last_update_slot":cfg["reserve_last_update_slot"],
          "reserve_last_update_timestamp":cfg["reserve_last_update_timestamp"],
          "reserve_version":cfg["reserve_version"],
          "reserve_last_update_stale":cfg["reserve_last_update_stale"],"price_status":cfg["price_status"],
          "price_loaded":cfg["price_loaded"],"price_age_checked":cfg["price_age_checked"],
          "twap_checked":cfg["twap_checked"],"twap_age_checked":cfg["twap_age_checked"],
          "heuristic_checked":cfg["heuristic_checked"],"price_usage_allowed":cfg["price_usage_allowed"],
          "borrow_checks_pass":cfg["borrow_checks_pass"],"liquidation_checks_pass":cfg["liquidation_checks_pass"],
          "heuristic_lower":cfg["heuristic_lower"],"heuristic_upper":cfg["heuristic_upper"],
          "heuristic_exp":cfg["heuristic_exp"],"block_price_usage":cfg["block_price_usage"],
          "api_oracle_status":api.get("oracleStatus"),"api_token_mint":api.get("token"),
          **live_checks,"retrieved_at":now()})
    def write_csv(name,rows):
        if not rows:return
        with (out/name).open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    write_csv("kamino_scope_reserve_traces.csv",reserve_rows)
    write_csv("kamino_scope_entry_details.csv",entry_rows)
    write_csv("kamino_scope_entry_trees.csv",tree_rows)
    status_rows=[{k:x[k] for k in ["reserve","market","reserve_last_update_stale","price_status","price_loaded","price_age_checked","twap_checked","twap_age_checked","heuristic_checked","price_usage_allowed","borrow_checks_pass","liquidation_checks_pass","heuristic_lower","heuristic_upper","heuristic_exp","block_price_usage","twap_chain_configured","twap_validation_enabled","max_twap_divergence_bps"]} for x in reserve_rows]
    write_csv("kamino_scope_reserve_status.csv",status_rows)
    db=Path(a.db); db.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS kamino_scope_reserve_traces(
      reserve TEXT PRIMARY KEY,market TEXT,price_feed TEXT,oracle_mappings TEXT,
      reserve_owner_match INTEGER,scope_prices_owner_match INTEGER,scope_mappings_owner_match INTEGER,
      price_chain TEXT,twap_chain TEXT,api_price_chain TEXT,api_twap_chain TEXT,
      api_price_chain_matches_onchain INTEGER,api_twap_chain_matches_onchain INTEGER,
      max_age_price_seconds INTEGER,max_age_twap_seconds INTEGER,max_twap_divergence_bps INTEGER,
      api_oracle_status TEXT,api_token_mint TEXT,retrieved_at TEXT);
    CREATE TABLE IF NOT EXISTS kamino_scope_account_provenance(
      reserve TEXT PRIMARY KEY,reserve_slot INTEGER,price_feed TEXT,scope_prices_owner TEXT,
      scope_prices_slot INTEGER,oracle_mappings TEXT,scope_mappings_owner TEXT,
      scope_mappings_slot INTEGER,owner_matches INTEGER,retrieved_at TEXT);
    CREATE TABLE IF NOT EXISTS kamino_scope_live_refresh_checks(
      reserve TEXT PRIMARY KEY,market TEXT,last_update_slot INTEGER,last_update_timestamp INTEGER,
      cached_price_status INTEGER,live_price TEXT,live_twap TEXT,live_price_age_seconds INTEGER,
      live_twap_age_seconds INTEGER,live_twap_divergence_bps TEXT,live_price_age_pass INTEGER,
      live_twap_age_pass INTEGER,live_twap_check_pass INTEGER,live_heuristic_pass INTEGER,
      live_price_usage_allowed INTEGER,live_refresh_would_pass_borrow INTEGER,
      live_refresh_would_pass_liquidation INTEGER,cached_vs_live_status_mismatch INTEGER,retrieved_at TEXT);
    CREATE TABLE IF NOT EXISTS kamino_scope_reserve_status(
      reserve TEXT PRIMARY KEY,market TEXT,reserve_last_update_stale INTEGER,price_status INTEGER,
      price_loaded INTEGER,price_age_checked INTEGER,twap_checked INTEGER,twap_age_checked INTEGER,
      heuristic_checked INTEGER,price_usage_allowed INTEGER,borrow_checks_pass INTEGER,liquidation_checks_pass INTEGER,
      heuristic_lower TEXT,heuristic_upper TEXT,heuristic_exp TEXT,block_price_usage INTEGER,retrieved_at TEXT);
    CREATE TABLE IF NOT EXISTS kamino_scope_entry_details(
      reserve TEXT,chain_kind TEXT,root_entry INTEGER,entry_id INTEGER,oracle_type TEXT,raw_type INTEGER,
      frozen INTEGER,mapping_identifier TEXT,price TEXT,price_exp INTEGER,unix_timestamp INTEGER,
      age_seconds INTEGER,reserve_max_age_seconds INTEGER,reserve_age_check_pass INTEGER,
      decoded_json TEXT,composite_check_json TEXT,PRIMARY KEY(reserve,chain_kind,root_entry,entry_id));
    """)
    for x in reserve_rows:
        con.execute("""INSERT INTO kamino_scope_reserve_traces VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(reserve) DO UPDATE SET market=excluded.market,price_feed=excluded.price_feed,
          oracle_mappings=excluded.oracle_mappings,reserve_owner_match=excluded.reserve_owner_match,
          scope_prices_owner_match=excluded.scope_prices_owner_match,scope_mappings_owner_match=excluded.scope_mappings_owner_match,
          price_chain=excluded.price_chain,twap_chain=excluded.twap_chain,api_price_chain=excluded.api_price_chain,
          api_twap_chain=excluded.api_twap_chain,api_price_chain_matches_onchain=excluded.api_price_chain_matches_onchain,
          api_twap_chain_matches_onchain=excluded.api_twap_chain_matches_onchain,max_age_price_seconds=excluded.max_age_price_seconds,
          max_age_twap_seconds=excluded.max_age_twap_seconds,max_twap_divergence_bps=excluded.max_twap_divergence_bps,
          api_oracle_status=excluded.api_oracle_status,api_token_mint=excluded.api_token_mint,retrieved_at=excluded.retrieved_at""",
          tuple(x[k] for k in ["reserve","market","price_feed","oracle_mappings","reserve_owner_match","scope_prices_owner_match",
          "scope_mappings_owner_match","price_chain","twap_chain","api_price_chain","api_twap_chain",
          "api_price_chain_matches_onchain","api_twap_chain_matches_onchain","max_age_price_seconds","max_age_twap_seconds",
          "max_twap_divergence_bps","api_oracle_status","api_token_mint","retrieved_at"]))
    for x in reserve_rows:
        con.execute("""INSERT INTO kamino_scope_account_provenance VALUES(?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(reserve) DO UPDATE SET reserve_slot=excluded.reserve_slot,price_feed=excluded.price_feed,
          scope_prices_owner=excluded.scope_prices_owner,scope_prices_slot=excluded.scope_prices_slot,
          oracle_mappings=excluded.oracle_mappings,scope_mappings_owner=excluded.scope_mappings_owner,
          scope_mappings_slot=excluded.scope_mappings_slot,owner_matches=excluded.owner_matches,retrieved_at=excluded.retrieved_at""",
          (x["reserve"],x.get("reserve_slot"),x["price_feed"],x.get("scope_prices_owner"),x.get("scope_prices_slot"),
           x["oracle_mappings"],x.get("scope_mappings_owner"),x.get("scope_mappings_slot"),
           int(bool(x.get("reserve_owner_match") and x.get("scope_prices_owner_match") and x.get("scope_mappings_owner_match"))),now()))
    for x in reserve_rows:
        con.execute("""INSERT INTO kamino_scope_live_refresh_checks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(reserve) DO UPDATE SET market=excluded.market,last_update_slot=excluded.last_update_slot,
          last_update_timestamp=excluded.last_update_timestamp,cached_price_status=excluded.cached_price_status,
          live_price=excluded.live_price,live_twap=excluded.live_twap,live_price_age_seconds=excluded.live_price_age_seconds,
          live_twap_age_seconds=excluded.live_twap_age_seconds,live_twap_divergence_bps=excluded.live_twap_divergence_bps,
          live_price_age_pass=excluded.live_price_age_pass,live_twap_age_pass=excluded.live_twap_age_pass,
          live_twap_check_pass=excluded.live_twap_check_pass,live_heuristic_pass=excluded.live_heuristic_pass,
          live_price_usage_allowed=excluded.live_price_usage_allowed,
          live_refresh_would_pass_borrow=excluded.live_refresh_would_pass_borrow,
          live_refresh_would_pass_liquidation=excluded.live_refresh_would_pass_liquidation,
          cached_vs_live_status_mismatch=excluded.cached_vs_live_status_mismatch,retrieved_at=excluded.retrieved_at""",
          (x["reserve"],x["market"],x.get("reserve_last_update_slot"),x.get("reserve_last_update_timestamp"),
           x["price_status"],x.get("live_price"),x.get("live_twap"),x.get("live_price_age_seconds"),
           x.get("live_twap_age_seconds"),x.get("live_twap_divergence_bps"),
           int(bool(x.get("live_price_age_pass"))),int(bool(x.get("live_twap_age_pass"))),
           int(bool(x.get("live_twap_check_pass"))),int(bool(x.get("live_heuristic_pass"))),
           int(bool(x.get("live_price_usage_allowed"))),int(bool(x.get("live_refresh_would_pass_borrow"))),
           int(bool(x.get("live_refresh_would_pass_liquidation"))),int(bool(x.get("cached_vs_live_status_mismatch"))),now()))
    for x in status_rows:
        con.execute("""INSERT INTO kamino_scope_reserve_status VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(reserve) DO UPDATE SET market=excluded.market,reserve_last_update_stale=excluded.reserve_last_update_stale,
          price_status=excluded.price_status,price_loaded=excluded.price_loaded,price_age_checked=excluded.price_age_checked,
          twap_checked=excluded.twap_checked,twap_age_checked=excluded.twap_age_checked,heuristic_checked=excluded.heuristic_checked,
          price_usage_allowed=excluded.price_usage_allowed,borrow_checks_pass=excluded.borrow_checks_pass,
          liquidation_checks_pass=excluded.liquidation_checks_pass,heuristic_lower=excluded.heuristic_lower,
          heuristic_upper=excluded.heuristic_upper,heuristic_exp=excluded.heuristic_exp,block_price_usage=excluded.block_price_usage,
          retrieved_at=excluded.retrieved_at""",
          tuple(x[k] for k in ["reserve","market","reserve_last_update_stale","price_status","price_loaded","price_age_checked",
          "twap_checked","twap_age_checked","heuristic_checked","price_usage_allowed","borrow_checks_pass","liquidation_checks_pass",
          "heuristic_lower","heuristic_upper","heuristic_exp","block_price_usage"])+(now(),))
    for x in entry_rows:
        con.execute("""INSERT INTO kamino_scope_entry_details VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(reserve,chain_kind,root_entry,entry_id) DO UPDATE SET oracle_type=excluded.oracle_type,
          raw_type=excluded.raw_type,frozen=excluded.frozen,mapping_identifier=excluded.mapping_identifier,
          price=excluded.price,price_exp=excluded.price_exp,unix_timestamp=excluded.unix_timestamp,
          age_seconds=excluded.age_seconds,reserve_max_age_seconds=excluded.reserve_max_age_seconds,
          reserve_age_check_pass=excluded.reserve_age_check_pass,decoded_json=excluded.decoded_json,
          composite_check_json=excluded.composite_check_json""",
          tuple(x[k] for k in ["reserve","chain_kind","root_entry","entry_id","oracle_type","raw_type","frozen",
          "mapping_identifier","price","price_exp","unix_timestamp","age_seconds","reserve_max_age_seconds",
          "reserve_age_check_pass","decoded_json","composite_check_json"]))
    con.commit(); con.close()
    # Compact market-specific evidence for the stablecoin collateral case in SOL/BTC.
    solbtc="7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF"
    stable_mints={"USDC":"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
      "USDT":"Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
      "PYUSD":"2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo",
      "USDG":"2u1tszSeqZ3qBWF3uNGPFc8TzMk2tdiwknnRMWGWjGWH",
      "USDS":"USDSwr9ApdHk5bvJKMjzff41FfuX8bSxdKcR81vTwcA"}
    stable_rows=[]
    for x in reserve_rows:
        if x["market"]==solbtc and x["api_token_mint"] in stable_mints.values():
            trees=[t for t in tree_rows if t["reserve"]==x["reserve"]]
            stable_rows.append({"token":next(k for k,v in stable_mints.items() if v==x["api_token_mint"]),
              "reserve":x["reserve"],"config":x,"max_ltv":stats.get(x["reserve"],{}).get("maxLTV"),
              "price_status":x["price_status"],"borrow_checks_pass":x["borrow_checks_pass"],
              "liquidation_checks_pass":x["liquidation_checks_pass"],"block_price_usage":x["block_price_usage"],
              "liquidation_ltv":stats.get(x["reserve"],{}).get("liqLTV"),
              "supply_usd":stats.get(x["reserve"],{}).get("totalSupplyUsd"),
              "borrow_usd":stats.get(x["reserve"],{}).get("totalBorrowUsd"),
              "cap_aware_liquidity_usd":stats.get(x["reserve"],{}).get("actualAvailableLiquidityUsd"),
              "oracle_status":stats.get(x["reserve"],{}).get("oracleStatus"),
              "live_refresh_checks":{k:x.get(k) for k in ["reserve_last_update_slot","reserve_last_update_timestamp",
                "live_price","live_twap","live_price_age_seconds","live_twap_age_seconds","live_twap_divergence_bps",
                "live_price_age_pass","live_twap_age_pass","live_twap_check_pass","live_heuristic_pass",
                "live_refresh_would_pass_borrow","live_refresh_would_pass_liquidation","cached_vs_live_status_mismatch"]},
              "trees":[json.loads(t["tree_json"]) for t in trees]})
    completed=now()
    report={"started_at":started,"completed_at":completed,"reserves_with_scope_config":len(reserve_cfg),
      "reserves_with_verified_scope_prices":sum(x["scope_prices_owner_match"] for x in reserve_rows),
      "reserves_with_verified_scope_mappings":sum(x["scope_mappings_owner_match"] for x in reserve_rows),
      "reserve_trace_rows":len(reserve_rows),"entry_detail_rows":len(entry_rows),"entry_tree_rows":len(tree_rows),
      "unique_price_feed_accounts":len(price_feeds),"unique_oracle_mappings_accounts":len(mappings),
      "unique_mapping_identifiers":len({x["mapping_identifier"] for x in entry_rows if x.get("mapping_identifier")}),"frozen_entry_rows":sum(x["frozen"] for x in entry_rows),
      "reserve_age_check_failures":sum(x["reserve_age_check_pass"] is False for x in entry_rows),
      "borrow_checks_pass_reserves":sum(x["borrow_checks_pass"] for x in reserve_rows),
      "liquidation_checks_pass_reserves":sum(x["liquidation_checks_pass"] for x in reserve_rows),
      "live_refresh_would_pass_borrow_reserves":sum(x["live_refresh_would_pass_borrow"] for x in reserve_rows),
      "live_refresh_would_pass_liquidation_reserves":sum(x["live_refresh_would_pass_liquidation"] for x in reserve_rows),
      "cached_vs_live_status_mismatch_reserves":sum(x["cached_vs_live_status_mismatch"] for x in reserve_rows),
      "reserve_stale_count":sum(x["reserve_last_update_stale"]!=0 for x in reserve_rows),
      "price_usage_blocked_count":sum(not x["price_usage_allowed"] for x in reserve_rows),
      "twap_validation_enabled_reserves":sum(x["twap_validation_enabled"] for x in reserve_rows),
      "twap_disabled_with_configured_chain_reserves":sum(x["twap_chain_configured"] and not x["twap_validation_enabled"] for x in reserve_rows),
      "capped_floored_entries":sum(x["oracle_type"]=="CappedFloored" for x in entry_rows),
      "most_recent_of_entries":sum(x["oracle_type"]=="MostRecentOf" for x in entry_rows),
      "capped_most_recent_of_entries":sum(x["oracle_type"]=="CappedMostRecentOf" for x in entry_rows),
      "solbtc_stablecoin_reserve_evidence":stable_rows,"failures":failures,
      "rpc_slots":{"reserve_accounts":slot1,"scope_oracle_prices":slot2,"scope_oracle_mappings":slot3},
      "layout_references":{"klend_reserve_size":RESERVE_SIZE,"reserve_scope_config_offset":RESERVE_SCOPE_CONFIG_OFFSET,
        "scope_program_id":SCOPE_PROGRAM,"klend_program_id":KLEND_PROGRAM,
        "oracle_mappings_size":ORACLE_MAPPINGS_ACCOUNT_SIZE,
        "oracle_mappings_offsets":{"price_info_accounts":MAPPING_PRICE_INFO_OFFSET,"price_types":MAPPING_PRICE_TYPES_OFFSET,
          "twap_source":MAPPING_TWAP_SOURCE_OFFSET,"twap_enabled":MAPPING_TWAP_ENABLED_OFFSET,
          "ref_price":MAPPING_REF_PRICE_OFFSET,"generic":MAPPING_GENERIC_OFFSET}},
      "verification_note":"This decodes live Reserve, Scope OraclePrices and OracleMappings accounts and checks their program ownership. Chainlink mappings store feed IDs (not Solana accounts); Pyth Lazer mappings store feed ID and validation parameters in generic data. A feed identifier is not itself proof of the off-chain source's operation.",
      "time_note":"Price ages are calculated against the local UTC clock at collection time. The account slots and on-chain unix timestamps are retained for independent reproduction.",
      "price_status_note":"Borrow operations require all six price status checks; liquidations require PRICE_LOADED, PRICE_AGE_CHECKED and PRICE_USAGE_ALLOWED only. A TWAP divergence or age failure can therefore block borrowing while leaving the price eligible for liquidation. Important: TokenInfo::is_twap_enabled() is max_twap_divergence_bps > 0; when this value is zero, the program marks TWAP_CHECKED and TWAP_AGE_CHECKED true without evaluating a configured TWAP chain. Therefore price_status=63 does not by itself prove a TWAP comparison was performed. Source: Kamino klend programs/klend/src/utils/prices/checks.rs and state/token_info.rs.",
      "mapping_identifier_note":"Chainlink mapping identifiers are 32-byte Chainlink FeedIDs, not Solana account addresses. Pyth Lazer feed IDs and generic-data parameters are decoded separately. This script does not query mapping_identifier values as accounts.",
      "references":["https://github.com/Kamino-Finance/klend/blob/c325c20b2145bda9ec50cc1192e9f5364eb9c4e7/libs/klend-interface/src/state/reserve.rs","https://github.com/Kamino-Finance/klend/blob/c325c20b2145bda9ec50cc1192e9f5364eb9c4e7/programs/klend/src/utils/prices/scope.rs","https://github.com/Kamino-Finance/klend/blob/c325c20b2145bda9ec50cc1192e9f5364eb9c4e7/programs/klend/src/state/last_update.rs","https://github.com/Kamino-Finance/klend/blob/c325c20b2145bda9ec50cc1192e9f5364eb9c4e7/programs/klend/src/lending_market/lending_operations.rs","https://github.com/Kamino-Finance/scope/blob/c050fb7f807b50bd77d5f40f74f4d15d3f32e519/programs/scope/src/states/oracle_mappings.rs","https://github.com/Kamino-Finance/scope/blob/c050fb7f807b50bd77d5f40f74f4d15d3f32e519/programs/scope/src/oracles/capped_floored.rs","https://github.com/Kamino-Finance/scope/blob/c050fb7f807b50bd77d5f40f74f4d15d3f32e519/programs/scope/src/oracles/most_recent_of.rs"]}
    mismatch_rows=[x for x in reserve_rows if x["cached_vs_live_status_mismatch"]]
    mismatch_payload={
      "snapshot":{"reserve_account_slot":slot1,"scope_prices_slot":slot2,"scope_mappings_slot":slot3},
      "source":"current run's kamino_scope_reserve_traces.csv",
      "method":"Generated from this run's reserve_rows; includes only cached_vs_live_status_mismatch=true.",
      "summary":{
        "mismatches":len(mismatch_rows),
        "storedPriceStatusZero":sum(x["price_status"]==0 for x in mismatch_rows),
        "storedPriceStatus53":sum(x["price_status"]==53 for x in mismatch_rows),
        "storedReserveStaleFlag":sum(x["reserve_last_update_stale"]!=0 for x in mismatch_rows),
        "liveBorrowPass":sum(x["live_refresh_would_pass_borrow"] for x in mismatch_rows),
        "liveBorrowFail":sum(not x["live_refresh_would_pass_borrow"] for x in mismatch_rows),
        "liveLiquidationPass":sum(x["live_refresh_would_pass_liquidation"] for x in mismatch_rows),
        "interpretation":"Cached/live status mismatch is a refresh-state discrepancy, not evidence of an exploitable oracle bypass. The live model is a source/guard evaluation and does not prove a Reserve refresh transaction would succeed or that an attacker can control any source."
      },
      "groups":{
        "by_price_status":{str(v):sum(x["price_status"]==v for x in mismatch_rows) for v in sorted({x["price_status"] for x in mismatch_rows})},
        "by_stale_flag":{str(v):sum(x["reserve_last_update_stale"]==v for x in mismatch_rows) for v in sorted({x["reserve_last_update_stale"] for x in mismatch_rows})},
        "by_live_borrow_result":{"pass":sum(x["live_refresh_would_pass_borrow"] for x in mismatch_rows),"fail":sum(not x["live_refresh_would_pass_borrow"] for x in mismatch_rows)}
      },
      "records":mismatch_rows
    }
    (out/"kamino_scope_cached_live_mismatches_2026-12-20.json").write_text(json.dumps(mismatch_payload,indent=2),encoding="utf-8")
    twap_disabled_rows=[x for x in reserve_rows if x["twap_chain_configured"] and not x["twap_validation_enabled"]]
    twap_disabled_payload={
      "generated_at":completed,"method":"Live Reserve TokenInfo configuration and source-level is_twap_enabled semantics",
      "source_code_reference":"https://github.com/Kamino-Finance/klend/blob/master/programs/klend/src/state/token_info.rs",
      "semantics":"TokenInfo::is_twap_enabled() returns max_twap_divergence_bps > 0. When zero, the program marks TWAP_CHECKED and TWAP_AGE_CHECKED true without evaluating the configured TWAP chain.",
      "summary":{"reserves_with_twap_chain_but_validation_disabled":len(twap_disabled_rows)},
      "records":[{**x,"reserve_metrics":{k:stats.get(x["reserve"],{}).get(k) for k in ["status","totalSupplyUsd","totalBorrowUsd","maxLTV","liqLTV","borrowLimit","depositLimit","actualAvailableLiquidityUsd"]}} for x in twap_disabled_rows]
    }
    (out/"kamino_scope_twap_validation_disabled_with_configured_chain.json").write_text(json.dumps(twap_disabled_payload,indent=2),encoding="utf-8")
    (out/"kamino_scope_oracle_trace_run.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if reserve_rows else 1

if __name__=="__main__": main()
