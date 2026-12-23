#!/usr/bin/env python3
"""Defensive read-only ERC-4626/Silo oracle invariants on a pinned local Avalanche fork."""
import json, os, urllib.request
from Crypto.Hash import keccak

RPC=os.environ.get("SILO_RPC_URL","http://127.0.0.1:8545")
BLOCK=int(os.environ.get("FORK_BLOCK","103868428"))
VAULT="0x06d47f3fb376649c3a9dafe069b3d6e35572219e"
ORACLE="0x4c60f932ae3a3a75be04919f206dde8fe4cbaf84"
UNDERLYING="0x24de8771bc5ddb3362db529fc3358f2df3a0e346"
LOAN_MARKET="0x606fe9a70338e798a292ca22c1f28c829f24048e"
USDC="0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"
LTV_BPS=9200  # market configuration observed in the discovery snapshot

def selector(sig):
    h=keccak.new(digest_bits=256); h.update(sig.encode()); return h.hexdigest()[:8]
def rpc(method,params):
    body=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    req=urllib.request.Request(RPC,data=body,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=20) as r: data=json.loads(r.read())
    if "error" in data: raise RuntimeError(data["error"])
    return data["result"]
def call_raw(addr,sig,args=""):
    return rpc("eth_call",[{"to":addr,"data":"0x"+selector(sig)+args},"latest"])
def call(addr,sig,args=""):
    raw=call_raw(addr,sig,args)
    if raw in ("0x",None): raise RuntimeError("empty eth_call: "+sig)
    return int(raw,16)
def word(n): return format(n,"064x")
def addrword(a): return a[2:].lower().rjust(64,"0")
def optional_uint(addr,sig,args=""):
    try: return call(addr,sig,args)
    except Exception as e: return {"unavailable":str(e)[:180]}
def main():
    chain=int(rpc("eth_chainId",[]),16)
    block=int(rpc("eth_blockNumber",[]),16)
    if chain != 43114: raise AssertionError(f"wrong chain id: {chain}")
    if block != BLOCK: raise AssertionError(f"fork block mismatch: expected {BLOCK}, got {block}")
    assets=call(VAULT,"totalAssets()")
    supply=call(VAULT,"totalSupply()")
    rate=call(VAULT,"convertToAssets(uint256)",word(10**18))
    underlying_balance=call(UNDERLYING,"balanceOf(address)",addrword(VAULT))
    cash=call(USDC,"balanceOf(address)",addrword(LOAN_MARKET))
    unvested=call(VAULT,"getUnvestedAmount()")
    vesting=call(VAULT,"vestingAmount()")
    cooldown=call(VAULT,"cooldownDuration()")
    asset_raw=call_raw(VAULT,"asset()")
    vault_asset="0x"+asset_raw[-40:] if asset_raw not in ("0x",None) else None
    if supply <= 0 or assets <= 0: raise AssertionError("vault accounting returned zero")
    if underlying_balance < assets: raise AssertionError("underlying balance below totalAssets")

    # Compare oracle quotes with ERC-4626 conversion across scales; no transactions.
    amounts=[1,10**6,10**12,10**18,10**20]
    quote_checks=[]
    for amount in amounts:
        conv=call(VAULT,"convertToAssets(uint256)",word(amount))
        quote=call(ORACLE,"quote(uint256,address)",word(amount)+addrword(VAULT))
        delta=abs(quote-conv)
        tolerance=max(10**8,conv//10**8)
        quote_checks.append({"shares_raw":amount,"convert_to_assets_raw":conv,
          "oracle_quote_raw":quote,"absolute_delta_raw":delta,
          "within_rounding_tolerance":delta<=tolerance})
        if delta>tolerance: raise AssertionError(f"oracle/conversion mismatch at {amount}: {delta}")

    # ERC-4626 preview/max methods are recorded when implemented by this vault.
    erc4626={
      "previewDeposit_1e18_assets":optional_uint(VAULT,"previewDeposit(uint256)",word(10**18)),
      "previewMint_1e18_shares":optional_uint(VAULT,"previewMint(uint256)",word(10**18)),
      "maxDeposit_zero_address":optional_uint(VAULT,"maxDeposit(address)",addrword("0x0000000000000000000000000000000000000000")),
      "maxMint_zero_address":optional_uint(VAULT,"maxMint(address)",addrword("0x0000000000000000000000000000000000000000")),
      "maxWithdraw_zero_address":optional_uint(VAULT,"maxWithdraw(address)",addrword("0x0000000000000000000000000000000000000000")),
      "maxRedeem_zero_address":optional_uint(VAULT,"maxRedeem(address)",addrword("0x0000000000000000000000000000000000000000"))
    }

    # Accounting identity and conservative collateral-credit bound.
    effective_assets=assets
    rate_from_totals=effective_assets*10**18//supply
    accounting_delta=abs(rate-rate_from_totals)
    theoretical={}
    for pct in (1,5,10):
        backed_add=assets*pct//100
        share_value_increase=backed_add
        max_extra_debt=share_value_increase*LTV_BPS//10000
        theoretical[str(pct)]={"hypothetical_backed_assets_added_raw":backed_add,
          "max_collateral_credit_raw":max_extra_debt,
          "credit_less_than_backing_cost":max_extra_debt<backed_add}
    assertions={
      "correct_chain_and_block":True,
      "underlying_balance_covers_totalAssets":True,
      "oracle_matches_convertToAssets_at_all_test_scales":True,
      "totalAssets_rate_consistent":accounting_delta<=max(10**8,rate//10**8),
      "ltv_credit_is_below_backed_deposit_value":all(x["credit_less_than_backing_cost"] for x in theoretical.values())
    }
    if not assertions["totalAssets_rate_consistent"]: raise AssertionError("totalAssets/totalSupply rate mismatch")
    if not assertions["ltv_credit_is_below_backed_deposit_value"]: raise AssertionError("unexpected LTV credit bound")
    result={"mode":"local_anvil_fork_read_only","chain_id":chain,"fork_block":block,
      "vault_asset":vault_asset,"vault_total_assets_raw":assets,"vault_total_supply_raw":supply,
      "convert_to_assets_1e18_raw":rate,"rate_from_total_assets_over_supply_raw":rate_from_totals,
      "accounting_rate_delta_raw":accounting_delta,"underlying_balance_raw":underlying_balance,
      "unvested_raw":unvested,"vesting_amount_raw":vesting,"cooldown_seconds":cooldown,
      "paired_loan_market_usdc_cash_raw":cash,"observed_ltv_bps":LTV_BPS,
      "oracle_scale_checks":quote_checks,"erc4626_preview_and_limit_methods":erc4626,
      "hypothetical_backed_deposit_credit_bound":theoretical,"assertions":assertions,
      "state_changes_submitted":False}
    os.makedirs("artifacts/silo_v2_fork",exist_ok=True)
    with open("artifacts/silo_v2_fork/fork_assertions.json","w") as f: json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))
if __name__=="__main__": main()
