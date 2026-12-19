#!/usr/bin/env python3
"""Compare read-only Soroban contract instance WASM hashes with public release WASM assets."""
import argparse
import hashlib
import json
from pathlib import Path

import requests

CHECKS = [
    {
        "label": "Blend Fixed V2.1 pool",
        "address": "CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO",
        "repository": "blend-capital/blend-contracts-v2",
        "tag": "v2.0.0_pool_cli22.0.1",
        "asset": "pool_v2.0.0.wasm",
    },
    {
        "label": "Blend V2.1 pool factory",
        "address": "CACUXRNBUFV7BFPKUDLVJFQI6H7EHHNSJPOFJSCWJCYUUYMORM6C63AL",
        "repository": "blend-capital/blend-contracts-v2",
        "tag": "v2.0.0_pool-factory_cli22.0.1",
        "asset": "pool-factory_v2.0.0.wasm",
    },
    {
        "label": "Blend V2.1 backstop",
        "address": "CCS4AZ5ORM6VLLPJTJUFRNXWBMHOO3L5WHHRPL2ZMILE35ZDMQFHOQMJ",
        "repository": "blend-capital/blend-contracts-v2",
        "tag": "v2.0.0_backstop_cli22.0.1",
        "asset": "backstop_v2.0.0.wasm",
    },
    {
        "label": "Blend Fixed V2.1 oracle aggregator",
        "address": "CCVTVW2CVA7JLH4ROQGP3CU4T3EXVCK66AZGSM4MUQPXAI4QHCZPOATS",
        "repository": "blend-capital/oracle-aggregator",
        "tag": "v2.0.0_oracle-aggregator_cli22.0.1",
        "asset": "oracle-aggregator_v2.0.0.wasm",
    },
]


def verify_one(snapshot, spec):
    result = {
        "label": spec["label"],
        "contract_address": spec["address"],
        "release_repository": spec["repository"],
        "release_tag": spec["tag"],
        "asset_name": spec["asset"],
    }
    record = next((x for x in snapshot.get("contracts", []) if x.get("contract_address") == spec["address"]), None)
    instance = (record or {}).get("contract_instance") or {}
    deployed_hash = instance.get("wasm_hash")
    result["deployed_wasm_hash"] = deployed_hash
    if not deployed_hash:
        result.update(status="UNVERIFIED", error="Contract instance WASM hash was not present in the Soroban snapshot")
        return result

    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    release_url = f"https://api.github.com/repos/{spec['repository']}/releases/tags/{spec['tag']}"
    asset_url = f"https://github.com/{spec['repository']}/releases/download/{spec['tag']}/{spec['asset']}"
    try:
        release_response = requests.get(release_url, headers=headers, timeout=30)
        release_response.raise_for_status()
        release = release_response.json()
        asset = next((x for x in release.get("assets", []) if x.get("name") == spec["asset"]), None)
        if not asset:
            raise RuntimeError(f"Release asset {spec['asset']} was not found in release metadata")
        asset_url = asset["browser_download_url"]
        result["release_asset_size"] = asset.get("size")
    except Exception as metadata_error:
        # GitHub API rate limits must not prevent a direct public release download.
        result["release_metadata_fallback"] = str(metadata_error)

    result["release_asset_url"] = asset_url
    try:
        binary_response = requests.get(asset_url, timeout=60)
        binary_response.raise_for_status()
        release_hash = hashlib.sha256(binary_response.content).hexdigest()
        result["release_wasm_hash"] = release_hash
        result["match"] = release_hash.lower() == deployed_hash.lower()
        result["status"] = "MATCH" if result["match"] else "MISMATCH"
    except Exception as exc:
        result.update(status="UNVERIFIED", error=str(exc))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", default="artifacts/soroban-oracle-config/soroban_oracle_config.json")
    parser.add_argument("--out", default="artifacts/soroban-oracle-config/wasm-verification.json")
    args = parser.parse_args()
    snapshot = json.loads(Path(args.snapshot).read_text())
    checks = [verify_one(snapshot, spec) for spec in CHECKS]
    overall = "MATCH" if all(x["status"] == "MATCH" for x in checks) else (
        "MISMATCH" if any(x["status"] == "MISMATCH" for x in checks) else "UNVERIFIED"
    )
    result = {
        "generated_from": args.snapshot,
        "mode": "read-only hash comparison; no transaction submission",
        "overall_status": overall,
        "checks": checks,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
