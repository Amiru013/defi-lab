#!/usr/bin/env python3
"""Read a Solana upgradeable-loader ProgramData account and hash its ELF bytes."""
import argparse
import base64
import hashlib
import json
import sys
import urllib.error
import urllib.request

RPC_URLS = [
    "https://api.mainnet-beta.solana.com",
    "https://solana-rpc.publicnode.com",
]
LOADER = "BPFLoaderUpgradeab1e11111111111111111111111"
ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58encode(raw: bytes) -> str:
    zeros = len(raw) - len(raw.lstrip(b"\\x00"))
    n = int.from_bytes(raw, "big")
    chars = []
    while n:
        n, rem = divmod(n, 58)
        chars.append(ALPHABET[rem])
    return "1" * zeros + "".join(reversed(chars))


def rpc_call(method: str, params: list):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    errors = []
    for url in RPC_URLS:
        try:
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as response:
                payload = json.loads(response.read())
            if payload.get("error"):
                raise RuntimeError(str(payload["error"]))
            return payload["result"]
        except Exception as exc:
            errors.append(f"{url}: {exc}")
    raise RuntimeError("; ".join(errors))


def account_data(pubkey: str):
    result = rpc_call("getAccountInfo", [pubkey, {"encoding": "base64", "commitment": "finalized"}])
    value = result.get("value")
    if value is None:
        raise RuntimeError(f"Account not found: {pubkey}")
    encoded = value["data"][0]
    return value["owner"], base64.b64decode(encoded)


def program_hash(program_id: str):
    owner, program_data = account_data(program_id)
    if owner != LOADER:
        raise RuntimeError(f"Unexpected program owner {owner}")
    if len(program_data) < 36 or int.from_bytes(program_data[:4], "little") != 2:
        raise RuntimeError("Program account is not an upgradeable-loader Program state")
    programdata_address = b58encode(program_data[4:36])
    pd_owner, pd = account_data(programdata_address)
    if pd_owner != LOADER:
        raise RuntimeError(f"Unexpected ProgramData owner {pd_owner}")
    if len(pd) <= 45 or int.from_bytes(pd[:4], "little") != 3:
        raise RuntimeError("ProgramData account has invalid UpgradeableLoaderState layout")
    slot = int.from_bytes(pd[4:12], "little")
    authority_option = pd[12]
    authority = b58encode(pd[13:45]) if authority_option == 1 else None
    elf = pd[45:]
    return {
        "program_id": program_id,
        "programdata_address": programdata_address,
        "programdata_slot": slot,
        "upgrade_authority": authority,
        "program_account_owner": owner,
        "programdata_account_owner": pd_owner,
        "programdata_data_len": len(pd),
        "elf_len": len(elf),
        "elf_sha256": hashlib.sha256(elf).hexdigest(),
        "elf_sha256_without_trailing_zeroes": hashlib.sha256(elf.rstrip(b"\\x00")).hexdigest(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("program_id")
    args = parser.parse_args()
    try:
        print(json.dumps(program_hash(args.program_id), sort_keys=True))
    except Exception as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        sys.exit(1)
