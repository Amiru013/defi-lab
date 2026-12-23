#!/usr/bin/env python3
"""Read-only assertions against a pinned local Avalanche fork; no state-changing calls."""
import json, os, urllib.request
from Crypto.Hash import keccak

RPC=os.environ.get("SILO_RPC_URL","http://127.0.0.1:8545")
BLOCK=int(os.environ.get("FORK_BLOCK","103868428"))
VAULT="0x06d47f3fb376649c3a9dafe069b3d6e35572219e"
ORACLE="0x4c60f932ae3a3a75be04919f206dde8fe4cbaf84"
UNDERLYING="0x24de8771bc5ddb3362db529fc3358f2df3a0e346"
LOAN_MARKET="0x606fe9a70338e798a292ca22c1f28c829f24048e"
USDC="0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"

def selector(sig):
    h=keccak.new(digest_bits=256); h.update(sig.encode()); return h.hexdigest()[:8]
def rpc(method,params):
    body=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    req=urllib.request.Request(RPC,data=body,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=20) as r: data=json.loads(r.read())
    if "error" in data: raise RuntimeError(data["error"])
    return data["result"]
def call(addr,sig,args=""):
    raw=rpc("eth_call",[{"to":addr,"data":"0x"+selector(sig)+args},"latest"])
    if raw in ("0x",None): raise RuntimeError("empty eth_call: "+sig)
    return int(raw,16)
def word(n): return format(n,"064x")
def main():
    chain=int(rpc("eth_chainId",[]),16)
    block=int(rpc("eth_blockNumber",[]),16)
    if chain != 43114: raise AssertionError(f"wrong chain id: {chain}")
    if block != BLOCK: raise AssertionError(f"fork block mismatch: expected {BLOCK}, got {block}")
    assets=call(VAULT,"totalAssets()")
    supply=call(VAULT,"totalSupply()")
    rate=call(VAULT,"convertToAssets(uint256)",word(10**18))
    quote=call(ORACLE,"quote(uint256,address)",word(10**18)+VAULT[2:].lower().rjust(64,"0"))
    underlying_balance=call(UNDERLYING,"balanceOf(address)",VAULT[2:].lower().rjust(64,"0"))
    cash=call(USDC,"balanceOf(address)",LOAN_MARKET[2:].lower().rjust(64,"0"))
    unvested=call(VAULT,"getUnvestedAmount()")
    vesting=call(VAULT,"vestingAmount()")
    cooldown=call(VAULT,"cooldownDuration()")
    if supply <= 0 or assets <= 0: raise AssertionError("vault accounting returned zero")
    # Oracle must track the vault's own share conversion within a small rounding tolerance.
    delta=abs(quote-rate)
    tolerance=max(10**8,rate//10**8)
    if delta > tolerance: raise AssertionError(f"oracle/conversion mismatch: delta={delta}, tolerance={tolerance}")
    if underlying_balance < assets: raise AssertionError("underlying balance below totalAssets")
    # Hypothetical backed-deposit sensitivity only; no transfer/deposit/borrow is submitted.
    sensitivity={}
    for pct in (1,5,10):
        add=assets*pct//100
        new_rate=(assets+add)*10**18//supply
        sensitivity[str(pct)]={"hypothetical_underlying_added_raw":add,
          "rate_increase_bps":((new_rate-rate)*10000//rate)}
    result={"mode":"local_anvil_fork_read_only","chain_id":chain,"fork_block":block,
      "vault_total_assets_raw":assets,"vault_total_supply_raw":supply,
      "convert_to_assets_1e18_raw":rate,"oracle_quote_1e18_raw":quote,
      "oracle_conversion_delta_raw":delta,"underlying_balance_raw":underlying_balance,
      "unvested_raw":unvested,"vesting_amount_raw":vesting,"cooldown_seconds":cooldown,
      "paired_loan_market_usdc_cash_raw":cash,"hypothetical_backed_deposit_sensitivity":sensitivity,
      "assertions":{"correct_chain_and_block":True,"oracle_matches_convertToAssets":True,
        "underlying_balance_covers_totalAssets":True},
      "state_changes_submitted":False}
    os.makedirs("artifacts/silo_v2_fork",exist_ok=True)
    with open("artifacts/silo_v2_fork/fork_assertions.json","w") as f: json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))
if __name__=="__main__": main()
