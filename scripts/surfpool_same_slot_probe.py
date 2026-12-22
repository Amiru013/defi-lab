#!/usr/bin/env python3
"""Verify Surfpool can mutate ScopePrices while keeping the fork slot fixed."""
from __future__ import annotations
import base64, json, os, struct, time
import urllib.request

RPC=os.environ.get("SURFPOOL_RPC","http://127.0.0.1:8899")
SCOPE_PRICES="3t4JZcueEzTbVP6kLxXrL3VpWx45jDer4eqysweBchNH"
CLOCK="SysvarC1ock11111111111111111111111111111111"

def call(method, params=None):
    body=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params or []}).encode()
    req=urllib.request.Request(RPC,data=body,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=30) as response:
        payload=json.loads(response.read())
    if payload.get("error"):
        raise RuntimeError(f"{method}: {payload['error']}")
    return payload.get("result")

deadline=time.time()+180
while True:
    try:
        call("getHealth")
        break
    except Exception:
        if time.time()>deadline:
            raise
        time.sleep(2)

slot_before=int(call("getSlot",[{"commitment":"processed"}]))
paused=call("surfnet_pauseClock",[])
slot_paused=int(paused["absoluteSlot"])
if slot_paused!=slot_before:
    raise RuntimeError(f"pause slot mismatch: getSlot={slot_before}, pause={slot_paused}")

clock=call("getAccountInfo",[CLOCK,{"encoding":"base64","commitment":"processed"}])
clock_raw=base64.b64decode(clock["value"]["data"][0])
clock_slot=struct.unpack_from("<Q",clock_raw,0)[0]
clock_ts=struct.unpack_from("<q",clock_raw,32)[0]

info=call("getAccountInfo",[SCOPE_PRICES,{"encoding":"base64","commitment":"processed"}])
account=info["value"]
original=base64.b64decode(account["data"][0])
if len(original)<40+56*4:
    raise RuntimeError(f"ScopePrices account too short: {len(original)}")
off=40+56*3
old=struct.unpack_from("<Q",original,off)[0]
if old<=0:
    raise RuntimeError("SOL/USD Scope price entry is empty")
changed=bytearray(original)
new=int(old*10001/10000)
struct.pack_into("<Q",changed,off,new)

def set_data(raw):
    update={
        "lamports":account["lamports"],
        "data":raw.hex(),
        "owner":account["owner"],
        "executable":account["executable"],
        "rentEpoch":account.get("rentEpoch",0)
    }
    return call("surfnet_setAccount",[SCOPE_PRICES,update])

set_data(changed)
slot_after_mutation=int(call("getSlot",[{"commitment":"processed"}]))
if slot_after_mutation!=slot_paused:
    set_data(original)
    raise RuntimeError(f"setAccount advanced slot: {slot_paused} -> {slot_after_mutation}")
set_data(original)
slot_after_restore=int(call("getSlot",[{"commitment":"processed"}]))
if slot_after_restore!=slot_paused:
    raise RuntimeError(f"restore advanced slot: {slot_paused} -> {slot_after_restore}")

print(json.dumps({
    "status":"success",
    "slot_before":slot_before,
    "slot_paused":slot_paused,
    "clock_slot":clock_slot,
    "clock_unix_timestamp":clock_ts,
    "scope_prices_bytes":len(original),
    "sol_usd_entry_id":3,
    "original_price_raw":old,
    "temporary_price_raw":new,
    "slot_after_mutation":slot_after_mutation,
    "slot_after_restore":slot_after_restore,
    "account_restored":True
},indent=2))
