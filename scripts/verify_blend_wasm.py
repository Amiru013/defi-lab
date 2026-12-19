#!/usr/bin/env python3
"""Compare read-only Soroban contract instance WASM hashes with public release WASM assets."""
import argparse
import hashlib
import json
from pathlib import Path

import requests

REPO = "blend-capital/blend-contracts-v2"
TAG = "v2.0.0_pool_cli22.0.1"
ASSET_NAME = "pool_v2.0.0.wasm"
POOL = "CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", default="artifacts/soroban-oracle-config/soroban_oracle_config.json")
    parser.add_argument("--out", default="artifacts/soroban-oracle-config/wasm-verification.json")
    args = parser.parse_args()
    result = {
        "pool": POOL,
        "release_repository": REPO,
        "release_tag": TAG,
        "asset_name": ASSET_NAME,
        "mode": "read-only hash comparison; no transaction submission",
    }
    try:
        snapshot = json.loads(Path(args.snapshot).read_text())
        record = next((x for x in snapshot.get("contracts", []) if x.get("contract_address") == POOL), None)
        instance = (record or {}).get("contract_instance") or {}
        deployed_hash = instance.get("wasm_hash")
        result["deployed_wasm_hash"] = deployed_hash
        if not deployed_hash:
            raise RuntimeError("Pool contract instance WASM hash was not present in the Soroban snapshot")

        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        release_url = f"https://api.github.com/repos/{REPO}/releases/tags/{TAG}"
        asset_url = f"https://github.com/{REPO}/releases/download/{TAG}/{ASSET_NAME}"
        try:
            release_response = requests.get(release_url, headers=headers, timeout=30)
            release_response.raise_for_status()
            release = release_response.json()
            asset = next((x for x in release.get("assets", []) if x.get("name") == ASSET_NAME), None)
            if not asset:
                raise RuntimeError(f"Release asset {ASSET_NAME} was not found in release metadata")
            asset_url = asset["browser_download_url"]
            result["release_asset_size"] = asset.get("size")
        except Exception as metadata_error:
            # GitHub API rate limits must not prevent a direct public release download.
            result["release_metadata_fallback"] = str(metadata_error)
        result["release_asset_url"] = asset_url
        binary_response = requests.get(asset_url, timeout=60)
        binary_response.raise_for_status()
        release_hash = hashlib.sha256(binary_response.content).hexdigest()
        result["release_wasm_hash"] = release_hash
        result["match"] = release_hash.lower() == deployed_hash.lower()
        result["status"] = "MATCH" if result["match"] else "MISMATCH"
    except Exception as exc:
        result["status"] = "UNVERIFIED"
        result["error"] = str(exc)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
