#!/usr/bin/env python3
"""Read-only Morpho Blue sUSDS/USDT borrower health snapshot.

Uses Morpho's public indexed API for borrower balances and a public Ethereum RPC
for the live oracle price/token decimals. No signing or state-changing calls.
"""
import csv
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from eth_hash.auto import keccak
from decimal import Decimal, getcontext
from pathlib import Path

getcontext().prec = 70
MARKET_ID = "0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96"
MORPHO_API = "https://api.morpho.org/v0/blue/markets/1%3A" + MARKET_ID
ORACLE = "0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C"
MORPHO = "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb"
COLLATERAL = "0xa3931d71877c0e7a3148cb7eb4463524fec27fbd"
LOAN = "0xdac17f958d2ee523a2206206994597c13d831ec7"
LLTV = 965_000_000_000_000_000
ORACLE_SCALE = Decimal(10) ** 36
WAD = Decimal(10) ** 18
RPCS = [
    "https://eth.drpc.org",
    "https://1rpc.io/eth",
    "https://ethereum-rpc.publicnode.com",
    "https://eth-mainnet.public.blastapi.io",
    "https://eth.llamarpc.com",
    "https://cloudflare-eth.com",
]

def get_json(url):
    req = urllib.request.Request(url, headers={"accept": "application/json", "user-agent": "defi-lab-readonly-research/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())

def rpc_call(url, method, params):
    body = json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    req = urllib.request.Request(url, data=body, headers={"content-type":"application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
    if "error" in data:
        raise RuntimeError(str(data["error"]))
    return data["result"]

def eth_call(url, to, data, block="latest"):
    result = rpc_call(url, "eth_call", [{"to":to,"data":data}, block])
    return int(result, 16)

def main():
    out = Path("reports")
    out.mkdir(exist_ok=True)
    pages, cursor, seen_cursors = [], None, set()
    while True:
        qs = {"limit":"1000"}
        if cursor:
            qs["cursor"] = cursor
        url = MORPHO_API + "/borrow-positions?" + urllib.parse.urlencode(qs)
        page = get_json(url)
        rows = page.get("data")
        if not isinstance(rows, list):
            raise RuntimeError("Unexpected Morpho API response: missing data[]")
        pages.append(page)
        cursor = page.get("cursor")
        if not cursor:
            break
        if cursor in seen_cursors:
            raise RuntimeError("Repeated pagination cursor; aborting to avoid duplicate/infinite walk")
        seen_cursors.add(cursor)
        if len(pages) > 100:
            raise RuntimeError("Unexpectedly large pagination walk; stopping safely")

    positions = {}
    index_blocks = set()
    for page in pages:
        if page.get("last_indexed_block") is not None:
            index_blocks.add(int(page["last_indexed_block"]))
        for p in page["data"]:
            addr = p.get("borrower_address", "").lower()
            if not addr:
                continue
            if p.get("market_id", "").lower() != MARKET_ID.lower():
                raise RuntimeError("API returned a row for a different market")
            positions[addr] = p

    rpc_used, latest_block, price, coll_dec, loan_dec = None, None, None, None, None
    errors = []
    for rpc in RPCS:
        try:
            chain_id = int(rpc_call(rpc, "eth_chainId", []), 16)
            if chain_id != 1:
                raise RuntimeError(f"wrong chain id {chain_id}")
            latest_block = int(rpc_call(rpc, "eth_blockNumber", []), 16)
            price_selector = "0x" + keccak(b"price()")[:4].hex()
            price = eth_call(rpc, ORACLE, price_selector)
            coll_dec = eth_call(rpc, COLLATERAL, "0x313ce567")
            loan_dec = eth_call(rpc, LOAN, "0x313ce567")
            if price <= 0 or coll_dec > 36 or loan_dec > 36:
                raise RuntimeError("invalid oracle price or token decimals")
            rpc_used = rpc
            break
        except Exception as exc:
            errors.append({"rpc":rpc,"error":str(exc)[:400]})
    if not rpc_used:
        raise RuntimeError("All RPCs failed: " + json.dumps(errors))

    # Verify each indexed borrower's raw position fields directly against Morpho Blue
    # at the exact RPC block used for the oracle price.
    position_selector = "0x" + keccak(b"position(bytes32,address)")[:4].hex()
    onchain_verified = 0
    onchain_mismatches = []
    onchain_positions = {}
    block_tag = hex(latest_block)
    for addr, p in positions.items():
        calldata = position_selector + MARKET_ID[2:] + addr[2:].rjust(64, "0")
        raw = rpc_call(rpc_used, "eth_call", [{"to": MORPHO, "data": calldata}, block_tag])
        payload = bytes.fromhex(raw[2:])
        if len(payload) < 96:
            raise RuntimeError(f"Malformed Morpho position() response for {addr}")
        supply_shares = int.from_bytes(payload[0:32], "big")
        borrow_shares = int.from_bytes(payload[32:64], "big")
        collateral_raw = int.from_bytes(payload[64:96], "big")
        api_borrow_shares = int(p.get("borrow_shares", "0"))
        api_collateral = int(p.get("collateral_assets", "0"))
        verified = borrow_shares == api_borrow_shares and collateral_raw == api_collateral
        onchain_positions[addr] = {
            "supply_shares": str(supply_shares),
            "borrow_shares": str(borrow_shares),
            "collateral_assets_raw": str(collateral_raw),
            "verified_against_api": verified
        }
        if verified:
            onchain_verified += 1
        else:
            onchain_mismatches.append({
                "borrower": addr,
                "api_borrow_shares": str(api_borrow_shares),
                "onchain_borrow_shares": str(borrow_shares),
                "api_collateral_raw": str(api_collateral),
                "onchain_collateral_raw": str(collateral_raw)
            })

    index_block = min(index_blocks) if index_blocks else None
    index_block_max = max(index_blocks) if index_blocks else None
    block_lag = latest_block - index_block if index_block is not None else None
    decimals_factor = Decimal(10) ** (coll_dec - loan_dec)
    lltv = Decimal(LLTV) / WAD
    records = []
    for addr, p in positions.items():
        debt = Decimal(p["borrow_assets"])
        collateral = Decimal(p["collateral_assets"])
        if debt <= 0:
            continue
        # Morpho oracle price is scaled to 1e36 and already decimal-normalized.
        max_debt = collateral * Decimal(price) * Decimal(LLTV) / (ORACLE_SCALE * WAD)
        hf = max_debt / debt
        records.append({
            "borrower": addr,
            "onchain_position_verified": onchain_positions[addr]["verified_against_api"],
            "onchain_borrow_shares": onchain_positions[addr]["borrow_shares"],
            "borrow_assets_raw": str(int(debt)),
            "collateral_assets_raw": str(int(collateral)),
            "debt_human": str(debt / (Decimal(10) ** loan_dec)),
            "collateral_human": str(collateral / (Decimal(10) ** coll_dec)),
            "health_factor": str(hf),
            "ltv_ratio": str((Decimal(1) / hf) * lltv),
            "hf_after_minus_0_5pct_price": str(hf * Decimal("0.995")),
            "hf_after_minus_1pct_price": str(hf * Decimal("0.99")),
            "hf_after_minus_2pct_price": str(hf * Decimal("0.98")),
            "crosses_below_1_after_minus_0_5pct": bool(hf >= 1 and hf * Decimal("0.995") < 1),
            "crosses_below_1_after_minus_1pct": bool(hf >= 1 and hf * Decimal("0.99") < 1),
            "crosses_below_1_after_minus_2pct": bool(hf >= 1 and hf * Decimal("0.98") < 1),
        })
    records.sort(key=lambda x: Decimal(x["health_factor"]))
    def count_lt(x):
        return sum(Decimal(r["health_factor"]) < Decimal(x) for r in records)
    def crosses(k):
        return sum(r[k] for r in records)

    summary = {
        "market_id": MARKET_ID,
        "chain_id": 1,
        "market_lltv_wad": str(LLTV),
        "snapshot_type": "latest indexed borrower balances + latest on-chain oracle price; not atomic",
        "rpc": rpc_used,
        "latest_chain_block": latest_block,
        "morpho_api_indexed_block_min": index_block,
        "morpho_api_indexed_block_max": index_block_max,
        "index_block_spread": (index_block_max-index_block) if index_block is not None else None,
        "chain_minus_indexed_block": block_lag,
        "index_lag_warning": bool(block_lag is not None and block_lag > 100),
        "oracle_price_raw_1e36": str(price),
        "collateral_decimals": coll_dec,
        "loan_decimals": loan_dec,
        "borrower_count": len(records),
        "onchain_position_verified_count": onchain_verified,
        "onchain_position_mismatch_count": len(onchain_mismatches),
        "onchain_position_mismatches": onchain_mismatches,
        "total_debt": str(sum(Decimal(r["debt_human"]) for r in records)),
        "total_collateral": str(sum(Decimal(r["collateral_human"]) for r in records)),
        "health_factor_below_1": count_lt("1"),
        "health_factor_below_1_01": count_lt("1.01"),
        "health_factor_below_1_02": count_lt("1.02"),
        "health_factor_below_1_05": count_lt("1.05"),
        "health_factor_below_1_10": count_lt("1.10"),
        "would_cross_below_1_after_price_drop_0_5pct": crosses("crosses_below_1_after_minus_0_5pct"),
        "would_cross_below_1_after_price_drop_1pct": crosses("crosses_below_1_after_minus_1pct"),
        "would_cross_below_1_after_price_drop_2pct": crosses("crosses_below_1_after_minus_2pct"),
        "pagination_pages": len(pages),
        "onchain_verification": "Morpho Blue position(bytes32,address) borrowShares and collateral were read at latest_chain_block and compared with indexed API values.",
        "rpc_failures_before_success": errors,
        "methodology": "HF = collateral_raw * oracle_price_1e36 * LLTV_wad / (1e36 * 1e18 * debt_raw). Borrower balances are Morpho public indexed API values; oracle price and decimals are direct eth_call reads. Counterfactual price shocks are sensitivity analysis only.",
        "limitations": [
            "The public API pagination is not snapshot-isolated; balances can move during the walk.",
            "The API balances are indexed and may lag the latest chain block; see block lag fields.",
            "Oracle price is read at latest, not at each API row's indexed block.",
            "This is a screening snapshot, not an atomic liquidation check. No transaction or liquidation is performed.",
            "A synthetic 0.5/1/2% price shock is not evidence that a production Chainlink feed can be manipulated."
        ]
    }
    (out/"susds-usdt-live-borrower-health.json").write_text(json.dumps({"summary":summary,"positions":records},indent=2)+"\n")
    fields = list(records[0].keys()) if records else ["borrower","borrow_assets_raw","collateral_assets_raw","health_factor"]
    with (out/"susds-usdt-live-borrower-health.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(records)
    lines = [
        "# Morpho Blue sUSDS/USDT — live borrower health screening",
        "",
        "**Mode:** read-only, latest indexed positions + latest on-chain oracle price. No transactions or liquidations.",
        "",
        f"- Latest Ethereum block: `{latest_block}`",
        f"- Morpho API indexed block(s): `{index_block}` to `{index_block_max}`",
        f"- Index lag: `{block_lag}` blocks",
        f"- Oracle price (1e36 scale): `{price}`",
        f"- Borrowers with debt: **{len(records)}**",
        f"- Positions verified directly against Morpho Blue at the same block: **{onchain_verified}/{len(records)}**",
        f"- Total debt: **{summary['total_debt']} USDT**",
        f"- Total collateral: **{summary['total_collateral']} sUSDS**",
        "",
        "## Health-factor distribution",
        "",
        "| Metric | Count |",
        "|---|---:|",
        f"| HF < 1.00 (currently below LLTV by this screen) | {summary['health_factor_below_1']} |",
        f"| HF < 1.01 | {summary['health_factor_below_1_01']} |",
        f"| HF < 1.02 | {summary['health_factor_below_1_02']} |",
        f"| HF < 1.05 | {summary['health_factor_below_1_05']} |",
        f"| HF < 1.10 | {summary['health_factor_below_1_10']} |",
        "",
        "## Counterfactual oracle-price sensitivity",
        "",
        "| Synthetic price drop | Currently healthy positions that would move below HF 1 |",
        "|---|---:|",
        f"| 0.5% | {summary['would_cross_below_1_after_price_drop_0_5pct']} |",
        f"| 1.0% | {summary['would_cross_below_1_after_price_drop_1pct']} |",
        f"| 2.0% | {summary['would_cross_below_1_after_price_drop_2pct']} |",
        "",
        "## Highest-risk positions",
        "",
        "| Borrower | Debt (USDT) | Collateral (sUSDS) | HF |",
        "|---|---:|---:|---:|",
    ]
    for r in records[:20]:
        lines.append(f"| `{r['borrower']}` | {Decimal(r['debt_human']):,.4f} | {Decimal(r['collateral_human']):,.6f} | {Decimal(r['health_factor']):.6f} |")
    lines += [
        "",
        "## Caveats",
        "",
        "- Morpho's public borrow-position API is cursor-paginated and not snapshot-isolated. The block fields above expose its indexing point.",
        "- API borrow amounts and the direct oracle read are not atomic; raw collateral and borrow-share fields are separately checked against Morpho Blue at the exact latest block. Debt assets are still the indexed API amount.",
        "- This screening calculation uses the market's LLTV and Morpho oracle's 1e36 price scale. It does not submit liquidation calls or prove a feed can be manipulated.",
        "- Positions with HF below 1 are candidates for immediate on-chain re-check, not an instruction to liquidate.",
        "",
        f"RPC used: `{rpc_used}`",
        "",
    ]
    (out/"susds-usdt-live-borrower-health.md").write_text("\n".join(lines))
    print(json.dumps(summary,indent=2))
    print("Wrote reports/susds-usdt-live-borrower-health.{json,csv,md}")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"FATAL: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
