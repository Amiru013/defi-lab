#!/usr/bin/env python3
"""Enumerate Aave assets with SVR dependencies and test steward rollback coverage.

This is read-only: getOracleConfig/getSourceOfAsset/ACL reads and eth_call
simulations only. It expands beyond direct Chainlink proxy rows to include
adapter assets whose underlying feed dependency is an identified Aave SVR feed.
"""
import argparse
import csv
import json
from pathlib import Path

from trace_aave_svr_stewards import (
    STEWARD_BY_CHAIN, STEWARD_ADDRESSES_BY_CHAIN, RPCS, RPC, select_rpc, safe_call, safe_call_from,
    address_result, word_addr, decode_word, ZERO
)


def norm(value):
    value = str(value or "").strip().lower()
    return value if value.startswith("0x") and len(value) == 42 else ZERO


def parse_config(raw):
    if not raw or len(raw) < 130:
        return ZERO, ZERO
    return address_result("0x" + raw[2:66]), address_result("0x" + raw[66:130])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reserve-csv", required=True)
    ap.add_argument("--overrides", default="artifacts/oracles/feed_variant_overrides_2026-12-20.json")
    ap.add_argument("--out", default="artifacts/aave/aave_svr_steward_asset_coverage.json")
    ap.add_argument("--csv-out", default="artifacts/aave/aave_svr_steward_asset_coverage.csv")
    ap.add_argument("--market-stats-csv", default=None)
    args = ap.parse_args()

    market_stats = {}
    if args.market_stats_csv:
        with open(args.market_stats_csv, encoding="utf-8", newline="") as f:
            for market_row in csv.DictReader(f):
                key = (
                    int(market_row["chain_id"]),
                    norm(market_row.get("market_address")),
                    norm(market_row.get("token_address")),
                )
                market_stats[key] = {
                    field: market_row.get(field)
                    for field in (
                        "supplied_usd", "borrow_usd", "available_liquidity_usd",
                        "max_ltv", "liquidation_threshold", "can_be_collateral",
                        "is_frozen", "is_paused",
                    )
                }

    overrides = json.loads(Path(args.overrides).read_text(encoding="utf-8"))["entries"]
    direct_svr_by_chain = {}
    for item in overrides:
        if item.get("variant") == "Aave SVR":
            direct_svr_by_chain.setdefault(int(item["chain_id"]), set()).add(item["address"].lower())

    assets_by_chain = {}
    with open(args.reserve_csv, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            chain_id = int(row["chain_id"])
            if chain_id not in STEWARD_BY_CHAIN:
                continue
            asset = norm(row.get("asset"))
            if asset == ZERO:
                continue
            meta = assets_by_chain.setdefault(chain_id, {}).setdefault(asset, {
                "asset": asset,
                "rows": [],
            })
            meta["rows"].append(row)

    output_rows = []
    chain_summaries = []
    errors = []
    for chain_id in sorted(assets_by_chain):
        stewards = STEWARD_ADDRESSES_BY_CHAIN.get(chain_id, [STEWARD_BY_CHAIN[chain_id]])
            for steward in stewards:
            rpc = RPC(RPCS[chain_id])
            try:
                rpc, block, _ = select_rpc(chain_id, steward)
                block_number = int(block["number"], 16)
                block_ts = int(block["timestamp"], 16)
                rpc.block_tag = hex(block_number)
                owner = address_result(safe_call(rpc, steward, "owner()"))
                guardian = address_result(safe_call(rpc, steward, "guardian()"))
                provider = address_result(safe_call(rpc, steward, "POOL_ADDRESSES_PROVIDER()"))
                pool = address_result(safe_call(rpc, provider, "getPool()")) if provider != ZERO else ZERO
                oracle = address_result(safe_call(rpc, provider, "getPriceOracle()")) if provider != ZERO else ZERO
                acl = address_result(safe_call(rpc, provider, "getACLManager()")) if provider != ZERO else ZERO
                is_listing = bool(decode_word(safe_call(rpc, acl, "isAssetListingAdmin(address)", word_addr(steward)))) if acl != ZERO else False
                is_pool_admin = bool(decode_word(safe_call(rpc, acl, "isPoolAdmin(address)", word_addr(steward)))) if acl != ZERO else False
                fallback = address_result(safe_call(rpc, oracle, "getFallbackOracle()")) if oracle != ZERO else ZERO
                chain_rows = []
                direct_svr = direct_svr_by_chain.get(chain_id, set())
    
                for asset, meta in sorted(assets_by_chain[chain_id].items()):
                    relevant_rows = [r for r in meta["rows"] if norm(r.get("market_address")) == pool]
                    if not relevant_rows:
                        continue
                    markets = sorted({r.get("market_name") for r in relevant_rows if r.get("market_name")})
                    source_candidates = sorted({norm(r.get("source")) for r in relevant_rows if norm(r.get("source")) != ZERO})
                    asset_to_usd_aggregators = sorted({norm(r.get("asset_to_usd_aggregator")) for r in relevant_rows if norm(r.get("asset_to_usd_aggregator")) != ZERO})
                    base_to_usd_aggregators = sorted({norm(r.get("base_to_usd_aggregator")) for r in relevant_rows if norm(r.get("base_to_usd_aggregator")) != ZERO})
                    ratio_providers = sorted({norm(r.get("ratio_provider")) for r in relevant_rows if norm(r.get("ratio_provider")) != ZERO})
                    symbol = next((r.get("symbol") for r in relevant_rows if r.get("symbol")), None)
                    cfg = safe_call(rpc, steward, "getOracleConfig(address)", word_addr(asset))
                    cached, configured = parse_config(cfg)
                    current = address_result(safe_call(rpc, oracle, "getSourceOfAsset(address)", word_addr(asset))) if oracle != ZERO else ZERO
                    deps = sorted((set(asset_to_usd_aggregators) | set(base_to_usd_aggregators)) & direct_svr)
                    current_is_direct_svr = current in direct_svr
                    configured_is_direct_svr = configured in direct_svr
                    source_csv_direct = bool(set(source_candidates) & direct_svr)
                    related = (
                        configured != ZERO or current_is_direct_svr or configured_is_direct_svr
                        or source_csv_direct or bool(deps)
                    )
                    if not related:
                        continue
    
                    rollback_raw = safe_call_from(rpc, steward, guardian, "disableSvrOracle(address)", word_addr(asset))
                    rollback_error_raw = None if isinstance(rollback_raw, str) else rollback_raw.get("error")
                    rollback_error = str(rollback_error_raw or "").lower()
                    if isinstance(rollback_raw, str):
                        rollback = {"status": "success", "return_data": rollback_raw}
                    elif any(marker in rollback_error for marker in (
                        "httperror", "too many requests", "429", "timeout", "connection error",
                        "connection reset", "temporarily unavailable",
                    )):
                        rollback = {"status": "rpc_unavailable", "error": rollback_error_raw}
                    else:
                        rollback = {"status": "reverted", "error": rollback_error_raw}
    
                    if "0x701a49b3" in rollback_error:
                        rollback_failure_class = "NoCachedOracle"
                    elif "0x9444a6da" in rollback_error:
                        rollback_failure_class = "UnknownOracle"
                    elif "execution reverted: 5" in rollback_error:
                        rollback_failure_class = "ACL_PERMISSION"
                    elif rollback["status"] == "success":
                        rollback_failure_class = "NONE"
                    elif rollback["status"] == "rpc_unavailable":
                        rollback_failure_class = "RPC_RATE_LIMITED" if ("429" in rollback_error or "too many requests" in rollback_error) else "RPC_UNAVAILABLE"
                    else:
                        rollback_failure_class = "OTHER_OR_UNCLASSIFIED"
                    reserve_metrics = market_stats.get((chain_id, pool, asset), {})
                    row = {
                        "chain_id": chain_id,
                        "block_number": block_number,
                        "block_timestamp": block_ts,
                        "steward": steward,
                        "steward_owner": owner,
                        "steward_guardian": guardian,
                        "acl_manager": acl,
                        "steward_is_asset_listing_admin": is_listing,
                        "steward_is_pool_admin": is_pool_admin,
                        "pool": pool,
                        "aave_oracle": oracle,
                        "aave_oracle_fallback": fallback,
                        "asset": asset,
                        "symbol": symbol,
                        "markets": markets,
                        "current_aave_oracle_source": current,
                        "source_candidates": source_candidates,
                        "asset_to_usd_aggregators": asset_to_usd_aggregators,
                        "base_to_usd_aggregators": base_to_usd_aggregators,
                        "ratio_providers": ratio_providers,
                        "svr_dependency_matches": deps,
                        "current_source_is_direct_svr": current_is_direct_svr,
                        "configured_svr_is_direct_svr": configured_is_direct_svr,
                        "source_csv_is_direct_svr": source_csv_direct,
                        "cached_standard_source": cached,
                        "steward_configured_svr_source": configured,
                        "steward_cache_present": cached != ZERO and configured != ZERO,
                        "steward_config_matches_current_source": configured == current and configured != ZERO,
                        "guardian_rollback_simulation": rollback,
                        "rollback_failure_class": rollback_failure_class,
                        "reserve_metrics": reserve_metrics,
                    }
                    output_rows.append(row)
                    chain_rows.append(row)
    
                chain_summaries.append({
                    "chain_id": chain_id,
                    "block_number": block_number,
                    "steward": steward,
                    "owner": owner,
                    "guardian": guardian,
                    "acl_manager": acl,
                    "steward_is_asset_listing_admin": is_listing,
                    "steward_is_pool_admin": is_pool_admin,
                    "pool": pool,
                    "markets": sorted({m for row in chain_rows for m in row.get("markets", [])}),
                    "aave_oracle": oracle,
                    "aave_oracle_fallback": fallback,
                    "reserve_assets_checked": sum(1 for meta in assets_by_chain[chain_id].values() if any(norm(r.get("market_address")) == pool for r in meta["rows"])),
                    "svr_related_assets": len(chain_rows),
                    "configured_assets": sum(x["steward_configured_svr_source"] != ZERO for x in chain_rows),
                    "cached_assets": sum(x["steward_cache_present"] for x in chain_rows),
                    "current_source_matches_config": sum(x["steward_config_matches_current_source"] for x in chain_rows),
                    "rollback_successes": sum(x["guardian_rollback_simulation"]["status"] == "success" for x in chain_rows),
                    "rollback_reverts": sum(x["guardian_rollback_simulation"]["status"] == "reverted" for x in chain_rows),
                    "rollback_unavailable": sum(x["guardian_rollback_simulation"]["status"] == "rpc_unavailable" for x in chain_rows),
                    "no_cache_reverts": sum("0x701a49b3" in str(x["guardian_rollback_simulation"].get("error")) for x in chain_rows),
                    "acl_permission_reverts": sum("execution reverted: 5" in str(x["guardian_rollback_simulation"].get("error")) for x in chain_rows),
                    "rollback_failure_classes": {
                        cls: sum(x.get("rollback_failure_class") == cls for x in chain_rows)
                        for cls in sorted({x.get("rollback_failure_class", "OTHER_OR_UNCLASSIFIED") for x in chain_rows})
                    },
                })
            except Exception as e:
                errors.append({"chain_id": chain_id, "steward": steward, "error": str(e), "rpc": rpc.url})
    
    output = {
        "generated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "method": "Read-only getOracleConfig/getSourceOfAsset/ACL reads and eth_call simulation of disableSvrOracle from the on-chain guardian address.",
        "scope": "All unique Aave reserve assets for each identified SVR steward and its own PoolAddressesProvider; included rows have steward config, a direct SVR source, or a matching underlying SVR feed dependency. Ethereum Core and Ethereum Lido are audited separately.",
        "chain_summaries": chain_summaries,
        "asset_rows": output_rows,
        "errors": errors,
        "summary": {
            "chains": len({x["chain_id"] for x in chain_summaries}),
            "stewards": len(chain_summaries),
            "svr_related_assets": len(output_rows),
            "configured_assets": sum(x["steward_configured_svr_source"] != ZERO for x in output_rows),
            "cached_assets": sum(x["steward_cache_present"] for x in output_rows),
            "rollback_successes": sum(x["guardian_rollback_simulation"]["status"] == "success" for x in output_rows),
            "rollback_reverts": sum(x["guardian_rollback_simulation"]["status"] == "reverted" for x in output_rows),
            "rollback_unavailable": sum(x["guardian_rollback_simulation"]["status"] == "rpc_unavailable" for x in output_rows),
            "rollback_failure_classes": {
                cls: sum(x.get("rollback_failure_class") == cls for x in output_rows)
                for cls in sorted({x.get("rollback_failure_class", "OTHER_OR_UNCLASSIFIED") for x in output_rows})
            },
            "errors": len(errors),
        },
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(output, indent=2), encoding="utf-8")

    csv_out = Path(args.csv_out)
    csv_out.parent.mkdir(parents=True, exist_ok=True)
    flattened_rows = []
    for item in output_rows:
        flat = dict(item)
        metrics = flat.pop("reserve_metrics", {}) or {}
        for key, value in metrics.items():
            flat[f"reserve_{key}"] = value
        for key, value in list(flat.items()):
            if isinstance(value, (list, dict)):
                flat[key] = json.dumps(value, separators=(",", ":"))
        flattened_rows.append(flat)
    fieldnames = sorted({key for item in flattened_rows for key in item})
    with open(csv_out, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(flattened_rows)

    print(json.dumps({
        "summary": output["summary"],
        "chain_summaries": chain_summaries,
        "json_out": str(out),
        "csv_out": str(csv_out),
    }, indent=2))


if __name__ == "__main__":
    main()
