#!/usr/bin/env python3
"""Reproduce Reflector Node v0.13.2 getMedianPrice behavior from source."""
import json
from pathlib import Path


def median(values):
    mid = len(values) // 2
    if len(values) % 2:
        return values[mid]
    return (values[mid - 1] + values[mid]) // 2


def get_median_price(values):
    values = [int(v) for v in values if int(v) > 0]
    if not values:
        return None
    values.sort()
    result = median(values)
    original_len = len(values)
    filtered = []
    for value in values:
        scaled_ratio = 100 - (100 * value // result)
        if abs(scaled_ratio) <= 4:
            filtered.append(value)
    if len(filtered) != original_len and len(filtered) > 1:
        result = median(filtered)
    return result


CASES = {
    "five_sources_one_outlier": [1_000_000, 1_000_000, 1_000_000, 1_000_000, 1_500_000],
    "five_sources_three_shifted": [1_000_000, 1_000_000, 1_500_000, 1_500_000, 1_500_000],
    "three_sources_two_shifted": [1_000_000, 1_500_000, 1_500_000],
    "two_sources_diverge_over_4pct": [1_000_000, 1_200_000],
    "one_source_only": [1_500_000],
    "five_sources_all_agree": [1_000_000] * 5,
    "no_sources": [],
}


def main():
    results = []
    for name, values in CASES.items():
        results.append({
            "scenario": name,
            "input_prices_scaled": values,
            "result_scaled": get_median_price(values),
            "result_usd": (get_median_price(values) / 1_000_000) if get_median_price(values) is not None else None,
        })
    output = {
        "source": "reflector-network/reflector-node v0.13.2 src/utils/price-utils.js",
        "mode": "local deterministic reproduction; no external calls or transaction submission",
        "min_provider_quorum_enforced": False,
        "results": results,
    }
    path = Path("artifacts/soroban-oracle-config/reflector-cex-median-edge-cases.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
