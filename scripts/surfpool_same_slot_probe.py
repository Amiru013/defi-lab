#!/usr/bin/env python3
"""Verify Surfpool can mutate ScopePrices while keeping the fork slot fixed."""
from __future__ import annotations
import base64, json, os, struct, time
import urllib.request
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.hash import Hash
from solders.system_program import transfer, TransferParams
from solders.transaction import Transaction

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
# Queue two distinct signed transactions before advancing the manual clock.
# Surfpool manual mode finalizes queued transactions when timeTravel advances one slot.
payer=Keypair()
destination_a=Keypair()
destination_b=Keypair()
set_payer={
    "lamports":10_000_000_000,
    "data":"",
    "owner":"11111111111111111111111111111111",
    "executable":False,
    "rentEpoch":0
}
call("surfnet_setAccount",[str(payer.pubkey()),set_payer])
blockhash=Hash.from_string(call("getLatestBlockhash",[{"commitment":"processed"}])["value"]["blockhash"])
ix_a=transfer(TransferParams(from_pubkey=payer.pubkey(),to_pubkey=destination_a.pubkey(),lamports=10_000_000))
ix_b=transfer(TransferParams(from_pubkey=payer.pubkey(),to_pubkey=destination_b.pubkey(),lamports=10_000_000))
def make_tx(ix):
    tx=Transaction.new_signed_with_payer([ix],payer.pubkey(),[payer],blockhash)
    return base64.b64encode(bytes(tx)).decode()
sig_a=call("sendTransaction",[make_tx(ix_a),{"encoding":"base64","skipPreflight":False,"preflightCommitment":"processed"}])
sig_b=call("sendTransaction",[make_tx(ix_b),{"encoding":"base64","skipPreflight":False,"preflightCommitment":"processed"}])
advanced=call("surfnet_timeTravel",[{"absoluteSlot":slot_paused+1}])
target_slot=int(advanced["absoluteSlot"])
deadline=time.time()+30
transactions={}
while time.time()<deadline:
    for label,sig in (("a",sig_a),("b",sig_b)):
        if label not in transactions:
            tx=call("getTransaction",[sig,{"encoding":"json","commitment":"processed","maxSupportedTransactionVersion":0}])
            if tx:
                transactions[label]={"slot":int(tx["slot"]),"meta_err":tx.get("meta",{}).get("err")}
    if len(transactions)==2:
        break
    time.sleep(0.25)
if len(transactions)!=2:
    raise RuntimeError(f"manual-slot transactions not finalized: {transactions}")
if transactions["a"]["slot"]!=transactions["b"]["slot"]:
    raise RuntimeError(f"transactions landed in different slots: {transactions}")
if transactions["a"]["slot"]!=slot_paused:
    raise RuntimeError(f"transactions did not execute in the paused slot: expected {slot_paused}, got {transactions}")
if transactions["a"]["meta_err"] or transactions["b"]["meta_err"]:
    raise RuntimeError(f"transaction execution error: {transactions}")
slot_after_tx=int(call("getSlot",[{"commitment":"processed"}]))
processed=True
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
    "account_restored":True,
    "transaction_processed_in_same_manual_slot":processed,
    "transaction_signatures":[sig_a,sig_b],
    "transaction_slots":transactions,
    "manual_advanced_slot":target_slot,
    "slot_after_transactions":slot_after_tx
},indent=2))
