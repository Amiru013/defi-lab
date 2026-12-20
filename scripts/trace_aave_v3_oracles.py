#!/usr/bin/env python3
"""Read-only Aave V3 oracle dependency tracer across supported EVM networks."""
from __future__ import annotations
import argparse, csv, hashlib, json, sqlite3, sys, time
from datetime import datetime, timezone
from pathlib import Path
import requests
from Crypto.Hash import keccak

RPCS={
  1:["https://ethereum-rpc.publicnode.com","https://eth.llamarpc.com","https://eth.drpc.org","https://1rpc.io/eth","https://eth-mainnet.public.blastapi.io"],
  42161:["https://arbitrum-one-rpc.publicnode.com","https://arb1.arbitrum.io/rpc","https://arbitrum.drpc.org","https://1rpc.io/arb"],
  8453:["https://base-rpc.publicnode.com","https://mainnet.base.org","https://base.drpc.org","https://1rpc.io/base"],
  10:["https://optimism-rpc.publicnode.com","https://mainnet.optimism.io","https://optimism.drpc.org","https://1rpc.io/op"],
  56:["https://bsc-rpc.publicnode.com","https://bsc-dataseed.binance.org","https://bsc.drpc.org"],
  137:["https://polygon-bor-rpc.publicnode.com","https://polygon-rpc.com","https://polygon.drpc.org","https://1rpc.io/matic"],
}
HEADERS={"User-Agent":"defi-lab-readonly-research/1.0","Content-Type":"application/json"}
ZERO="0x"+"0"*40

def now(): return datetime.now(timezone.utc).isoformat()
def selector(sig):
    h=keccak.new(digest_bits=256); h.update(sig.encode()); return "0x"+h.hexdigest()[:8]
def word_addr(a): return a.lower().replace("0x","").rjust(64,"0")
def call_data(sig,args=""): return selector(sig)+args
def decode_word(h,i=0): return int(h[2+i*64:2+(i+1)*64],16)
def signed(v): return v-2**256 if v>=2**255 else v
def decode_addr(h,i=0): return "0x"+h[2+i*64+24:2+(i+1)*64].lower()
def decode_string(h):
    if not h or h=="0x": return None
    raw=h[2:]; off=int(raw[:64],16); n=int(raw[off*2:off*2+64],16)
    return bytes.fromhex(raw[off*2+64:off*2+64+n*2]).decode("utf-8","replace")

class RPC:
    def __init__(self,urls):
        self.urls=urls; self.url=None; self.s=requests.Session(); self.n=0; self.failures=[]; self.block_tag="latest"
    def request(self,method,params):
        candidates=([self.url] if self.url else [])+[x for x in self.urls if x!=self.url]
        last=None
        for url in candidates:
            try:
                self.n+=1
                r=self.s.post(url,headers=HEADERS,json={"jsonrpc":"2.0","id":self.n,"method":method,"params":params},timeout=(8,25))
                r.raise_for_status(); b=r.json()
                if b.get("error"): raise RuntimeError(str(b["error"]))
                self.url=url; return b.get("result")
            except Exception as e:
                last=f"{url}: {type(e).__name__}: {e}"
                self.failures.append({"rpc":url,"method":method,"error":last,"time":now()})
        raise RuntimeError(last or method)
    def batch(self,calls):
        if len(calls)>50:
            combined=[]
            for start in range(0,len(calls),50):
                combined.extend(self.batch(calls[start:start+50]))
            return combined
        payload=[]
        for method,params in calls:
            self.n+=1; payload.append({"jsonrpc":"2.0","id":self.n,"method":method,"params":params})
        candidates=([self.url] if self.url else [])+[x for x in self.urls if x!=self.url]
        last=None
        for url in candidates:
            try:
                r=self.s.post(url,headers=HEADERS,json=payload,timeout=(8,40)); r.raise_for_status()
                body=r.json()
                if not isinstance(body,list): raise ValueError("RPC batch response was not a list")
                byid={x.get("id"):x for x in body}
                results=[]
                for x in payload:
                    b=byid.get(x["id"],{})
                    if b.get("error"): results.append({"error":b["error"]})
                    else: results.append({"result":b.get("result")})
                self.url=url; return results
            except Exception as e:
                last=f"{url}: {type(e).__name__}: {e}"
                self.failures.append({"rpc":url,"method":"batch","error":last,"time":now()})
        # Some public RPCs disable JSON-RPC batching; retry calls individually.
        results=[]
        for item in payload:
            try: results.append({"result":self.request(item["method"],item["params"])})
            except Exception as e: results.append({"error":str(e)})
        return results
    def eth_call(self,to,data):
        return self.request("eth_call",[{"to":to,"data":data},self.block_tag])

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--market-csv",default="artifacts/aave/aave_v3_markets.csv")
    ap.add_argument("--reserve-csv",default="artifacts/aave/aave_v3_reserves.csv")
    ap.add_argument("--db",default="database/defi_intelligence.sqlite")
    ap.add_argument("--out-dir",default="artifacts/aave")
    a=ap.parse_args(); started=now()
    out=Path(a.out_dir); out.mkdir(parents=True,exist_ok=True)
    with open(a.market_csv,encoding="utf-8",newline="") as f: markets=list(csv.DictReader(f))
    reserves_by_market={}
    with open(a.reserve_csv,encoding="utf-8",newline="") as f:
        for x in csv.DictReader(f):
            key=(int(x["chain_id"]),x["market_address"].lower())
            reserves_by_market.setdefault(key,{})[x["token_address"].lower()]=x
    market_rows=[]; reserve_rows=[]; underlying_rows=[]; failures=[]; chains={}
    for m in markets:
        cid=int(m["chain_id"]); pool=m["market_address"].lower()
        rpc=RPC(RPCS.get(cid,[])); errors=[]; stamp=now()
        try:
            pool_code=rpc.request("eth_getCode",[pool,"latest"])
            if not pool_code or pool_code=="0x": raise ValueError("Pool has no code")
            block=rpc.request("eth_getBlockByNumber",["latest",False])
            block_num=int(block["number"],16); block_ts=int(block["timestamp"],16)
            rpc.block_tag=hex(block_num)
            provider=decode_addr(rpc.eth_call(pool,call_data("ADDRESSES_PROVIDER()")))
            oracle=decode_addr(rpc.eth_call(provider,call_data("getPriceOracle()")))
            sentinel=decode_addr(rpc.eth_call(provider,call_data("getPriceOracleSentinel()")))
            oracle_code=rpc.request("eth_getCode",[oracle,rpc.block_tag])
            try: fallback=decode_addr(rpc.eth_call(oracle,call_data("getFallbackOracle()")))
            except Exception: fallback=ZERO
            try: base_currency=decode_addr(rpc.eth_call(oracle,call_data("BASE_CURRENCY()")))
            except Exception: base_currency=None
            try: base_unit=decode_word(rpc.eth_call(oracle,call_data("BASE_CURRENCY_UNIT()")))
            except Exception: base_unit=None
            assets=sorted(reserves_by_market.get((cid,pool),{}))
            # Batch source and oracle price reads for every reserve asset.
            calls=[]
            for asset in assets:
                arg=word_addr(asset)
                calls += [("eth_call",[{"to":oracle,"data":call_data("getSourceOfAsset(address)",arg)},rpc.block_tag]),
                          ("eth_call",[{"to":oracle,"data":call_data("getAssetPrice(address)",arg)},rpc.block_tag])]
            vals=rpc.batch(calls) if calls else []
            feeds={}
            for i,asset in enumerate(assets):
                sr=vals[i*2]; pr=vals[i*2+1]
                source=decode_addr(sr["result"]) if sr.get("result") and len(sr["result"])>=66 else ZERO
                price=int(pr["result"],16) if pr.get("result") and len(pr["result"])>=66 else None
                feeds[asset]={"source":source,"price":price,"source_error":sr.get("error"),"price_error":pr.get("error")}
            unique=sorted({x["source"] for x in feeds.values() if x["source"]!=ZERO})
            feed_calls=[]
            for source in unique:
                feed_calls += [
                  ("eth_getCode",[source,rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("decimals()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("description()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("latestAnswer()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("latestRoundData()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("maxPriceDeviation()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("getLatestRoundId()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("version()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("ASSET_TO_USD_AGGREGATOR()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("getPriceCap()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("isCapped()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("ACL_MANAGER()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("RATIO_PROVIDER()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("BASE_TO_USD_AGGREGATOR()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("getRatio()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("getSnapshotRatio()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("getSnapshotTimestamp()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("getMaxYearlyGrowthRatePercent()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("getMaxRatioGrowthPerSecond()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("getMaxRatioGrowthPerSecondScaled()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("MINIMUM_SNAPSHOT_DELAY()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("RATIO_DECIMALS()")},rpc.block_tag]),
                  ("eth_call",[{"to":source,"data":call_data("DECIMALS()")},rpc.block_tag]),
                ]
            fvals=rpc.batch(feed_calls) if feed_calls else []
            for j,source in enumerate(unique):
                chunk=fvals[j*23:j*23+23]
                code=chunk[0].get("result"); dec=chunk[1].get("result"); desc=chunk[2].get("result")
                la=chunk[3].get("result"); rd=chunk[4].get("result")
                maxdev=chunk[5].get("result"); latest_id=chunk[6].get("result"); version=chunk[7].get("result")
                asset_agg=chunk[8].get("result"); price_cap=chunk[9].get("result"); is_capped=chunk[10].get("result")
                acl_manager=chunk[11].get("result"); ratio_provider=chunk[12].get("result"); base_agg=chunk[13].get("result")
                ratio=chunk[14].get("result"); snapshot_ratio=chunk[15].get("result"); snapshot_ts=chunk[16].get("result")
                max_growth=chunk[17].get("result"); max_growth_per_sec=chunk[18].get("result"); max_growth_per_sec_scaled=chunk[19].get("result")
                min_snapshot_delay=chunk[20].get("result"); ratio_decimals=chunk[21].get("result"); adapter_decimals=chunk[22].get("result")
                latest_answer=None
                if la and len(la)>=66:
                    latest_answer=decode_word(la)
                    if latest_answer>=2**255: latest_answer-=2**256
                code_bytes=bytes.fromhex(code[2:]) if code and code!="0x" else b""
                feed={"source":source,"code_present":bool(code_bytes),"code_size_bytes":len(code_bytes),
                      "code_sha256":hashlib.sha256(code_bytes).hexdigest() if code_bytes else None,
                      "decimals":int(dec,16) if dec and len(dec)>=66 else None,
                      "description":decode_string(desc) if desc else None,
                      "latest_answer":latest_answer,"latest_answer_error":chunk[3].get("error"),
                      "max_price_deviation_wad":int(maxdev,16) if maxdev and len(maxdev)>=66 else None,
                      "llamaguard_latest_round_id":int(latest_id,16) if latest_id and len(latest_id)>=66 else None,
                      "aggregator_version":int(version,16) if version and len(version)>=66 else None,
                      "asset_to_usd_aggregator":decode_addr(asset_agg) if asset_agg and len(asset_agg)>=66 else None,
                      "price_cap_raw":(decode_word(price_cap)-2**256 if price_cap and len(price_cap)>=66 and decode_word(price_cap)>=2**255 else decode_word(price_cap)) if price_cap and len(price_cap)>=66 else None,
                      "is_capped":bool(decode_word(is_capped)) if is_capped and len(is_capped)>=66 else None,
                      "acl_manager":decode_addr(acl_manager) if acl_manager and len(acl_manager)>=66 else None,
                      "ratio_provider":decode_addr(ratio_provider) if ratio_provider and len(ratio_provider)>=66 else None,
                      "base_to_usd_aggregator":decode_addr(base_agg) if base_agg and len(base_agg)>=66 else None,
                      "current_ratio":signed(decode_word(ratio)) if ratio and len(ratio)>=66 else None,
                      "snapshot_ratio":decode_word(snapshot_ratio) if snapshot_ratio and len(snapshot_ratio)>=66 else None,
                      "snapshot_timestamp":decode_word(snapshot_ts) if snapshot_ts and len(snapshot_ts)>=66 else None,
                      "max_yearly_growth_percent":decode_word(max_growth) if max_growth and len(max_growth)>=66 else None,
                      "max_ratio_growth_per_second":decode_word(max_growth_per_sec) if max_growth_per_sec and len(max_growth_per_sec)>=66 else None,
                      "max_ratio_growth_per_second_scaled":decode_word(max_growth_per_sec_scaled) if max_growth_per_sec_scaled and len(max_growth_per_sec_scaled)>=66 else None,
                      "minimum_snapshot_delay":decode_word(min_snapshot_delay) if min_snapshot_delay and len(min_snapshot_delay)>=66 else None,
                      "ratio_decimals":decode_word(ratio_decimals) if ratio_decimals and len(ratio_decimals)>=66 else None,
                      "adapter_decimals":decode_word(adapter_decimals) if adapter_decimals and len(adapter_decimals)>=66 else None,
                      "round_id":None,"answer":None,"started_at":None,"updated_at":None,
                      "answered_in_round":None,"round_complete":None,"age_seconds":None,
                      "latest_round_data_error":chunk[4].get("error")}
                snap_ratio_value=feed.get("snapshot_ratio");snap_ts_value=feed.get("snapshot_timestamp")
                growth_scaled_value=feed.get("max_ratio_growth_per_second_scaled")
                growth_per_second_value=feed.get("max_ratio_growth_per_second")
                current_ratio_value=feed.get("current_ratio")
                if snap_ratio_value is not None and snap_ts_value is not None:
                    elapsed=max(0,block_ts-snap_ts_value)
                    growth_rate=None; growth_source=None
                    if growth_scaled_value is not None:
                        scaled_rate=growth_scaled_value//1_000_000
                        if growth_per_second_value is None or scaled_rate==growth_per_second_value:
                            growth_rate=scaled_rate; growth_source="scaled_getter"
                    elif growth_per_second_value is not None:
                        growth_rate=growth_per_second_value; growth_source="per_second_getter"
                    if growth_rate is not None:
                        max_ratio_value=snap_ratio_value+growth_rate*elapsed
                        excess=(current_ratio_value-max_ratio_value) if current_ratio_value is not None else None
                        feed.update({"cap_elapsed_seconds":elapsed,"max_ratio_allowed":max_ratio_value,
                          "cap_growth_source":growth_source,"ratio_excess_raw":excess,
                          "ratio_excess_bps":(excess*10_000//max_ratio_value) if excess is not None and max_ratio_value>0 else None,
                          "cap_state_matches_formula":(bool(excess>0)==feed.get("is_capped")) if excess is not None and feed.get("is_capped") is not None else None})
                if rd and len(rd)>=2+5*64:
                    words=[decode_word(rd,k) for k in range(5)]
                    rid,ans,st,up,air=words
                    if ans >= 2**255: ans-=2**256
                    feed.update({"round_id":rid,"answer":ans,"started_at":st,"updated_at":up,
                      "answered_in_round":air,"round_complete":air>=rid,
                      "age_seconds":max(0,block_ts-up) if up else None})
                feeds_by_source=feed
                for asset in assets:
                    if feeds[asset]["source"]==source: feeds[asset]["feed"]=feeds_by_source
            auth_calls=[]
            for asset in assets:
                source=feeds[asset]["source"]
                if source!=ZERO:
                    auth_calls.append(("eth_call",[{"to":source,"data":call_data("isAuthorizedMarket(address)",word_addr(asset))},rpc.block_tag]))
                else:
                    auth_calls.append(None)
            auth_values=[None]*len(auth_calls)
            auth_indices=[i for i,call in enumerate(auth_calls) if call is not None]
            if auth_indices:
                auth_results=rpc.batch([auth_calls[i] for i in auth_indices])
                for i,result in zip(auth_indices,auth_results): auth_values[i]=result
            for asset_i,asset in enumerate(assets):
                x=reserves_by_market[(cid,pool)][asset]; f=feeds[asset]; feed=f.get("feed") or {}
                source=f["source"]; price=f["price"]
                auth=auth_values[asset_i]
                is_authorized_asset=(bool(int(auth["result"],16)) if auth and auth.get("result") and len(auth["result"])>=66 else None)
                fallback_price=None; fallback_error=None
                if source==ZERO or price is None or price<=0:
                    try:
                        raw=rpc.eth_call(fallback,call_data("getAssetPrice(address)",word_addr(asset))) if fallback!=ZERO else None
                        fallback_price=int(raw,16) if raw else None
                    except Exception as e: fallback_error=str(e)
                reserve_rows.append({
                  "chain_id":cid,"chain_name":m.get("chain_name"),"market_address":pool,"market_name":m.get("market_name"),
                  "asset":asset,"symbol":x.get("symbol"),"oracle":oracle,"price_raw":price,
                  "base_currency":base_currency,"base_currency_unit":base_unit,"source":source,
                  "fallback_oracle":fallback,"fallback_price_raw":fallback_price,
                  "feed_code_present":feed.get("code_present"),"feed_code_size_bytes":feed.get("code_size_bytes"),
                  "feed_code_sha256":feed.get("code_sha256"),"feed_decimals":feed.get("decimals"),
                  "feed_description":feed.get("description"),"latest_answer":feed.get("latest_answer"),
                  "latest_answer_matches_oracle_price":(feed.get("latest_answer")==price) if feed.get("latest_answer") is not None and price is not None else None,
                  "latest_answer_error":feed.get("latest_answer_error"),"round_data_available":feed.get("round_id") is not None,
                  "max_price_deviation_wad":feed.get("max_price_deviation_wad"),
                  "llamaguard_latest_round_id":feed.get("llamaguard_latest_round_id"),
                  "aggregator_version":feed.get("aggregator_version"),
                  "asset_to_usd_aggregator":feed.get("asset_to_usd_aggregator"),
                  "price_cap_raw":feed.get("price_cap_raw"),"is_capped":feed.get("is_capped"),
                  "acl_manager":feed.get("acl_manager"),"ratio_provider":feed.get("ratio_provider"),
                  "base_to_usd_aggregator":feed.get("base_to_usd_aggregator"),
                  "current_ratio":feed.get("current_ratio"),"snapshot_ratio":feed.get("snapshot_ratio"),
                  "snapshot_timestamp":feed.get("snapshot_timestamp"),"max_yearly_growth_percent":feed.get("max_yearly_growth_percent"),
                  "max_ratio_growth_per_second":feed.get("max_ratio_growth_per_second"),
                  "max_ratio_growth_per_second_scaled":feed.get("max_ratio_growth_per_second_scaled"),
                  "cap_elapsed_seconds":feed.get("cap_elapsed_seconds"),"max_ratio_allowed":feed.get("max_ratio_allowed"),
                  "cap_growth_source":feed.get("cap_growth_source"),
                  "ratio_excess_raw":feed.get("ratio_excess_raw"),"ratio_excess_bps":feed.get("ratio_excess_bps"),
                  "cap_state_matches_formula":feed.get("cap_state_matches_formula"),
                  "minimum_snapshot_delay":feed.get("minimum_snapshot_delay"),"ratio_decimals":feed.get("ratio_decimals"),
                  "adapter_decimals":feed.get("adapter_decimals"),"is_authorized_asset_on_source":is_authorized_asset,
                  "round_id":feed.get("round_id"),
                  "answer":feed.get("answer"),"started_at":feed.get("started_at"),"updated_at":feed.get("updated_at"),
                  "answered_in_round":feed.get("answered_in_round"),"round_complete":feed.get("round_complete"),
                  "feed_age_seconds":feed.get("age_seconds"),"feed_round_error":feed.get("latest_round_data_error"),
                  "block_number":block_num,"block_timestamp":block_ts,"rpc":rpc.url,"retrieved_at":now()
                })
            market_rows.append({"chain_id":cid,"chain_name":m.get("chain_name"),"market_name":m.get("market_name"),
              "pool":pool,"provider":provider,"oracle":oracle,"oracle_code_present":bool(oracle_code and oracle_code!="0x"),
              "sentinel":sentinel,"fallback_oracle":fallback,"base_currency":base_currency,
              "base_currency_unit":base_unit,"reserve_count":len(assets),"unique_feed_count":len(unique),
              "block_number":block_num,"block_timestamp":block_ts,"rpc":rpc.url,"status":"success","error":""})
        except Exception as e:
            errors.append(str(e)); failures.append({"chain_id":cid,"market":pool,"error":str(e),"rpc_failures":rpc.failures})
            market_rows.append({"chain_id":cid,"chain_name":m.get("chain_name"),"market_name":m.get("market_name"),
              "pool":pool,"status":"failed","error":str(e),"rpc":rpc.url})
        chains[str(cid)]={"chain":m.get("chain_name"),"markets":sum(x["chain_id"]==cid for x in market_rows),
          "successful_markets":sum(x["chain_id"]==cid and x.get("status")=="success" for x in market_rows),
          "reserve_oracle_rows":sum(x["chain_id"]==cid for x in reserve_rows)}
    # Trace the direct underlying USD feeds exposed by capped adapters.
    parents={}
    for x in reserve_rows:
        for field in ("asset_to_usd_aggregator","base_to_usd_aggregator"):
            addr=x.get(field)
            if addr and addr.lower()!=ZERO:
                key=(x["chain_id"],int(x["block_number"]),addr.lower())
                parents.setdefault(key,[]).append({"market":x["market_address"],"asset":x["asset"],
                  "source":x["source"],"adapter_description":x.get("feed_description"),"relation":field})
    for cid,block_num in sorted({(k[0],k[1]) for k in parents}):
        rpc=RPC(RPCS.get(cid,[])); rpc.block_tag=hex(block_num)
        addresses=sorted({addr for chain,bn,addr in parents if chain==cid and bn==block_num})
        calls=[]
        for addr in addresses:
            calls += [
              ("eth_getCode",[addr,rpc.block_tag]),
              ("eth_call",[{"to":addr,"data":call_data("decimals()")},rpc.block_tag]),
              ("eth_call",[{"to":addr,"data":call_data("description()")},rpc.block_tag]),
              ("eth_call",[{"to":addr,"data":call_data("latestAnswer()")},rpc.block_tag]),
              ("eth_call",[{"to":addr,"data":call_data("latestRoundData()")},rpc.block_tag]),
              ("eth_call",[{"to":addr,"data":call_data("aggregator()")},rpc.block_tag]),
              ("eth_call",[{"to":addr,"data":call_data("rsETHPrice()")},rpc.block_tag]),
              ("eth_call",[{"to":addr,"data":call_data("getRate()")},rpc.block_tag]),
              ("eth_call",[{"to":addr,"data":call_data("convertToAssets(uint256)",f"{10**18:064x}")},rpc.block_tag]),
              ("eth_call",[{"to":addr,"data":call_data("totalAssets()")},rpc.block_tag]),
              ("eth_call",[{"to":addr,"data":call_data("totalSupply()")},rpc.block_tag]),
            ]
        try:
            values=rpc.batch(calls) if calls else []
            block=rpc.request("eth_getBlockByNumber",[rpc.block_tag,False])
            block_ts=int(block["timestamp"],16)
            for i,addr in enumerate(addresses):
                chunk=values[i*11:i*11+11]
                code,dec,desc,la,rd,agg=[v.get("result") for v in chunk[:6]]
                rseth=chunk[6].get("result"); get_rate=chunk[7].get("result")
                convert_assets=chunk[8].get("result"); total_assets=chunk[9].get("result"); total_supply=chunk[10].get("result")
                latest_answer=None
                if la and len(la)>=66:
                    latest_answer=decode_word(la)
                    if latest_answer>=2**255: latest_answer-=2**256
                code_bytes=bytes.fromhex(code[2:]) if code and code!="0x" else b""
                round_data={"round_id":None,"answer":None,"updated_at":None,"answered_in_round":None,
                  "round_complete":None,"age_seconds":None}
                if rd and len(rd)>=2+5*64:
                    words=[decode_word(rd,k) for k in range(5)]
                    rid,ans,st,up,air=words
                    if ans>=2**255: ans-=2**256
                    round_data={"round_id":rid,"answer":ans,"updated_at":up,"answered_in_round":air,
                      "round_complete":air>=rid,"age_seconds":max(0,block_ts-up) if up else None}
                aggregator=decode_addr(agg) if agg and len(agg)>=66 else None
                underlying_rows.append({"chain_id":cid,"address":addr,"code_present":bool(code_bytes),
                  "code_size_bytes":len(code_bytes),"code_sha256":hashlib.sha256(code_bytes).hexdigest() if code_bytes else None,
                  "decimals":int(dec,16) if dec and len(dec)>=66 else None,
                  "description":decode_string(desc) if desc else None,"latest_answer":latest_answer,
                  "latest_answer_error":chunk[3].get("error"),"round_data_error":chunk[4].get("error"),
                  "aggregator_address":aggregator,
                  "rseth_price":signed(decode_word(rseth)) if rseth and len(rseth)>=66 else None,
                  "get_rate":signed(decode_word(get_rate)) if get_rate and len(get_rate)>=66 else None,
                  "convert_to_assets_1e18":decode_word(convert_assets) if convert_assets and len(convert_assets)>=66 else None,
                  "total_assets_raw":decode_word(total_assets) if total_assets and len(total_assets)>=66 else None,
                  "total_supply_raw":decode_word(total_supply) if total_supply and len(total_supply)>=66 else None,
                  **round_data,"block_number":block_num,"block_timestamp":block_ts,
                  "parents":json.dumps(parents[(cid,block_num,addr)],separators=(",",":")),"rpc":rpc.url,"retrieved_at":now()})
        except Exception as e:
            failures.append({"source":"aave_underlying_feed_trace","chain_id":cid,"error":str(e),"rpc_failures":rpc.failures})
    def write_csv(name,rows):
        if not rows:return
        fields=list(dict.fromkeys(k for row in rows for k in row.keys()))
        with (out/name).open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
    write_csv("aave_oracle_markets.csv",market_rows)
    write_csv("aave_oracle_reserve_sources.csv",reserve_rows)
    write_csv("aave_oracle_underlying_feeds.csv",underlying_rows)
    db=Path(a.db); db.parent.mkdir(parents=True,exist_ok=True); con=sqlite3.connect(db)
    con.execute("""CREATE TABLE IF NOT EXISTS aave_v3_oracle_markets(
      chain_id INTEGER,market_address TEXT,oracle_address TEXT,provider_address TEXT,
      sentinel_address TEXT,fallback_oracle TEXT,block_number INTEGER,retrieved_at TEXT,
      raw_json TEXT,PRIMARY KEY(chain_id,market_address))""")
    con.execute("""CREATE TABLE IF NOT EXISTS aave_v3_oracle_reserve_sources(
      chain_id INTEGER,market_address TEXT,asset TEXT,oracle_address TEXT,source_address TEXT,
      price_raw TEXT,fallback_price_raw TEXT,feed_description TEXT,feed_decimals INTEGER,
      updated_at INTEGER,answered_in_round TEXT,round_id TEXT,round_complete INTEGER,
      feed_age_seconds INTEGER,block_number INTEGER,retrieved_at TEXT,raw_json TEXT,
      PRIMARY KEY(chain_id,market_address,asset))""")
    for x in market_rows:
        con.execute("INSERT OR REPLACE INTO aave_v3_oracle_markets VALUES(?,?,?,?,?,?,?,?,?)",
          (x["chain_id"],x["pool"],x.get("oracle"),x.get("provider"),x.get("sentinel"),x.get("fallback_oracle"),
           x.get("block_number"),now(),json.dumps(x,separators=(",",":"))))
    for x in reserve_rows:
        con.execute("INSERT OR REPLACE INTO aave_v3_oracle_reserve_sources VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (x["chain_id"],x["market_address"],x["asset"],x["oracle"],x["source"],str(x.get("price_raw")),
           str(x.get("fallback_price_raw")),x.get("feed_description"),x.get("feed_decimals"),x.get("updated_at"),
           str(x.get("answered_in_round")),str(x.get("round_id")),int(bool(x.get("round_complete"))) if x.get("round_complete") is not None else None,
           x.get("feed_age_seconds"),x.get("block_number"),x.get("retrieved_at"),json.dumps(x,separators=(",",":"))))
    con.commit(); con.close()
    report={"started_at":started,"completed_at":now(),"markets":len(market_rows),
      "successful_markets":sum(x.get("status")=="success" for x in market_rows),
      "failed_markets":sum(x.get("status")!="success" for x in market_rows),
      "reserve_oracle_rows":len(reserve_rows),"unique_sources":len({x["source"] for x in reserve_rows if x["source"]!=ZERO}),
      "unique_sources_with_latest_answer":len({x["source"] for x in reserve_rows if x["source"]!=ZERO and x.get("latest_answer") is not None}),
      "unique_sources_with_max_price_deviation_getter":len({x["source"] for x in reserve_rows if x["source"]!=ZERO and x.get("max_price_deviation_wad") is not None}),
      "reserve_rows_with_latest_answer_matching_aave_oracle_price":sum(x.get("latest_answer_matches_oracle_price") is True for x in reserve_rows),
      "reserve_rows_authorized_by_source_if_supported":sum(x.get("is_authorized_asset_on_source") is True for x in reserve_rows),
      "reserve_rows_with_authorization_check_supported":sum(x.get("is_authorized_asset_on_source") is not None for x in reserve_rows),
      "reserve_rows_with_asset_to_usd_aggregator":sum(bool(x.get("asset_to_usd_aggregator")) for x in reserve_rows),
      "reserve_rows_with_ratio_provider":sum(bool(x.get("ratio_provider")) for x in reserve_rows),
      "ratio_provider_rows_with_reconstructed_cap":sum(x.get("max_ratio_allowed") is not None for x in reserve_rows),
      "ratio_provider_rows_matching_cap_formula":sum(x.get("cap_state_matches_formula") is True for x in reserve_rows),
      "ratio_provider_rows_mismatching_cap_formula":sum(x.get("cap_state_matches_formula") is False for x in reserve_rows),
      "ratio_provider_rows_missing_cap_reconstruction":sum(bool(x.get("ratio_provider")) and x.get("max_ratio_allowed") is None for x in reserve_rows),
      "reserve_rows_with_base_to_usd_aggregator":sum(bool(x.get("base_to_usd_aggregator")) for x in reserve_rows),
      "unique_underlying_feed_addresses":len({x["address"] for x in underlying_rows}),
      "underlying_feed_rows":len(underlying_rows),
      "reserve_rows_without_latest_round_data":sum(x.get("round_data_available") is False for x in reserve_rows),
      "fallback_oracles":sorted({x["fallback_oracle"] for x in market_rows if x.get("fallback_oracle") and x["fallback_oracle"]!=ZERO}),
      "chains":chains,"failures":failures,"rpc_failures":[f for x in market_rows for f in []],
      "verification_note":"Pool ADDRESSES_PROVIDER, provider price oracle/sentinel, AaveOracle source/fallback, asset price and Chainlink-compatible latestRoundData were read-only queried at latest. A source may be custom/non-Chainlink; missing latestRoundData is not proof of no price source.",
      "freshness_note":"AaveOracle may consume latestAnswer() rather than latestRoundData. This tracer records feed updatedAt/answeredInRound for independent freshness review; it does not assume the consumer enforces those checks.",
      "references":["https://aave.com/docs/aave-v3/smart-contracts/pool-addresses-provider","https://aave.com/docs/aave-v3/smart-contracts/oracles"]}
    (out/"aave_oracle_trace_run.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if report["successful_markets"] else 2
if __name__=="__main__": sys.exit(main())
