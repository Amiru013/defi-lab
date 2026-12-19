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

    output_rows = []
    per_pool = {}
    for address, meta in sorted(seeded.items()):
        path = "/v1/lending/pools/" + quote(address, safe="") + "/reserves"
        payload, source, request_errors = get_json(session, bases, path, args.timeout)
        errors.extend(request_errors)
        per_pool[address] = {"source": source, "errors": request_errors, "data": payload}
        body = unwrap(payload) if payload is not None else {}
        if not isinstance(body, dict):
            body = {}
        summary = body.get("summary") if isinstance(body.get("summary"), dict) else body
        reserves = body.get("reserves")
        if not isinstance(reserves, list):
            reserves = body.get("data", {}).get("reserves", []) if isinstance(body.get("data"), dict) else []
        directory_summary = meta.get("directory_summary", {})
        output_rows.append({
            "pool_address": address,
            "blend_version": meta.get("blend_version", "unknown"),
            "discovery_source": meta.get("discovery_source", "unknown"),
            "seed_status": meta.get("seed_status", "unknown"),
            "pool_name": body.get("name") or directory_summary.get("name", ""),
            "tvl_usd": summary.get("tvl_usd", ""),
            "borrowed_usd": summary.get("borrowed_usd", ""),
            "utilization_pct": summary.get("utilization_pct", ""),
            "reserve_count": summary.get("reserve_count", len(reserves) if isinstance(reserves, list) else ""),
            "reserve_read_status": "ok" if source else "unavailable",
            "source_url": source.get("url", "") if source else "",
        })

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "blend_pool_snapshot.csv"
    json_path = out_dir / "blend_pool_snapshot.json"
    fields = list(output_rows[0].keys()) if output_rows else [
        "pool_address", "blend_version", "discovery_source", "seed_status", "pool_name",
        "tvl_usd", "borrowed_usd", "utilization_pct", "reserve_count",
        "reserve_read_status", "source_url"
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)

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
        "pools": per_pool,
        "errors": errors,
        "artifacts": {"csv": str(csv_path), "json": str(json_path)},
    }
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "generated_at": stamp,
        "pool_count": len(output_rows),
        "directory_request_ok": directory_source is not None,
        "protocol_request_ok": protocol_source is not None,
        "errors": len(errors),
        "csv": str(csv_path),
        "json": str(json_path),
    }, indent=2))
    return 0 if directory_source or protocol_source else 2


if __name__ == "__main__":
    sys.exit(main())
