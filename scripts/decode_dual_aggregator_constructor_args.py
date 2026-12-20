#!/usr/bin/env python3
"""Read verified Chainlink DualAggregator constructor arguments via Routescan.

No transactions are sent. The constructor's secondaryProxy, cutoffTime and
maxSyncIterations are decoded from verified contract metadata, then compared
with Aave's cached standard and configured SVR proxy addresses.
"""
import argparse
import json
import os
import time
from pathlib import Path

import requests


def word(args_hex, index):
    start = index * 64
    part = args_hex[start:start + 64]
    if len(part) != 64:
        raise ValueError(f"constructor argument word {index} missing")
    return part


def as_address(word_hex):
    return "0x" + word_hex[-40:].lower()


def decode_constructor_args(value):
    raw = (value or "").removeprefix("0x").lower()
    if len(raw) < 10 * 64:
        raise ValueError(f"constructor arguments too short: {len(raw)} hex chars")
    words = [word(raw, i) for i in range(10)]
    cutoff = int(words[8], 16)
    max_sync = int(words[9], 16)
    description_offset = int(words[6], 16)
    description = None
    if description_offset + 64 <= len(raw) // 2:
        offset = description_offset * 2
        length = int(raw[offset:offset + 64], 16)
        payload = raw[offset + 64:offset + 64 + length * 2]
        try:
            description = bytes.fromhex(payload).decode("utf-8", errors="replace")
        except Exception:
            description = None
    min_answer = int(words[1], 16)
    if min_answer >= 1 << 191:
        min_answer -= 1 << 192
    max_answer = int(words[2], 16)
    if max_answer >= 1 << 191:
        max_answer -= 1 << 192
    return {
        "link_token": as_address(words[0]),
        "min_answer": min_answer,
        "max_answer": max_answer,
        "billing_access_controller": as_address(words[3]),
        "requester_access_controller": as_address(words[4]),
        "decimals": int(words[5], 16),
        "description": description,
        "secondary_proxy": as_address(words[7]),
        "cutoff_time_seconds": cutoff,
        "max_sync_iterations": max_sync,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace-json", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    trace = json.loads(Path(args.trace_json).read_text(encoding="utf-8"))
    rows = trace.get("asset_feed_rows", [])
    grouped = {}
    for row in rows:
        version = str(row.get("svr_aggregator_type_and_version") or "")
        if not version.startswith("DualAggregator"):
            continue
        aggregator = str(row.get("svr_proxy_aggregator") or "").lower()
        if not aggregator or aggregator == "0x" + "0" * 40:
            continue
        key = (int(row["chain_id"]), aggregator)
        item = grouped.setdefault(key, {
            "chain_id": int(row["chain_id"]),
            "aggregator": aggregator,
            "type_and_version": version,
            "assets": [],
            "standard_proxy_candidates": set(),
            "svr_proxy_candidates": set(),
            "svr_round_ages_seconds": [],
        })
        item["assets"].append({
            "symbol": row.get("symbol"),
            "asset": row.get("asset"),
            "cached_standard_feed": row.get("cached_standard_feed"),
            "svr_feed_expected": row.get("svr_feed_expected"),
            "svr_round_age_seconds": (row.get("svr_round") or {}).get("age_seconds"),
        })
        standard = str(row.get("cached_standard_feed") or "").lower()
        svr = str(row.get("svr_feed_expected") or "").lower()
        if standard and standard != "0x" + "0" * 40:
            item["standard_proxy_candidates"].add(standard)
        if svr and svr != "0x" + "0" * 40:
            item["svr_proxy_candidates"].add(svr)
        age = (row.get("svr_round") or {}).get("age_seconds")
        if age is not None:
            item["svr_round_ages_seconds"].append(int(age))

    results = []
    for (chain_id, aggregator), item in sorted(grouped.items()):
        explorer_candidates = {
            1: [
                ("https://api.routescan.io/v2/network/mainnet/evm/1/etherscan/api", "ROUTESCAN_API_KEY"),
                ("https://eth.blockscout.com/api", None),
            ],
            8453: [
                ("https://api.basescan.org/api", "BASESCAN_API_KEY"),
                ("https://base.blockscout.com/api", None),
                ("https://api.etherscan.io/v2/api", "ETHERSCAN_API_KEY"),
            ],
            42161: [
                ("https://api.arbiscan.io/api", "ARBISCAN_API_KEY"),
                ("https://arbitrum.blockscout.com/api", None),
                ("https://api.etherscan.io/v2/api", "ETHERSCAN_API_KEY"),
            ],
        }
        candidates = explorer_candidates.get(
            chain_id, [("https://api.etherscan.io/v2/api", "ETHERSCAN_API_KEY")]
        )
        record = {
            "chain_id": chain_id,
            "aggregator": aggregator,
            "type_and_version": item["type_and_version"],
            "assets": item["assets"],
            "standard_proxy_candidates": sorted(item["standard_proxy_candidates"]),
            "svr_proxy_candidates": sorted(item["svr_proxy_candidates"]),
            "svr_round_ages_seconds": item["svr_round_ages_seconds"],
            "source_api": None,
            "retrieved_at_unix": int(time.time()),
        }
        try:
            source = None
            attempts = []
            for network, key_env in candidates:
                params = {
                    "module": "contract",
                    "action": "getsourcecode",
                    "address": aggregator,
                }
                api_key = (os.getenv(key_env) or os.getenv("ETHERSCAN_API_KEY")) if key_env else None
                if api_key:
                    params["apikey"] = api_key
                if network == "https://api.etherscan.io/v2/api":
                    params["chainid"] = str(chain_id)
                try:
                    response = requests.get(network, params=params, timeout=20)
                    response.raise_for_status()
                    payload = response.json()
                    result = payload.get("result")
                    if payload.get("status") == "1" and isinstance(result, list) and result:
                        candidate_source = result[0]
                        candidate_constructor = (
                            candidate_source.get("ConstructorArguments")
                            or candidate_source.get("constructorArguments")
                            or ""
                        )
                        if candidate_constructor:
                            source = candidate_source
                            record["source_api"] = network
                            record["constructor_arguments_hex_length"] = len(candidate_constructor)
                            break
                        attempts.append(f"{network}: verified source returned no constructor arguments")
                    else:
                        attempts.append(
                            f"{network}: status={payload.get('status')} message={payload.get('message')}"
                        )
                except Exception as exc:
                    attempts.append(f"{network}: {type(exc).__name__}: {exc}")
            if source is None:
                raise RuntimeError("; ".join(attempts) or "No explorer returned verified constructor metadata")
            constructor_hex = source.get("ConstructorArguments") or source.get("constructorArguments") or ""
            decoded = decode_constructor_args(constructor_hex)
            decoded["secondary_proxy_matches_standard"] = decoded["secondary_proxy"] in item["standard_proxy_candidates"]
            decoded["secondary_proxy_matches_svr"] = decoded["secondary_proxy"] in item["svr_proxy_candidates"]
            decoded["secondary_proxy_match_classification"] = (
                "cached_standard_feed" if decoded["secondary_proxy_matches_standard"]
                else "aave_svr_feed_proxy" if decoded["secondary_proxy_matches_svr"]
                else "not_matched_to_aave_cached_or_svr_proxy"
            )
            ages = item["svr_round_ages_seconds"]
            decoded["max_sampled_proxy_round_age_seconds"] = max(ages) if ages else None
            decoded["max_sampled_proxy_round_age_exceeds_cutoff"] = (
                max(ages) > decoded["cutoff_time_seconds"] if ages else None
            )
            decoded["round_age_interpretation"] = (
                "Age is from latestRoundData through the Aave SVR proxy; DualAggregator may select a primary or secondary round, so this is not a direct measurement of secondary-report age."
            )
            record.update({
                "status": "decoded",
                "contract_name": source.get("ContractName"),
                "compiler_version": source.get("CompilerVersion"),
                "constructor_arguments": decoded,
                "explorer_attempts": attempts,
            })
        except Exception as e:
            record.update({"status": "unresolved", "error": str(e)})
        record["standard_proxy_candidates"] = sorted(item["standard_proxy_candidates"])
        record["svr_proxy_candidates"] = sorted(item["svr_proxy_candidates"])
        results.append(record)

    output = {
        "source": "Routescan for Ethereum; BaseScan/Arbiscan with Blockscout and Etherscan V2 fallbacks for Base/Arbitrum",
        "read_only": True,
        "dual_aggregators": results,
        "summary": {
            "aggregators": len(results),
            "decoded": sum(x.get("status") == "decoded" for x in results),
            "unresolved": sum(x.get("status") != "decoded" for x in results),
        },
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output["summary"], indent=2))


if __name__ == "__main__":
    main()
