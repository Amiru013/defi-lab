#!/usr/bin/env python3
"""Enrich the read-only oracle feed inventory with Chainlink reference-directory metadata.

The directory is a machine-readable mirror of Chainlink's published feed-address
tables. Exact proxy-address matches only; adapters and unknown feeds remain unresolved.
No transactions or write operations are made against public networks.
"""
from __future__ import annotations
import argparse, csv, json, time
from datetime import datetime, timezone
from pathlib import Path
import requests

NETWORK_FILES = {
    1: "mainnet",
    10: "ethereum-mainnet-optimism-1",
    56: "bsc-mainnet",
    137: "matic-mainnet",
    8453: "ethereum-mainnet-base-1",
    42161: "ethereum-mainnet-arbitrum-1",
}
BASE = "https://reference-data-directory.vercel.app/feeds-{network}.json"
HEADERS = {"User-Agent": "defi-lab-readonly-research/1.0"}

def utcnow():
    return datetime.now(timezone.utc).isoformat()

def records(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("feeds", "data", "results"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
        # Some directory builds use an address-keyed mapping.
        if all(isinstance(v, dict) for v in payload.values()):
            return [dict(v, proxyAddress=v.get("proxyAddress") or k)
                    for k, v in payload.items()]
    raise ValueError("Unrecognized feed directory JSON shape")

def norm_address(value):
    if not isinstance(value, str):
        return None
    value = value.strip().lower()
    return value if len(value) == 42 and value.startswith("0x") else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="artifacts/oracles/feed_configuration_registry_seed_2026-12-20.json")
    ap.add_argument("--out-dir", default="artifacts/oracles")
    ap.add_argument("--timeout", type=int, default=30)
    args = ap.parse_args()
    source = Path(args.input)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = json.loads(source.read_text(encoding="utf-8"))
    feeds = data.get("feeds") or []
    session = requests.Session()
    session.headers.update(HEADERS)
    directory_status = {}
    index = {}
    for chain_id in sorted({int(x["chain_id"]) for x in feeds}):
        network = NETWORK_FILES.get(chain_id)
        if not network:
            directory_status[str(chain_id)] = {"status": "unsupported_network"}
            continue
        url = BASE.format(network=network)
        try:
            response = session.get(url, timeout=args.timeout)
            response.raise_for_status()
            payload = response.json()
            items = records(payload)
            matches = {}
            for item in items:
                address = norm_address(item.get("proxyAddress") or item.get("proxy_address"))
                if address:
                    matches[address] = item
            index[chain_id] = matches
            directory_status[str(chain_id)] = {
                "status": "success", "network_file": network, "url": url,
                "records": len(items), "proxy_addresses": len(matches),
                "retrieved_at": utcnow(),
            }
        except Exception as exc:
            index[chain_id] = {}
            directory_status[str(chain_id)] = {
                "status": "error", "network_file": network, "url": url,
                "error": f"{type(exc).__name__}: {exc}", "retrieved_at": utcnow(),
            }

    matched = 0
    for feed in feeds:
        chain_id = int(feed["chain_id"])
        address = norm_address(feed.get("address"))
        item = index.get(chain_id, {}).get(address) if address else None
        if item:
            heartbeat = item.get("heartbeat")
            threshold = item.get("threshold")
            try:
                heartbeat = int(heartbeat) if heartbeat is not None else None
            except (TypeError, ValueError):
                heartbeat = None
            feed.update({
                "directory_name": item.get("name"),
                "directory_category": item.get("feedCategory") or item.get("category"),
                "directory_proxy_address": item.get("proxyAddress") or item.get("proxy_address"),
                "heartbeat_seconds": heartbeat,
                "deviation_threshold_pct": threshold,
                "directory_source_url": directory_status[str(chain_id)].get("url"),
                "directory_retrieved_at": directory_status[str(chain_id)].get("retrieved_at"),
                "configuration_status": "exact_proxy_match" if heartbeat is not None and threshold is not None
                    else "proxy_matched_parameters_incomplete",
            })
            matched += 1
        else:
            feed.setdefault("heartbeat_seconds", None)
            feed.setdefault("deviation_threshold_pct", None)
            feed["configuration_status"] = "unresolved_no_exact_proxy_match"
    data["registry_enriched_at"] = utcnow()
    data["directory_provenance"] = {
        "provider": "Chainlink Reference Data Directory mirror",
        "base_url": "https://reference-data-directory.vercel.app/",
        "official_docs": "https://docs.chain.link/docs/reference-contracts",
        "semantics": "Exact proxyAddress matches only; heartbeat/deviation are feed-specific and network-specific.",
        "network_status": directory_status,
    }
    data["summary"].update({
        "exact_proxy_matches": matched,
        "unresolved_or_incomplete": len(feeds) - matched,
        "heartbeat_resolved": sum(x.get("heartbeat_seconds") is not None for x in feeds),
        "deviation_resolved": sum(x.get("deviation_threshold_pct") is not None for x in feeds),
    })
    json_path = out / "feed_configuration_registry.json"
    csv_path = out / "feed_configuration_registry.csv"
    json_path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    fields = sorted({k for x in feeds for k in x})
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(feeds)
    print(json.dumps({"feeds": len(feeds), "summary": data["summary"],
                      "network_status": directory_status,
                      "json": str(json_path), "csv": str(csv_path)}, indent=2))

if __name__ == "__main__":
    main()
