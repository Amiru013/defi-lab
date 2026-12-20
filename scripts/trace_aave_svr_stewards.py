#!/usr/bin/env python3
"""Read-only trace of Aave SVR steward state and paired standard/SVR feeds."""
from __future__ import annotations

import argparse
import csv
import json
import sys
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from Crypto.Hash import keccak

# Reuse the already-tested public-RPC fallback and ABI helpers from the Aave tracer.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from trace_aave_v3_oracles import (  # noqa: E402
    RPC, RPCS, ZERO, call_data, decode_addr, decode_string, decode_word,
    selector, signed, word_addr,
)

STEWARD_BY_CHAIN = {
    1: "0x8b493f416f5f7933cc146b1899c069f2361cad60",
    42161: "0x94e54d858e9293964b4acd6f8938c831827a31f4",
    8453: "0x4b09daeae857b93c9103392028294f0602c5fd5b",
}

def utcnow():
    return datetime.now(timezone.utc).isoformat()

def safe_call(rpc, to, signature, args=""):
    try:
        return rpc.eth_call(to, call_data(signature, args))
    except Exception:
        return None

def select_rpc(chain_id, steward):
    failures = []
    for url in RPCS[chain_id]:
        candidate = RPC([url])
        try:
            observed_chain = int(candidate.request("eth_chainId", []), 16)
            if observed_chain != chain_id:
                failures.append({"url": url, "error": f"wrong chain id {observed_chain}"})
                continue
            block = candidate.request("eth_getBlockByNumber", ["latest", False])
            code = candidate.request("eth_getCode", [steward, block["number"]])
            if code and code != "0x":
                return candidate, block, code
            failures.append({"url": url, "error": "no steward bytecode at latest block"})
        except Exception as e:
            failures.append({"url": url, "error": str(e)})
    raise RuntimeError(f"No RPC endpoint verified steward code on chain {chain_id}: {failures}")

def safe_call_from(rpc, to, from_addr, signature, args=""):
    try:
        return rpc.request("eth_call", [
            {"to": to, "from": from_addr, "data": call_data(signature, args)},
            rpc.block_tag
        ])
    except Exception as e:
        return {"error": str(e)}

def decode_round(raw, feed, block_ts):
    if not raw or isinstance(raw, dict) or len(raw) < 2 + 5 * 64:
        return {"feed": feed, "available": False}
    rid = decode_word(raw, 0)
    answer = signed(decode_word(raw, 1))
    started = decode_word(raw, 2)
    updated = decode_word(raw, 3)
    answered = decode_word(raw, 4)
    return {
        "feed": feed, "available": True, "round_id": rid, "answer": answer,
        "started_at": started, "updated_at": updated, "answered_in_round": answered,
        "round_complete": answered >= rid,
        "age_seconds": max(0, block_ts - updated) if updated else None,
    }

def round_result_from(rpc, aggregator, caller, block_ts):
    try:
        raw = rpc.request("eth_call", [
            {"to": aggregator, "from": caller, "data": call_data("latestRoundData()")},
            rpc.block_tag
        ])
        return decode_round(raw, aggregator, block_ts)
    except Exception as e:
        return {"feed": aggregator, "available": False, "error": str(e)}

def scan_cutoff_events(chain_id, aggregator, block_number, topic0):
    # Constructor deployment events can be several million blocks old. Scan
    # backwards in bounded windows; stop at the newest window containing a set.
    lookback = {1: 8_000_000, 42161: 50_000_000, 8453: 50_000_000}.get(chain_id, 8_000_000)
    initial_chunk = {1: 1_000_000, 42161: 5_000_000, 8453: 5_000_000}.get(chain_id, 1_000_000)
    start_floor = max(0, block_number - lookback)
    last_error = None
    for url in RPCS[chain_id]:
        candidate = RPC([url])
        try:
            if int(candidate.request("eth_chainId", []), 16) != chain_id:
                continue
        except Exception as e:
            last_error = str(e)
            continue
        chunk = initial_chunk
        end = block_number
        while end >= start_floor:
            start = max(start_floor, end - chunk + 1)
            try:
                logs = candidate.request("eth_getLogs", [{
                    "address": aggregator, "fromBlock": hex(start),
                    "toBlock": hex(end), "topics": [topic0],
                }])
                if logs:
                    return logs, None, start_floor
                end = start - 1
            except Exception as e:
                last_error = str(e)
                if chunk > 100_000:
                    chunk = max(100_000, chunk // 2)
                    continue
                break
    return [], last_error or "no matching CutoffTimeSet event in lookback", start_floor

def address_result(raw):
    return decode_addr(raw) if raw and len(raw) >= 66 else ZERO

def round_result(rpc, feed, block_ts):
    if not feed or feed == ZERO:
        return {"feed": feed, "available": False}
    raw = safe_call(rpc, feed, "latestRoundData()")
    if not raw or len(raw) < 2 + 5 * 64:
        return {"feed": feed, "available": False}
    rid = decode_word(raw, 0)
    answer = signed(decode_word(raw, 1))
    started = decode_word(raw, 2)
    updated = decode_word(raw, 3)
    answered = decode_word(raw, 4)
    dec_raw = safe_call(rpc, feed, "decimals()")
    decimals = decode_word(dec_raw) if dec_raw and len(dec_raw) >= 66 else None
    return {
        "feed": feed, "available": True, "round_id": rid, "answer": answer,
        "decimals": decimals, "started_at": started, "updated_at": updated,
        "answered_in_round": answered, "round_complete": answered >= rid,
        "age_seconds": max(0, block_ts - updated) if updated else None,
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reserve-csv", default="artifacts/aave/aave_oracle_reserve_sources.csv")
    ap.add_argument("--overrides", default="artifacts/oracles/feed_variant_overrides_2026-12-20.json")
    ap.add_argument("--out-dir", default="artifacts/aave")
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    overrides = json.loads(Path(a.overrides).read_text(encoding="utf-8"))["entries"]
    svr_by_chain = {}
    for item in overrides:
        if item.get("variant") == "Aave SVR":
            svr_by_chain.setdefault(int(item["chain_id"]), set()).add(item["address"].lower())

    assets_by_chain_feed = {}
    with open(a.reserve_csv, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            chain_id = int(row["chain_id"])
            source = row["source"].lower()
            if source not in svr_by_chain.get(chain_id, set()):
                continue
            key = (chain_id, source)
            assets_by_chain_feed.setdefault(key, {})
            asset = row["asset"].lower()
            assets_by_chain_feed[key][asset] = {
                "asset": asset, "symbol": row.get("symbol"),
                "market_address": row.get("market_address"),
                "market_name": row.get("market_name"),
            }

    chain_rows = []
    feed_rows = []
    errors = []
    for chain_id in sorted({k[0] for k in assets_by_chain_feed}):
        steward = STEWARD_BY_CHAIN.get(chain_id)
        if not steward:
            continue
        rpc = RPC(RPCS[chain_id])
        try:
            rpc, block, steward_code = select_rpc(chain_id, steward)
            block_number = int(block["number"], 16)
            block_ts = int(block["timestamp"], 16)
            rpc.block_tag = hex(block_number)
            owner = address_result(safe_call(rpc, steward, "owner()"))
            guardian = address_result(safe_call(rpc, steward, "guardian()"))
            provider = address_result(safe_call(rpc, steward, "POOL_ADDRESSES_PROVIDER()"))
            oracle = address_result(safe_call(rpc, provider, "getPriceOracle()")) if provider != ZERO else ZERO
            oracle_owner = address_result(safe_call(rpc, oracle, "owner()")) if oracle != ZERO else ZERO
            acl_manager = address_result(safe_call(rpc, provider, "getACLManager()")) if provider != ZERO else ZERO
            steward_is_asset_listing_admin = bool(decode_word(safe_call(rpc, acl_manager, "isAssetListingAdmin(address)", word_addr(steward)))) if acl_manager != ZERO else False
            steward_is_pool_admin = bool(decode_word(safe_call(rpc, acl_manager, "isPoolAdmin(address)", word_addr(steward)))) if acl_manager != ZERO else False
            fallback_oracle = address_result(safe_call(rpc, oracle, "getFallbackOracle()")) if oracle != ZERO else ZERO
            chain_rows.append({
                "chain_id": chain_id, "block_number": block_number,
                "block_timestamp": block_ts, "steward": steward,
                "steward_code_present": True, "steward_owner": owner,
                "steward_guardian": guardian, "pool_addresses_provider": provider,
                "aave_oracle": oracle, "aave_oracle_owner": oracle_owner, "acl_manager": acl_manager, "steward_is_asset_listing_admin": steward_is_asset_listing_admin, "steward_is_pool_admin": steward_is_pool_admin, "aave_oracle_fallback": fallback_oracle, "rpc": rpc.url,
            })

            for (cid, svr_feed), assets in sorted(assets_by_chain_feed.items()):
                if cid != chain_id:
                    continue
                svr_aggregator = address_result(safe_call(rpc, svr_feed, "aggregator()"))
                aggregator_version_raw = safe_call(rpc, svr_aggregator, "typeAndVersion()") if svr_aggregator != ZERO else None
                aggregator_owner = address_result(safe_call(rpc, svr_aggregator, "owner()")) if svr_aggregator != ZERO else ZERO
                aggregator_version = decode_string(aggregator_version_raw) if aggregator_version_raw else None
                aggregator_code = rpc.request("eth_getCode", [svr_aggregator, rpc.block_tag]) if svr_aggregator != ZERO else "0x"
                standard_aggregator = ZERO
                standard_aggregator_version = None

                for asset, asset_meta in sorted(assets.items()):
                    cfg = safe_call(rpc, steward, "getOracleConfig(address)", word_addr(asset))
                    cached = address_result(cfg) if cfg and len(cfg) >= 66 else ZERO
                    configured_svr = address_result(cfg) if cfg and len(cfg) >= 130 else ZERO
                    if cfg and len(cfg) >= 130:
                        cached = address_result("0x" + cfg[2:66])
                        configured_svr = address_result("0x" + cfg[66:130])
                    current = address_result(safe_call(rpc, oracle, "getSourceOfAsset(address)", word_addr(asset))) if oracle != ZERO else ZERO
                    standard_round = round_result(rpc, cached, block_ts)
                    observed_svr_feed = configured_svr if configured_svr != ZERO else (current if current == svr_feed else svr_feed)
                    svr_round = round_result(rpc, observed_svr_feed, block_ts)
                    standard_aggregator = address_result(safe_call(rpc, cached, "aggregator()")) if cached != ZERO else ZERO
                    standard_aggregator_version_raw = safe_call(rpc, standard_aggregator, "typeAndVersion()") if standard_aggregator != ZERO else None
                    standard_aggregator_version = decode_string(standard_aggregator_version_raw) if standard_aggregator_version_raw else None
                    svr_round_as_svr_caller = round_result_from(rpc, svr_aggregator, svr_feed, block_ts) if svr_aggregator != ZERO else {"available": False}
                    svr_round_as_standard_caller = round_result_from(rpc, svr_aggregator, cached, block_ts) if svr_aggregator != ZERO and cached != ZERO else {"available": False}
                    dual_code_lower = aggregator_code.lower()
                    standard_proxy_embedded = cached != ZERO and cached[2:].lower() in dual_code_lower
                    svr_proxy_embedded = svr_feed[2:].lower() in dual_code_lower
                    rollback_raw = safe_call_from(rpc, steward, guardian, "disableSvrOracle(address)", word_addr(asset))
                    rollback_simulation = (
                        {"status": "success", "return_data": rollback_raw}
                        if isinstance(rollback_raw, str)
                        else {"status": "reverted_or_unavailable", "error": rollback_raw.get("error")}
                    )
                    delta_bps = None
                    if standard_round.get("available") and svr_round.get("available") and standard_round.get("answer", 0) > 0:
                        delta_bps = abs(svr_round["answer"] - standard_round["answer"]) * 10000 / standard_round["answer"]
                    feed_rows.append({
                        "chain_id": chain_id, "block_number": block_number,
                        "block_timestamp": block_ts, "steward": steward,
                        "steward_owner": owner, "steward_guardian": guardian,
                        "aave_oracle": oracle, "aave_oracle_owner": oracle_owner, **asset_meta,
                        "svr_feed_expected": svr_feed,
                        "cached_standard_feed": cached,
                        "steward_configured_svr_feed": configured_svr,
                        "current_aave_oracle_source": current,
                        "steward_cache_present": cached != ZERO and configured_svr != ZERO,
                        "steward_config_matches_current_source": configured_svr == current and configured_svr != ZERO,
                        "svr_feed_matches_expected": configured_svr == svr_feed,
                        "current_source_matches_expected_svr_feed": current == svr_feed and current != ZERO,
                        "svr_proxy_aggregator": svr_aggregator,
                        "svr_aggregator_type_and_version": aggregator_version,
                        "svr_aggregator_owner": aggregator_owner,
                        "standard_proxy_aggregator": standard_aggregator,
                        "standard_proxy_aggregator_type_and_version": standard_aggregator_version,
                        "standard_proxy_aggregator_matches_svr_aggregator": standard_aggregator == svr_aggregator and standard_aggregator != ZERO,
                        "standard_proxy_address_embedded_in_dual_aggregator_code": standard_proxy_embedded,
                        "svr_proxy_address_embedded_in_dual_aggregator_code": svr_proxy_embedded,
                        "dual_aggregator_code_sha256": hashlib.sha256(bytes.fromhex(aggregator_code[2:])).hexdigest() if aggregator_code and aggregator_code != "0x" else None,
                        "svr_round_as_svr_proxy_caller": svr_round_as_svr_caller,
                        "svr_round_as_standard_proxy_caller": svr_round_as_standard_caller,
                        "guardian_rollback_simulation": rollback_simulation,
                        "price_deviation_bps_vs_cached_standard": delta_bps,
                        "standard_round": standard_round,
                        "svr_round": svr_round,
                        "rpc": rpc.url,
                    })
        except Exception as e:
            errors.append({"chain_id": chain_id, "steward": steward, "error": str(e), "rpc": rpc.url})

    # Read CutoffTimeSet events from each distinct DualAggregator. The event is
    # not a getter; absence of an event does not reveal the constructor value.
    topic_hash = keccak.new(digest_bits=256)
    topic_hash.update(b"CutoffTimeSet(uint32)")
    topic0 = "0x" + topic_hash.hexdigest()
    agg_map = {}
    for row in feed_rows:
        agg = row.get("svr_proxy_aggregator")
        if agg and agg != ZERO:
            agg_map[(row["chain_id"], agg)] = row["block_number"]
    cutoff_events = []
    for chain_id, aggregator in sorted(agg_map):
        try:
            block_number = agg_map[(chain_id, aggregator)]
            logs, scan_error, scan_from = scan_cutoff_events(chain_id, aggregator, block_number, topic0)
            for log in logs or []:
                data = log.get("data", "0x")
                cutoff_events.append({
                    "chain_id": chain_id, "aggregator": aggregator,
                    "block_number": int(log["blockNumber"], 16),
                    "transaction_hash": log.get("transactionHash"),
                    "cutoff_time_seconds": int(data[2:66], 16) if len(data) >= 66 else None,
                    "event_topic": topic0, "scan_from_block": scan_from,
                })
            if not logs:
                cutoff_events.append({
                    "chain_id": chain_id, "aggregator": aggregator,
                    "cutoff_time_seconds": None, "event_scan_error": scan_error,
                    "scan_from_block": scan_from, "event_topic": topic0,
                })
        except Exception as e:
            cutoff_events.append({
                "chain_id": chain_id, "aggregator": aggregator,
                "cutoff_time_seconds": None, "event_scan_error": str(e),
                "event_topic": topic0,
            })

    # Attach the latest observed CutoffTimeSet event, if one exists.
    latest_cutoff = {}
    for event in cutoff_events:
        if event.get("cutoff_time_seconds") is not None:
            key = (event["chain_id"], event["aggregator"])
            if key not in latest_cutoff or event["block_number"] > latest_cutoff[key]["block_number"]:
                latest_cutoff[key] = event
    for row in feed_rows:
        event = latest_cutoff.get((row["chain_id"], row.get("svr_proxy_aggregator")))
        row["cutoff_time_event_value_seconds"] = event.get("cutoff_time_seconds") if event else None
        row["cutoff_time_event_block"] = event.get("block_number") if event else None
        row["cutoff_time_status"] = "latest_set_event_observed" if event else "no_set_event_found_or_scan_unavailable; constructor_value_not_exposed"

    payload = {
        "generated_at": utcnow(), "method": "read-only eth_call and eth_getLogs",
        "scope": "Aave SVR feeds identified in the exact-address override file; Ethereum, Arbitrum and Base",
        "chain_stewards": chain_rows, "asset_feed_rows": feed_rows,
        "cutoff_time_events": cutoff_events, "errors": errors,
        "summary": {
            "chains": len(chain_rows), "asset_feed_rows": len(feed_rows),
            "current_source_matches_svr": sum(x["steward_config_matches_current_source"] for x in feed_rows),
            "current_source_matches_expected_svr_feed": sum(x["current_source_matches_expected_svr_feed"] for x in feed_rows),
            "expected_feed_matches_steward_config": sum(x["svr_feed_matches_expected"] for x in feed_rows),
            "steward_cache_present": sum(x["steward_cache_present"] for x in feed_rows),
            "guardian_rollback_simulation_successes": sum(x.get("guardian_rollback_simulation", {}).get("status") == "success" for x in feed_rows),
            "guardian_rollback_simulation_reverts": sum(x.get("guardian_rollback_simulation", {}).get("status") != "success" for x in feed_rows),
            "unique_svr_aggregators": len(agg_map),
            "cutoff_time_event_values_found": len(latest_cutoff),
            "errors": len(errors),
        },
    }
    (out / "aave_svr_steward_trace.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    fields = sorted({k for row in feed_rows for k in row if not isinstance(row[k], (dict, list))})
    with open(out / "aave_svr_steward_trace.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader()
        for row in feed_rows:
            w.writerow({k: row.get(k) for k in fields})
    run = {"generated_at": payload["generated_at"], "summary": payload["summary"],
           "stewards": chain_rows, "errors": errors, "output_json": "aave_svr_steward_trace.json",
           "output_csv": "aave_svr_steward_trace.csv"}
    (out / "aave_svr_steward_trace_run.json").write_text(json.dumps(run, indent=2), encoding="utf-8")
    print(json.dumps(run, indent=2))

if __name__ == "__main__":
    main()
