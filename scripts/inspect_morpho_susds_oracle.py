#!/usr/bin/env python3
"""Read-only on-chain inspection of Morpho sUSDS/USDT oracle and sUSDS vault.

No transactions are signed or submitted. All state reads use eth_call,
eth_getCode, eth_getStorageAt and eth_chainId against public Ethereum RPCs.
"""
import csv
import hashlib
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from decimal import Decimal, getcontext
from pathlib import Path

import requests

getcontext().prec = 70
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "morpho"
REPORTS = ROOT / "reports"
DB = ROOT / "database" / "defi_intelligence.sqlite"
OUT.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

RPCS = [
    "https://ethereum-rpc.publicnode.com",
    "https://1rpc.io/eth",
    "https://eth.llamarpc.com",
]
MORPHO = "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb"
MARKET_ID = "0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96"
EXPECTED_ORACLE = "0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C"
SUSDS = "0xa3931d71877c0e7a3148cb7eb4463524fec27fbd"
USDS = "0xdc035d45d973e3ec169d2276ddab16f1e407384f"
PAUSE_PROXY = "0xBE8E3e3618f7474F8cB1d074A26afFef007E98FB"
EXPECTED_SUSDS_IMPLEMENTATION = "0x4e7991e5c547ce825bdeb665ee14a3274f9f61e0"
EIP1967_IMPLEMENTATION_SLOT = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
RAY = 10 ** 27
WAD = 10 ** 18
YEAR = 365 * 24 * 60 * 60

SEL = {
    "BASE_VAULT": "eaa2d7b4",
    "BASE_VAULT_CONVERSION_SAMPLE": "054f7ac0",
    "QUOTE_VAULT": "2e6f20a6",
    "QUOTE_VAULT_CONVERSION_SAMPLE": "461739d2",
    "BASE_FEED_1": "f50a4718",
    "BASE_FEED_2": "dc53858c",
    "QUOTE_FEED_1": "56095e11",
    "QUOTE_FEED_2": "acfbd39e",
    "SCALE_FACTOR": "ce4b5bbe",
    "price": "a035b1fe",
    "convertToAssets": "07a2d13a",
    "asset": "38d52e0f",
    "totalAssets": "01e1d114",
    "totalSupply": "18160ddd",
    "decimals": "313ce567",
    "latestRoundData": "feaf968c",
    "description": "7284e416",
    "chi": "c92aecc4",
    "rho": "20aba08b",
    "ssr": "03607ceb",
    "wards": "bf353dbb",
    "balanceOf": "70a08231",
    "getImplementation": "aaf10f42",
    "source": "67e828bf",
    "maxPrice": "e38d6b5c",
    "idToMarketParams": "2c3c9157",
    "market": "5c60e39a",
}

failures = []
rpc_url = None
rpc_id = 0
BLOCK_TAG = "latest"
BLOCK_TIMESTAMP = int(time.time())

def rpc(method, params):
    global rpc_url, rpc_id
    candidates = ([rpc_url] if rpc_url else []) + [u for u in RPCS if u != rpc_url]
    last = None
    for url in candidates:
        try:
            rpc_id += 1
            resp = requests.post(url, json={"jsonrpc": "2.0", "id": rpc_id, "method": method, "params": params}, timeout=25)
            resp.raise_for_status()
            body = resp.json()
            if "error" in body:
                raise RuntimeError(str(body["error"]))
            rpc_url = url
            return body["result"]
        except Exception as exc:
            last = f"{url}: {type(exc).__name__}: {exc}"
    raise RuntimeError(last or f"all RPC endpoints failed for {method}")

def call(addr, data):
    return rpc("eth_call", [{"to": addr, "data": data}, BLOCK_TAG])

def selector(name):
    return "0x" + SEL[name]

def word_data(value):
    return f"{int(value):064x}"

def call_word(addr, name, arg=None):
    data = selector(name)
    if arg is not None:
        data += word_data(arg)
    raw = call(addr, data)
    return int(raw[2:66], 16)

def call_address(addr, name):
    return "0x" + call_word(addr, name).to_bytes(32, "big").hex()[-40:]

def decode_words(raw):
    h = raw[2:] if raw.startswith("0x") else raw
    return [int(h[i:i+64], 16) for i in range(0, len(h), 64) if len(h[i:i+64]) == 64]

def decode_address_word(value):
    return "0x" + f"{value:064x}"[-40:]

def decode_string(raw):
    h = raw[2:] if raw.startswith("0x") else raw
    if len(h) < 128:
        return None
    offset = int(h[:64], 16) * 2
    length = int(h[offset:offset+64], 16)
    data = bytes.fromhex(h[offset+64:offset+64+length*2])
    return data.decode("utf-8", errors="replace")

def code_info(address):
    raw = rpc("eth_getCode", [address, BLOCK_TAG])
    b = bytes.fromhex(raw[2:]) if raw and raw != "0x" else b""
    return {"address": address, "code_bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(), "has_code": bool(b)}

def feed_info(address, include_underlying=True):
    if not address or int(address, 16) == 0:
        return None
    norm = address.lower()
    result = {"address": address}
    known_heartbeat = {
        "0xff30586cd0f29ed462364c7e81375fc0c71219b1": {
            "seconds": 86400, "deviation_pct": "0.30",
            "reference": "https://developers.term.finance/term-finance-protocol/protocol-contracts/price-feeds"
        },
        "0x3e7d1eab13ad0104d2750b8863b489d65364e32d": {
            "seconds": 86400, "deviation_pct": "0.25",
            "reference": "https://aspern.org/lending/compound-v3-ethereum-usdt"
        },
    }
    if norm in known_heartbeat:
        hb=known_heartbeat[norm]
        result["published_heartbeat_seconds"]=hb["seconds"]
        result["published_deviation_threshold_pct"]=hb["deviation_pct"]
        result["heartbeat_reference"]=hb["reference"]
    try:
        result["decimals"] = call_word(address, "decimals")
    except Exception as exc:
        result["decimals_error"] = str(exc)
    if norm == "0x533244d8b685a9ca031f06130b38d718c489e4c6":
        result["wrapper_type"] = "CappedOracleFeed"
        result["description"] = "Not implemented by wrapper (intentional)"
        result["description_implemented"] = False
        try:
            result["source"] = call_address(address, "source")
            result["max_price_raw"] = str(call_word(address, "maxPrice"))
        except Exception as exc:
            result["wrapper_config_error"] = str(exc)
    else:
        try:
            result["description"] = decode_string(call(address, selector("description")))
            result["description_implemented"] = True
        except Exception as exc:
            result["description_error"] = str(exc)
            result["description_implemented"] = False
    try:
        w = decode_words(call(address, selector("latestRoundData")))
        if len(w) >= 5:
            answer = w[1] if w[1] < 2**255 else w[1] - 2**256
            now = BLOCK_TIMESTAMP
            result.update({
                "round_id": w[0], "answer_raw": str(answer),
                "started_at": w[2], "updated_at": w[3],
                "answered_in_round": w[4],
                "age_seconds": max(0, now - w[3]) if w[3] else None,
                "answer_positive": answer > 0,
                "round_complete": w[4] >= w[0],
            })
            if result.get("published_heartbeat_seconds") is not None:
                result["within_published_heartbeat"] = result["age_seconds"] <= result["published_heartbeat_seconds"]
                result["heartbeat_margin_seconds"] = result["published_heartbeat_seconds"] - result["age_seconds"]
    except Exception as exc:
        result["latest_round_data_error"] = str(exc)
    if result.get("wrapper_type") == "CappedOracleFeed" and include_underlying and result.get("source"):
        try:
            underlying = feed_info(result["source"], include_underlying=False)
            result["underlying_source"] = underlying
            max_price = int(result.get("max_price_raw") or "0")
            if underlying and underlying.get("answer_raw") is not None:
                source_answer = int(underlying["answer_raw"])
                expected = min(source_answer, max_price)
                result["expected_capped_answer_raw"] = str(expected)
                result["cap_binding"] = source_answer > max_price
                result["answer_matches_cap"] = int(result.get("answer_raw", "0")) == expected
                result["round_metadata_matches_source"] = all(
                    result.get(k) == underlying.get(k)
                    for k in ("round_id","started_at","updated_at","answered_in_round")
                )
        except Exception as exc:
            result["underlying_source_error"] = str(exc)
    try:
        result.update(code_info(address))
    except Exception as exc:
        result["code_error"] = str(exc)
    return result

def vault_info(address, sample):
    if not address or int(address, 16) == 0:
        return {"address": address, "is_zero": True, "conversion_sample": str(sample), "convert_to_assets": "1"}
    result = {"address": address, "is_zero": False, "conversion_sample": str(sample)}
    try:
        result["asset"] = call_address(address, "asset")
    except Exception as exc:
        result["asset_error"] = str(exc)
    for name in ("decimals", "totalSupply", "totalAssets"):
        try:
            result[name] = str(call_word(address, name))
        except Exception as exc:
            result[name + "_error"] = str(exc)
    try:
        result["convert_to_assets_sample"] = str(call_word(address, "convertToAssets", sample))
    except Exception as exc:
        result["convert_to_assets_error"] = str(exc)
    try:
        result.update(code_info(address))
    except Exception as exc:
        result["code_error"] = str(exc)
    return result

def main():
    started = datetime.now(timezone.utc).isoformat()
    result = {
        "started_at": started,
        "chain_id": None,
        "rpc_endpoint": None,
        "market_id": MARKET_ID,
        "morpho_blue": MORPHO,
        "expected_oracle": EXPECTED_ORACLE,
        "failures": failures,
        "source_review": {
            "oracle_source": "Buff part2 Sourcify full-match source for deployed oracle",
            "oracle_source_contract": "MorphoChainlinkOracleV2",
            "oracle_chainlink_library_checks_updatedAt": False,
            "oracle_chainlink_library_checks_answeredInRound": False,
            "oracle_chainlink_library_rejects_negative_answer": True,
            "susds_source": "https://github.com/sky-ecosystem/sdai/blob/dfc7f41cb7599afcb0f0eb1ddaadbf9dd4015dce/src/SUsds.sol",
            "susds_convertToAssets_uses_chi_ssr": True,
            "susds_convertToAssets_uses_raw_underlying_balance": False,
            "direct_donation_changes_share_conversion_by_source_logic": False,
            "susds_uups_upgradeable": True,
        },
    }
    try:
        global BLOCK_TAG, BLOCK_TIMESTAMP
        chain_id = int(rpc("eth_chainId", []), 16)
        result["chain_id"] = chain_id
        if chain_id != 1:
            raise RuntimeError(f"RPC returned unexpected chain id {chain_id}")
        block_hex = rpc("eth_blockNumber", [])
        block_obj = rpc("eth_getBlockByNumber", [block_hex, False])
        BLOCK_TAG = block_hex
        BLOCK_TIMESTAMP = int(block_obj["timestamp"], 16)
        result["block_number"] = int(block_hex, 16)
        result["block_timestamp"] = BLOCK_TIMESTAMP
        result["block_time_utc"] = datetime.fromtimestamp(BLOCK_TIMESTAMP, timezone.utc).isoformat()
        result["rpc_endpoint"] = rpc_url

        params_raw = call(MORPHO, selector("idToMarketParams") + MARKET_ID[2:])
        p = decode_words(params_raw)
        if len(p) < 5:
            raise RuntimeError("Morpho idToMarketParams returned fewer than five words")
        market_params = {
            "loan_token": decode_address_word(p[0]),
            "collateral_token": decode_address_word(p[1]),
            "oracle": decode_address_word(p[2]),
            "irm": decode_address_word(p[3]),
            "lltv_wad": str(p[4]),
            "lltv_pct": str(Decimal(p[4]) / Decimal(WAD) * Decimal(100)),
        }
        result["market_params_onchain"] = market_params
        result["market_params_match_expected_oracle"] = market_params["oracle"].lower() == EXPECTED_ORACLE.lower()

        state_raw = call(MORPHO, selector("market") + MARKET_ID[2:])
        state = decode_words(state_raw)
        if len(state) >= 6:
            loan_decimals = call_word(market_params["loan_token"], "decimals")
            collateral_decimals = call_word(market_params["collateral_token"], "decimals")
            supply_assets, supply_shares, borrow_assets, borrow_shares, last_update, fee = state[:6]
            supply_human = Decimal(supply_assets) / (Decimal(10) ** loan_decimals)
            borrow_human = Decimal(borrow_assets) / (Decimal(10) ** loan_decimals)
            cash_human = max(Decimal(0), supply_human - borrow_human)
            result["market_state_onchain"] = {
                "total_supply_assets_raw": str(supply_assets),
                "total_supply_shares_raw": str(supply_shares),
                "total_borrow_assets_raw": str(borrow_assets),
                "total_borrow_shares_raw": str(borrow_shares),
                "last_update": last_update,
                "fee_raw": str(fee),
                "loan_token_decimals": loan_decimals,
                "collateral_token_decimals": collateral_decimals,
                "total_supply_assets": str(supply_human),
                "total_borrow_assets": str(borrow_human),
                "available_cash": str(cash_human),
                "utilization_pct": str((borrow_human / supply_human * 100) if supply_human else Decimal(0)),
            }
        else:
            result["market_state_error"] = "Morpho market(bytes32) returned fewer than six words"

        oracle = market_params["oracle"]
        result["oracle_code"] = code_info(oracle)
        getters = {
            "base_vault": "BASE_VAULT",
            "base_vault_conversion_sample": "BASE_VAULT_CONVERSION_SAMPLE",
            "quote_vault": "QUOTE_VAULT",
            "quote_vault_conversion_sample": "QUOTE_VAULT_CONVERSION_SAMPLE",
            "base_feed_1": "BASE_FEED_1",
            "base_feed_2": "BASE_FEED_2",
            "quote_feed_1": "QUOTE_FEED_1",
            "quote_feed_2": "QUOTE_FEED_2",
            "scale_factor": "SCALE_FACTOR",
            "oracle_price": "price",
        }
        raw_getters = {}
        for key, name in getters.items():
            try:
                raw_getters[key] = call_word(oracle, name) if name in ("BASE_VAULT_CONVERSION_SAMPLE","QUOTE_VAULT_CONVERSION_SAMPLE","SCALE_FACTOR","price") else call_address(oracle, name)
            except Exception as exc:
                raw_getters[key] = None
                failures.append({"component": key, "error": str(exc)})
        result["oracle_immutables"] = {k: (str(v) if isinstance(v, int) else v) for k,v in raw_getters.items()}

        bv = raw_getters.get("base_vault")
        qv = raw_getters.get("quote_vault")
        bsample = raw_getters.get("base_vault_conversion_sample") or 1
        qsample = raw_getters.get("quote_vault_conversion_sample") or 1
        result["base_vault"] = vault_info(bv, bsample)
        result["quote_vault"] = vault_info(qv, qsample)

        feed_keys = ["base_feed_1","base_feed_2","quote_feed_1","quote_feed_2"]
        result["feeds"] = {}
        for key in feed_keys:
            try:
                result["feeds"][key] = feed_info(raw_getters.get(key))
            except Exception as exc:
                result["feeds"][key] = {"address": raw_getters.get(key), "error": str(exc)}

        try:
            result["oracle_price_raw"] = str(raw_getters["oracle_price"])
            scale = int(raw_getters["scale_factor"])
            base_assets = int(result["base_vault"].get("convert_to_assets_sample", "1"))
            quote_assets = int(result["quote_vault"].get("convert_to_assets_sample", "1"))
            feed_values = {}
            for key in feed_keys:
                info = result["feeds"].get(key)
                if info and info.get("answer_raw") is not None:
                    feed_values[key] = int(info["answer_raw"])
                else:
                    feed_values[key] = 1
            numerator = scale * base_assets * feed_values["base_feed_1"] * feed_values["base_feed_2"]
            denominator = quote_assets * feed_values["quote_feed_1"] * feed_values["quote_feed_2"]
            reconstructed = numerator // denominator if denominator else None
            result["oracle_price_reconstruction"] = {
                "base_vault_assets_sample": str(base_assets),
                "quote_vault_assets_sample": str(quote_assets),
                "feed_answers_raw": {k:str(v) for k,v in feed_values.items()},
                "reconstructed_price_raw": str(reconstructed) if reconstructed is not None else None,
                "matches_oracle_price": reconstructed == int(raw_getters["oracle_price"]) if reconstructed is not None else False,
                "difference_pct": str((Decimal(reconstructed)/Decimal(int(raw_getters["oracle_price"]))-1)*100)
                    if reconstructed is not None and int(raw_getters["oracle_price"]) else None,
            }
        except Exception as exc:
            result["oracle_price_reconstruction_error"] = str(exc)

        # sUSDS proxy / governance-controlled savings-rate accounting.
        susds = {}
        for name in ("chi","rho","ssr","totalSupply","totalAssets","decimals"):
            try:
                susds[name] = str(call_word(SUSDS, name))
            except Exception as exc:
                susds[name + "_error"] = str(exc)
        try:
            susds["asset"] = call_address(SUSDS, "asset")
        except Exception as exc:
            susds["asset_error"] = str(exc)
        try:
            susds["convert_to_assets_1e18"] = str(call_word(SUSDS, "convertToAssets", WAD))
        except Exception as exc:
            susds["convert_to_assets_error"] = str(exc)
        try:
            susds["pause_proxy_ward"] = call_word(SUSDS, "wards", int(PAUSE_PROXY,16)) == 1
        except Exception as exc:
            susds["pause_proxy_ward_error"] = str(exc)
        try:
            susds["get_implementation"] = call_address(SUSDS, "getImplementation")
        except Exception as exc:
            susds["get_implementation_error"] = str(exc)
        try:
            slot = rpc("eth_getStorageAt", [SUSDS, EIP1967_IMPLEMENTATION_SLOT, BLOCK_TAG])
            susds["eip1967_implementation"] = "0x" + slot[-40:]
        except Exception as exc:
            susds["eip1967_implementation_error"] = str(exc)
        try:
            susds["underlying_usds_balance"] = str(call_word(USDS, "balanceOf", int(SUSDS,16)))
            if susds.get("totalAssets") is not None:
                susds["balance_minus_total_assets"] = str(int(susds["underlying_usds_balance"]) - int(susds["totalAssets"]))
        except Exception as exc:
            susds["underlying_usds_balance_error"] = str(exc)
        try:
            chi = Decimal(susds["chi"])
            ssr = Decimal(susds["ssr"])
            susds["chi_ray"] = str(chi / Decimal(RAY))
            susds["ssr_per_second"] = str(ssr / Decimal(RAY))
            susds["ssr_annualized_pct"] = str(((ssr / Decimal(RAY)) ** YEAR - 1) * 100)
            susds["convert_to_assets_1e18_rate"] = str(Decimal(susds["convert_to_assets_1e18"]) / Decimal(WAD))
            susds["rho_age_seconds"] = max(0, BLOCK_TIMESTAMP - int(susds["rho"]))
        except Exception as exc:
            susds["rate_calculation_error"] = str(exc)
        result["susds_vault"] = susds
        result["susds_proxy_code"] = code_info(SUSDS)
        try:
            impl = susds.get("eip1967_implementation")
            if impl and int(impl,16):
                result["susds_implementation_code"] = code_info(impl)
        except Exception as exc:
            result["susds_implementation_code_error"] = str(exc)

        result["susds_implementation_matches_expected"] = (
            susds.get("eip1967_implementation","").lower() == EXPECTED_SUSDS_IMPLEMENTATION.lower()
        )
        result["susds_pause_proxy_is_ward"] = susds.get("pause_proxy_ward") is True
        result["completed_at"] = datetime.now(timezone.utc).isoformat()
        result["status"] = "completed_with_warnings" if failures else "completed"
    except Exception as exc:
        failures.append({"component":"fatal","error":f"{type(exc).__name__}: {exc}"})
        result["completed_at"] = datetime.now(timezone.utc).isoformat()
        result["status"] = "failed"

    result["failures"] = failures
    out_json = OUT / "susds_usdt_oracle_inspection.json"
    out_csv = OUT / "susds_usdt_oracle_inspection.csv"
    report_json = REPORTS / "latest_morpho_susds_usdt_oracle_inspection.json"
    for path in (out_json, report_json):
        path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    flat = {
        "status": result.get("status"),
        "chain_id": result.get("chain_id"),
        "rpc_endpoint": result.get("rpc_endpoint"),
        "market_id": MARKET_ID,
        "oracle": result.get("market_params_onchain",{}).get("oracle"),
        "lltv_pct": result.get("market_params_onchain",{}).get("lltv_pct"),
        "total_supply_assets": result.get("market_state_onchain",{}).get("total_supply_assets"),
        "total_borrow_assets": result.get("market_state_onchain",{}).get("total_borrow_assets"),
        "available_cash": result.get("market_state_onchain",{}).get("available_cash"),
        "oracle_price_raw": result.get("oracle_price_raw"),
        "oracle_price_matches_reconstruction": result.get("oracle_price_reconstruction",{}).get("matches_oracle_price"),
        "base_vault": result.get("oracle_immutables",{}).get("base_vault"),
        "base_vault_convert_to_assets": result.get("base_vault",{}).get("convert_to_assets_sample"),
        "base_feed_1": result.get("oracle_immutables",{}).get("base_feed_1"),
        "quote_feed_1": result.get("oracle_immutables",{}).get("quote_feed_1"),
        "susds_implementation": result.get("susds_vault",{}).get("eip1967_implementation"),
        "pause_proxy_ward": result.get("susds_vault",{}).get("pause_proxy_ward"),
        "susds_rate": result.get("susds_vault",{}).get("convert_to_assets_1e18_rate"),
        "susds_ssr_annualized_pct": result.get("susds_vault",{}).get("ssr_annualized_pct"),
    }
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(flat))
        writer.writeheader()
        writer.writerow(flat)

    if DB.exists():
        con = sqlite3.connect(DB)
        con.execute("""CREATE TABLE IF NOT EXISTS morpho_oracle_inspections(
          market_id TEXT PRIMARY KEY,chain_id INTEGER,oracle_address TEXT,status TEXT,
          inspected_at TEXT,report_json TEXT)""")
        con.execute("""INSERT INTO morpho_oracle_inspections VALUES(?,?,?,?,?,?)
          ON CONFLICT(market_id) DO UPDATE SET chain_id=excluded.chain_id,
          oracle_address=excluded.oracle_address,status=excluded.status,
          inspected_at=excluded.inspected_at,report_json=excluded.report_json""",
          (MARKET_ID,1,result.get("market_params_onchain",{}).get("oracle"),result.get("status"),
           result.get("completed_at"),json.dumps(result,sort_keys=True)))
        con.commit()
        con.close()

    print(json.dumps({
        "status": result.get("status"),
        "market_id": MARKET_ID,
        "market_params_match_expected_oracle": result.get("market_params_match_expected_oracle"),
        "market_state_onchain": result.get("market_state_onchain"),
        "oracle_price_raw": result.get("oracle_price_raw"),
        "oracle_price_reconstruction": result.get("oracle_price_reconstruction"),
        "susds_vault": result.get("susds_vault"),
        "failures": failures,
        "output_json": str(out_json),
        "output_csv": str(out_csv),
    }, indent=2))

if __name__ == "__main__":
    main()
