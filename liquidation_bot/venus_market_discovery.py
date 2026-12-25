#!/usr/bin/env python3
"""Read-only Venus market discovery. Does not enumerate borrowers or execute liquidations."""
from __future__ import annotations
import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
import requests

BASE = "https://api.venus.io"
CHAINS = [56, 1, 42161]
HEADERS = {"User-Agent": "defi-lab-liquidation-research/0.1", "Accept": "application/json"}


def get_json(session: requests.Session, path: str, params: dict, retries: int = 3):
    errors = []
    url = BASE + path
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, params=params, headers=HEADERS, timeout=(10, 45))
            if response.status_code == 429:
                wait = min(int(response.headers.get("Retry-After", "15")), 60)
                errors.append({"attempt": attempt, "status": 429, "error": "rate limited", "retry_after": wait})
                if attempt < retries:
                    time.sleep(wait)
                    continue
            response.raise_for_status()
            return response.json(), errors, response.url
        except Exception as exc:
            errors.append({"attempt": attempt, "status": getattr(getattr(exc, "response", None), "status_code", None),
                           "error": str(exc), "url": url})
            if attempt < retries:
                time.sleep(2 ** (attempt - 1))
    return None, errors, url


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chains", default="56,1,42161", help="Comma-separated chain IDs")
    parser.add_argument("--out-dir", default="artifacts/liquidation/venus")
    args = parser.parse_args()
    chains = [int(x.strip()) for x in args.chains.split(",") if x.strip()]
    stamp = datetime.now(timezone.utc).isoformat()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    report = {
        "checked_at": stamp, "api_base": BASE, "mode": "READ_ONLY_MARKET_DISCOVERY",
        "chains": {}, "limitations": [
            "Venus API exposes indexed market and pool data, not account positions.",
            "Market discovery is not borrower discovery and does not establish liquidation eligibility.",
            "Verify all candidate accounts with block-pinned VenusLens/Comptroller RPC reads.",
            "Legacy/retired pools must not be assumed liquidatable; verify live deployment lifecycle and restrictions."
        ]
    }
    failures = []
    for chain_id in chains:
        pools, pool_errors, pool_url = get_json(session, "/pools", {"chainId": str(chain_id)})
        markets, market_errors, market_url = get_json(
            session, "/markets", {"chainId": str(chain_id), "limit": 200, "page": 0},
        )
        failures.extend([{"chain_id": chain_id, "endpoint": "pools", **e} for e in pool_errors])
        failures.extend([{"chain_id": chain_id, "endpoint": "markets", **e} for e in market_errors])
        report["chains"][str(chain_id)] = {
            "pools_status": "success" if pools is not None else "failed",
            "markets_status": "success" if markets is not None else "failed",
            "pools_source": pool_url, "markets_source": market_url,
            "pools_response": pools, "markets_response": markets,
        }
    report["failures"] = failures
    report["status"] = "success" if all(
        v["pools_status"] == "success" and v["markets_status"] == "success"
        for v in report["chains"].values()
    ) else ("partial" if any(v["pools_status"] == "success" or v["markets_status"] == "success"
                             for v in report["chains"].values()) else "failed")
    target = out / "venus_market_discovery.json"
    target.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "chains"}, indent=2))
    print(f"saved={target}")
    return 0 if report["status"] in ("success", "partial") else 2


if __name__ == "__main__":
    raise SystemExit(main())
