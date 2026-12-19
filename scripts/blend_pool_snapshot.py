#!/usr/bin/env python3
"""Read-only Blend pool snapshot via the public Stellar Index API.

The API's pool directory is activity-indexed (trailing seven-day auction stream),
not a complete factory census. Known pools from repository CSVs are queried
individually as well. This script sends GET requests only.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

DEFAULT_API = "https://api.stellarindex.io"
REPO_ROOT = Path(__file__).resolve().parents[1]
LEGACY_CSV = REPO_ROOT / "data" / "blend_v2_legacy_pools.csv"
V21_CSV = REPO_ROOT / "data" / "blend_v2_1_components.csv"

# Targeted position reads for reserves implicated in the USTRY incident and the newer
# YieldBlox custom-oracle price-availability mismatch. Each response is read-only.
TOP_ACCOUNT_TARGETS = {
    "CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO": [
        "CAS3J7GYLGXMF6TDJBBYYSE3HQ6BBSMLNUQ34T6TZMYMW2EVH34XOWMA",  # XLM
        "CCW67TSZV3SSS2HXMBQ5JFGCKJNXKZM7UQUWUZPUTHXSTZLEO7SJMI75",  # USDC
        "CDTKPWPLOURQA2SGTKTUQOWRCBZEORB4BWBOMJ3D3ZTQQSGE5F6JBQLV",  # EURC
    ],
    "CBP7NO6F7FRDHSOFQBT2L2UWYIZ2PU76JKVRYAQTG3KZSQLYAOKIF2WB": [
        "CAS3J7GYLGXMF6TDJBBYYSE3HQ6BBSMLNUQ34T6TZMYMW2EVH34XOWMA",  # XLM
        "CDTKPWPLOURQA2SGTKTUQOWRCBZEORB4BWBOMJ3D3ZTQQSGE5F6JBQLV",  # EURC
        "CCW67TSZV3SSS2HXMBQ5JFGCKJNXKZM7UQUWUZPUTHXSTZLEO7SJMI75",  # USDC
        "CAUIKL3IYGMERDRUN6YSCLWVAKIFG5Q4YJHUKM4S4NJZQIA3BAS6OJPK",  # AQUA
    ],
    "CCCCIQSDILITHMM7PBSLVDT5MISSY7R26MNZXCX4H7J5JQ5FPIYOGYFS": [
        "CBLV4ATSIWU67CFSQU2NVRKINQIKUZ2ODSZBUJTJ43VJVRSBTZYOPNUR",  # USTRY
    ],
    "CDMAVJPFXPADND3YRL4BSM3AKZWCTFMX27GLLXCML3PD62HEQS5FPVAI": [
        "CBLV4ATSIWU67CFSQU2NVRKINQIKUZ2ODSZBUJTJ43VJVRSBTZYOPNUR",  # USTRY
    ],
    "CAE7QVOMBLZ53CDRGK3UNRRHG5EZ5NQA7HHTFASEMYBWHG6MDFZTYHXC": [
        "CBLV4ATSIWU67CFSQU2NVRKINQIKUZ2ODSZBUJTJ43VJVRSBTZYOPNUR",  # USTRY
    ],
}


def load_seed_pools() -> dict[str, dict]:
    pools: dict[str, dict] = {}
    for path in (LEGACY_CSV, V21_CSV):
        if not path.exists():
            continue
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                address = row.get("pool_address") or row.get("address")
                role = row.get("component_role", "lending_pool")
                if not address or (role != "lending_pool" and "pool_address" not in row):
                    continue
                if role not in ("lending_pool", "pool"):
                    continue
                pools[address] = {
                    "pool": address,
                    "protocol": "blend",
                    "blend_version": row.get("blend_version", "V2.1" if "V2.1" in row.get("blend_version", "") else "unknown"),
                    "discovery_source": path.name,
                    "seed_status": row.get("status") or row.get("evidence_status", "seeded_unverified"),
                }
    return pools


def unwrap(payload):
    if isinstance(payload, dict) and "data" in payload:
        return payload["data"]
    return payload


def get_json(session: requests.Session, bases: list[str], path: str, timeout: int):
    errors = []
    for base in bases:
        url = base.rstrip("/") + path
        try:
            response = session.get(url, timeout=timeout, headers={"Accept": "application/json"})
            if response.status_code in (429, 500, 502, 503, 504):
                errors.append({"url": url, "status": response.status_code, "error": "retryable_http_status"})
                continue
            response.raise_for_status()
            return response.json(), {"url": url, "status": response.status_code}, errors
        except (requests.RequestException, ValueError) as exc:
            errors.append({"url": url, "error": str(exc)})
    return None, None, errors


def as_list(payload):
    payload = unwrap(payload)
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("pools", "items", "results"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-urls", default=os.getenv("STELLAR_INDEX_API_URLS", DEFAULT_API),
                        help="Comma-separated public API base URLs, tried in order")
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--out-dir", default="artifacts/blend-pool-snapshot")
    args = parser.parse_args()
    bases = [item.strip() for item in args.api_urls.split(",") if item.strip()]
    if not bases:
        parser.error("at least one API URL is required")

    stamp = datetime.now(timezone.utc).isoformat()
    session = requests.Session()
    errors: list[dict] = []
    calls: dict = {}
    seeded = load_seed_pools()

    protocol_data, protocol_source, protocol_errors = get_json(
        session, bases, "/v1/lending/protocols", args.timeout
    )
    calls["protocols"] = {"source": protocol_source, "errors": protocol_errors, "data": protocol_data}
    errors.extend(protocol_errors)

    directory_data, directory_source, directory_errors = get_json(
        session, bases, "/v1/lending/pools", args.timeout
    )
    calls["pool_directory"] = {"source": directory_source, "errors": directory_errors, "data": directory_data}
    errors.extend(directory_errors)

    discovered = as_list(directory_data) if directory_data is not None else []
    for row in discovered:
        if not isinstance(row, dict):
            continue
        if row.get("protocol") != "blend":
            continue
        address = row.get("pool")
        if address:
            seeded.setdefault(address, {
                "pool": address,
                "protocol": row.get("protocol", "blend"),
                "blend_version": "not_resolved",
                "discovery_source": "stellarindex_recent_activity_directory",
                "seed_status": "api_discovered",
            })
            seeded[address]["directory_summary"] = row
            seeded[address]["activity_indexed"] = True

    output_rows = []
    reserve_rows = []
    per_pool = {}
    for address, meta in sorted(seeded.items()):
        path = "/v1/lending/pools/" + quote(address, safe="") + "/reserves"
        payload, source, request_errors = get_json(session, bases, path, args.timeout)
        errors.extend(request_errors)
        per_pool[address] = {"source": source, "errors": request_errors, "data": payload}
        body = unwrap(payload) if payload is not None else {}
        if not isinstance(body, dict):
            body = {}
        reserves = body.get("reserves")
        if not isinstance(reserves, list):
            reserves = []
        directory_summary = meta.get("directory_summary", {})
        if not isinstance(directory_summary, dict):
            directory_summary = {}
        pool_summary = directory_summary.get("summary")
        if not isinstance(pool_summary, dict):
            pool_summary = {}
        pool_config = body.get("pool_config")
        if not isinstance(pool_config, dict):
            pool_config = {}
        omitted = body.get("omitted_reserves", [])
        if not isinstance(omitted, list):
            omitted = []
        response_flags = payload.get("flags", {}) if isinstance(payload, dict) else {}
        output_rows.append({
            "pool_address": address,
            "blend_version": meta.get("blend_version", "unknown"),
            "discovery_source": meta.get("discovery_source", "unknown"),
            "seed_status": meta.get("seed_status", "unknown"),
            "activity_indexed": bool(meta.get("activity_indexed", False)),
            "pool_name": pool_config.get("name") or directory_summary.get("name", ""),
            "oracle_address": pool_config.get("oracle", ""),
            "pool_status": pool_config.get("status_label", ""),
            "pool_admin": pool_config.get("admin", ""),
            "tvl_usd": body.get("tvl_usd") or pool_summary.get("tvl_usd", ""),
            "borrowed_usd": pool_summary.get("borrowed_usd", ""),
            "utilization_pct": pool_summary.get("utilization_pct", ""),
            "tvl_lower_bound": pool_summary.get("lower_bound", ""),
            "borrowed_lower_bound": pool_summary.get("borrowed_lower_bound", ""),
            "priced_reserve_count": pool_summary.get("priced_reserve_count", ""),
            "reserve_count": len(reserves) + len(omitted),
            "omitted_reserves": ";".join(omitted),
            "as_of_ledger": body.get("as_of_ledger", ""),
            "stale_flag": response_flags.get("stale", ""),
            "degraded_flag": response_flags.get("degraded", ""),
            "reserve_read_status": "ok" if source else "unavailable",
            "source_url": source.get("url", "") if source else "",
        })
        for reserve in reserves:
            if not isinstance(reserve, dict):
                continue
            config = reserve.get("config") if isinstance(reserve.get("config"), dict) else {}
            reserve_rows.append({
                "pool_address": address,
                "blend_version": meta.get("blend_version", "unknown"),
                "oracle_address": pool_config.get("oracle", ""),
                "asset": reserve.get("asset", ""),
                "asset_code": "",
                "asset_name": "",
                "asset_type": "",
                "asset_issuer": "",
                "asset_contract_id": "",
                "asset_price_usd": "",
                "asset_price_stale": "",
                "decimals": reserve.get("decimals", ""),
                "supplied_base_units": reserve.get("supplied", ""),
                "borrowed_base_units": reserve.get("borrowed", ""),
                "supplied_usd": reserve.get("supplied_usd", ""),
                "borrowed_usd": reserve.get("borrowed_usd", ""),
                "price_usd": reserve.get("price_usd", ""),
                "price_stale": reserve.get("price_stale", ""),
                "price_basis": reserve.get("price_basis", ""),
                "collateral_factor": config.get("collateral_factor", ""),
                "config_decimals": body.get("config_decimals", ""),
                "liability_factor": config.get("liability_factor", ""),
                "reserve_enabled": config.get("enabled", ""),
                "supply_cap_base_units": config.get("supply_cap", ""),
                "last_update": reserve.get("last_update", ""),
                "archived": reserve.get("archived", False),
            })

    # Resolve each reserve token's identity through the same public asset catalogue.
    asset_details = {}
    asset_rows = []
    unique_assets = sorted({row["asset"] for row in reserve_rows if row.get("asset")})
    for asset_id in unique_assets:
        asset_path = "/v1/assets/" + quote(asset_id, safe="")
        asset_payload, asset_source, asset_errors = get_json(session, bases, asset_path, args.timeout)
        errors.extend(asset_errors)
        asset_body = unwrap(asset_payload) if asset_payload is not None else {}
        if not isinstance(asset_body, dict):
            asset_body = {}
        asset_details[asset_id] = {"source": asset_source, "errors": asset_errors, "data": asset_payload}
        asset_rows.append({
            "asset": asset_id,
            "asset_code": asset_body.get("code", ""),
            "asset_name": asset_body.get("name", ""),
            "asset_type": asset_body.get("type", ""),
            "asset_issuer": asset_body.get("issuer", ""),
            "asset_contract_id": asset_body.get("contract_id", ""),
            "asset_decimals": asset_body.get("decimals", ""),
            "asset_price_usd": asset_body.get("price_usd", ""),
            "asset_price_stale": asset_body.get("price_stale", ""),
            "asset_read_status": "ok" if asset_source else "unavailable",
            "source_url": asset_source.get("url", "") if asset_source else "",
        })
    asset_lookup = {row["asset"]: row for row in asset_rows}
    for row in reserve_rows:
        info = asset_lookup.get(row["asset"], {})
        for key in ("asset_code", "asset_name", "asset_type", "asset_issuer", "asset_contract_id", "asset_price_usd", "asset_price_stale"):
            row[key] = info.get(key, "")

    # Capture the latest indexed oracle observations for every reserve asset (including the publishing contract).
    oracle_readings = {}
    oracle_reading_rows = []
    for asset_id in unique_assets:
        readings_path = "/v1/oracle/latest?asset=" + quote(asset_id, safe="")
        readings_payload, readings_source, readings_errors = get_json(session, bases, readings_path, args.timeout)
        errors.extend(readings_errors)
        readings_body = unwrap(readings_payload) if readings_payload is not None else []
        if isinstance(readings_body, dict):
            readings_body = readings_body.get("readings", readings_body.get("items", []))
        if not isinstance(readings_body, list):
            readings_body = []
        oracle_readings[asset_id] = {
            "source": readings_source, "errors": readings_errors, "data": readings_payload
        }
        for reading in readings_body:
            if not isinstance(reading, dict):
                continue
            oracle_reading_rows.append({
                "asset_contract_or_id": asset_id,
                "source": reading.get("source", ""),
                "oracle_contract_id": reading.get("contract_id", ""),
                "asset": reading.get("asset", ""),
                "quote": reading.get("quote", ""),
                "price": reading.get("price", ""),
                "price_raw": reading.get("price_raw", ""),
                "decimals": reading.get("decimals", ""),
                "timestamp": reading.get("ts", ""),
                "observer": reading.get("observer", ""),
                "mapped": reading.get("mapped", ""),
                "confidence": reading.get("confidence", ""),
            })

    # Resolve each pool oracle's deployed WASM hash and export surface from the public explorer.
    oracle_details = {}
    oracle_rows = []
    unique_oracles = sorted({row["oracle_address"] for row in output_rows if row.get("oracle_address")})
    for oracle_id in unique_oracles:
        oracle_path = "/v1/contracts/" + quote(oracle_id, safe="") + "/wasm"
        oracle_payload, oracle_source, oracle_errors = get_json(session, bases, oracle_path, args.timeout)
        errors.extend(oracle_errors)
        oracle_body = unwrap(oracle_payload) if oracle_payload is not None else {}
        if not isinstance(oracle_body, dict):
            oracle_body = {}
        history_path = "/v1/contracts/" + quote(oracle_id, safe="") + "/code-history"
        history_payload, history_source, history_errors = get_json(session, bases, history_path, args.timeout)
        errors.extend(history_errors)
        history_body = unwrap(history_payload) if history_payload is not None else {}
        if not isinstance(history_body, dict):
            history_body = {}
        versions = history_body.get("versions", [])
        if not isinstance(versions, list):
            versions = []
        oracle_details[oracle_id] = {
            "source": oracle_source, "errors": oracle_errors, "data": oracle_payload,
            "code_history_source": history_source, "code_history_errors": history_errors,
            "code_history": history_payload,
        }
        exports = oracle_body.get("exports", [])
        if not isinstance(exports, list):
            exports = []
        ttl = oracle_body.get("ttl") if isinstance(oracle_body.get("ttl"), dict) else {}
        current_hash = oracle_body.get("wasm_hash", "")
        history_hashes = [item.get("wasm_hash", "") for item in versions if isinstance(item, dict)]
        oracle_rows.append({
            "oracle_address": oracle_id,
            "wasm_hash": current_hash,
            "size_bytes": oracle_body.get("size_bytes", ""),
            "exports": ";".join(item.get("name", "") for item in exports if isinstance(item, dict)),
            "source_note": oracle_body.get("source_note", ""),
            "ttl_state": ttl.get("state", ""),
            "version_count": len(versions),
            "first_version_ledger": versions[0].get("ledger", "") if versions else "",
            "latest_version_ledger": versions[-1].get("ledger", "") if versions else "",
            "history_hashes": ";".join(history_hashes),
            "latest_history_matches_current": bool(history_hashes and history_hashes[-1] == current_hash),
            "wasm_read_status": "ok" if oracle_source else "unavailable",
            "history_read_status": "ok" if history_source else "unavailable",
            "source_url": oracle_source.get("url", "") if oracle_source else "",
        })
    oracle_lookup = {row["oracle_address"]: row for row in oracle_rows}
    for row in output_rows:
        info = oracle_lookup.get(row["oracle_address"], {})
        row["oracle_wasm_hash"] = info.get("wasm_hash", "")
        row["oracle_wasm_size_bytes"] = info.get("size_bytes", "")
        row["oracle_exports"] = info.get("exports", "")
        row["oracle_ttl_state"] = info.get("ttl_state", "")

    # Read the top account positions for selected reserves. Rows are per-account, per-reserve positions,
    # not aggregate account balances. The endpoint reports lower bounds and exclusions explicitly.
    top_account_payloads = {}
    top_account_rows = []
    top_account_summary_rows = []
    for pool_address, assets in TOP_ACCOUNT_TARGETS.items():
        for side in ("borrow", "supply"):
            for asset_id in assets:
                query_path = (
                    "/v1/lending/pools/" + quote(pool_address, safe="") +
                    "/top-accounts?side=" + side +
                    "&asset=" + quote(asset_id, safe="") +
                    "&limit=100"
                )
                payload, source, request_errors = get_json(session, bases, query_path, args.timeout)
                errors.extend(request_errors)
                body = unwrap(payload) if payload is not None else {}
                if not isinstance(body, dict):
                    body = {}
                key = pool_address + "|" + side + "|" + asset_id
                top_account_payloads[key] = {
                    "source": source, "errors": request_errors, "data": payload,
                }
                top_account_summary_rows.append({
                    "pool_address": pool_address,
                    "side": side,
                    "asset": asset_id,
                    "ranking": body.get("ranking", ""),
                    "accounts": body.get("accounts", ""),
                    "lower_bound": body.get("lower_bound", ""),
                    "as_of_ledger": body.get("as_of_ledger", ""),
                    "excluded_json": json.dumps(body.get("excluded", []), separators=(",", ":")),
                    "unattributed_json": json.dumps(body.get("unattributed", []), separators=(",", ":")),
                    "note": body.get("note", ""),
                    "read_status": "ok" if source else "unavailable",
                    "source_url": source.get("url", "") if source else "",
                })
                rows = body.get("rows", [])
                if not isinstance(rows, list):
                    rows = []
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    top_account_rows.append({
                        "pool_address": pool_address,
                        "side": side,
                        "asset": asset_id,
                        "rank": row.get("rank", ""),
                        "account": row.get("account", ""),
                        "tokens": row.get("tokens", ""),
                        "amount": row.get("amount", ""),
                        "value_usd": row.get("value_usd", ""),
                        "usd_reason": row.get("usd_reason", ""),
                        "share_of_reserve": row.get("share_of_reserve", ""),
                        "last_modified_ledger": row.get("last_modified_ledger", ""),
                        "rank_lower_bound": row.get("rank_lower_bound", ""),
                        "decimals": row.get("decimals", ""),
                        "raw_record_json": json.dumps(row, separators=(",", ":")),
                    })

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "blend_pool_snapshot.csv"
    reserves_csv_path = out_dir / "blend_reserves_snapshot.csv"
    assets_csv_path = out_dir / "blend_assets_snapshot.csv"
    oracles_csv_path = out_dir / "blend_oracles_snapshot.csv"
    oracle_readings_csv_path = out_dir / "blend_oracle_readings_snapshot.csv"
    top_accounts_csv_path = out_dir / "blend_top_accounts_snapshot.csv"
    top_accounts_summary_csv_path = out_dir / "blend_top_accounts_summary.csv"
    json_path = out_dir / "blend_pool_snapshot.json"
    fields = list(output_rows[0].keys()) if output_rows else [
        "pool_address", "blend_version", "discovery_source", "seed_status", "activity_indexed", "pool_name",
        "oracle_address", "pool_status", "pool_admin", "tvl_usd", "borrowed_usd",
        "utilization_pct", "tvl_lower_bound", "borrowed_lower_bound", "priced_reserve_count",
        "reserve_count", "omitted_reserves", "as_of_ledger",
        "stale_flag", "degraded_flag", "oracle_wasm_hash", "oracle_wasm_size_bytes",
        "oracle_exports", "oracle_ttl_state", "reserve_read_status", "source_url"
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)
    reserve_fields = list(reserve_rows[0].keys()) if reserve_rows else [
        "pool_address", "blend_version", "oracle_address", "asset", "asset_code", "asset_name",
        "asset_type", "asset_issuer", "asset_contract_id", "asset_price_usd", "asset_price_stale", "decimals",
        "supplied_base_units", "borrowed_base_units", "supplied_usd", "borrowed_usd",
        "price_usd", "price_stale", "price_basis", "collateral_factor", "config_decimals",
        "liability_factor", "reserve_enabled", "supply_cap_base_units", "last_update", "archived"
    ]
    with reserves_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=reserve_fields)
        writer.writeheader()
        writer.writerows(reserve_rows)

    asset_fields = list(asset_rows[0].keys()) if asset_rows else [
        "asset", "asset_code", "asset_name", "asset_type", "asset_issuer", "asset_contract_id",
        "asset_decimals", "asset_price_usd", "asset_price_stale", "asset_read_status", "source_url"
    ]
    with assets_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=asset_fields)
        writer.writeheader()
        writer.writerows(asset_rows)

    oracle_fields = list(oracle_rows[0].keys()) if oracle_rows else [
        "oracle_address", "wasm_hash", "size_bytes", "exports", "source_note",
        "ttl_state", "version_count", "first_version_ledger", "latest_version_ledger",
        "history_hashes", "latest_history_matches_current", "wasm_read_status",
        "history_read_status", "source_url"
    ]
    with oracles_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=oracle_fields)
        writer.writeheader()
        writer.writerows(oracle_rows)

    reading_fields = list(oracle_reading_rows[0].keys()) if oracle_reading_rows else [
        "asset_contract_or_id", "source", "oracle_contract_id", "asset", "quote",
        "price", "price_raw", "decimals", "timestamp", "observer", "mapped", "confidence"
    ]
    with oracle_readings_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=reading_fields)
        writer.writeheader()
        writer.writerows(oracle_reading_rows)

    top_fields = list(top_account_rows[0].keys()) if top_account_rows else [
        "pool_address", "side", "asset", "rank", "account", "tokens", "amount", "value_usd",
        "usd_reason", "share_of_reserve", "last_modified_ledger", "rank_lower_bound", "decimals", "raw_record_json"
    ]
    with top_accounts_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=top_fields)
        writer.writeheader()
        writer.writerows(top_account_rows)
    top_summary_fields = list(top_account_summary_rows[0].keys()) if top_account_summary_rows else [
        "pool_address", "side", "asset", "ranking", "accounts", "lower_bound", "as_of_ledger",
        "excluded_json", "unattributed_json", "note", "read_status", "source_url"
    ]
    with top_accounts_summary_csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=top_summary_fields)
        writer.writeheader()
        writer.writerows(top_account_summary_rows)

    report = {
        "generated_at": stamp,
        "mode": "read-only HTTP GET",
        "api_bases_tried": bases,
        "inventory_completeness": "partial_activity_index_plus_seeded_pools",
        "critical_limitations": [
            "The public API documents /v1/lending/pools as pools seen in the trailing seven-day auction stream; it is not a complete factory inventory.",
            "Blend V1 and V2 are combined in protocol-level aggregates; the pool list does not itself prove factory/version lineage.",
            "A failed or missing reserves response is not evidence that a pool is empty, frozen, or deleted.",
            "The legacy V2 CSV is a third-party historical seed list; V2.1 pool discovery remains independently incomplete.",
            "No transactions, signatures, or state-changing calls are made."
        ],
        "protocol_aggregates": calls["protocols"],
        "activity_directory": calls["pool_directory"],
        "known_and_discovered_pool_count": len(output_rows),
        "activity_indexed_blend_pool_count": sum(1 for row in discovered if isinstance(row, dict) and row.get("protocol") == "blend"),
        "pools": per_pool,
        "assets": asset_details,
        "oracles": oracle_details,
        "oracle_readings": oracle_readings,
        "top_accounts": top_account_payloads,
        "errors": errors,
        "artifacts": {"pools_csv": str(csv_path), "reserves_csv": str(reserves_csv_path), "assets_csv": str(assets_csv_path), "oracles_csv": str(oracles_csv_path), "oracle_readings_csv": str(oracle_readings_csv_path), "top_accounts_csv": str(top_accounts_csv_path), "top_accounts_summary_csv": str(top_accounts_summary_csv_path), "json": str(json_path)},
    }
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "generated_at": stamp,
        "pool_count": len(output_rows),
        "directory_request_ok": directory_source is not None,
        "protocol_request_ok": protocol_source is not None,
        "errors": len(errors),
        "csv": str(csv_path),
        "reserves_csv": str(reserves_csv_path),
        "assets_csv": str(assets_csv_path),
        "oracles_csv": str(oracles_csv_path),
        "oracle_readings_csv": str(oracle_readings_csv_path),
        "top_accounts_csv": str(top_accounts_csv_path),
        "top_accounts_summary_csv": str(top_accounts_summary_csv_path),
        "json": str(json_path),
    }, indent=2))
    return 0 if directory_source or protocol_source else 2


if __name__ == "__main__":
    sys.exit(main())
