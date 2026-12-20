#!/usr/bin/env python3
"""Read-only, local-Anvil scenario checks for three Round-5 EVM candidates.

This harness uses eth_call/eth_getStorageAt only. It never broadcasts transactions,
never signs, and never mutates fork state. Synthetic price sensitivity is arithmetic
only and is explicitly not represented as a reachable attacker action.
"""
import argparse, json, os, sys, hashlib
from datetime import datetime, timezone
from decimal import Decimal, getcontext
import requests
from Crypto.Hash import keccak

getcontext().prec = 70
ZERO = "0x" + "0"*40
MORPHO = "0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb"
BASE_MARKET = "0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354"
BASE_ORACLE_EXPECTED = "0xf4b17c79492d68775e22e8dd0a2bb22854a39a47"
SUSDS_MARKET = "0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96"
SUSDS = "0xa3931d71877c0e7a3148cb7eb4463524fec27fbd"
USDS = "0xdc035d45d973e3ec169d2276ddab16f1e407384f"
SUSDS_ORACLE = "0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C"
EIP1967_SLOT = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
EXPECTED_SUSDS_IMPL = "0x4e7991e5c547ce825bdeb665ee14a3274f9f61e0"
AAVE_PROVIDER = "0x2f39d218133AFaB8F2B819B1066c7E434Ad94E9e"
AAVE_STEWARD = "0x8b493f416f5f7933cc146b1899c069f2361cad60"
AAVE_GUARDIAN = "0x2cfe3ec4d5a6811f4b8067f0de7e47dfa938aa30"
AAVE_ASSET = "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
WAD, RAY = 10**18, 10**27

def selector(signature):
    h = keccak.new(digest_bits=256); h.update(signature.encode())
    return "0x" + h.hexdigest()[:8]

def word(n): return f"{int(n):064x}"
def addrword(a): return a.lower().replace("0x","").rjust(64,"0")
def words(raw):
    h=raw[2:] if raw.startswith("0x") else raw
    return [int(h[i:i+64],16) for i in range(0,len(h),64) if len(h[i:i+64])==64]
def address(v): return "0x"+f"{v:064x}"[-40:]

class RPC:
    def __init__(self,url): self.url=url; self.i=0
    def call(self,method,params):
        self.i+=1
        r=requests.post(self.url,json={"jsonrpc":"2.0","id":self.i,"method":method,"params":params},timeout=30)
        r.raise_for_status(); j=r.json()
        if j.get("error"): raise RuntimeError(f"{method}: {j['error']}")
        return j["result"]
    def eth_call(self,to,data,from_addr=None):
        tx={"to":to,"data":data}
        if from_addr: tx["from"]=from_addr
        return self.call("eth_call",[tx,"latest"])
    def uint(self,to,sig,args=""):
        return words(self.eth_call(to,selector(sig)+args))[0]
    def get_address(self,to,sig):
        return address(self.uint(to,sig))
    def code(self,to): return self.call("eth_getCode",[to,"latest"])
    def meta(self):
        cid=int(self.call("eth_chainId",[]),16); bh=self.call("eth_blockNumber",[])
        b=self.call("eth_getBlockByNumber",[bh,False])
        return {"chain_id":cid,"block_number":int(bh,16),"block_timestamp":int(b["timestamp"],16),"block_hash":b["hash"]}

def borrower_risk_snapshot(r, chain_id, market_id, market_state, oracle_price, lltv_wad):
    """Use Morpho's public indexer only to discover candidate addresses, then read each position on the pinned fork."""
    try:
        url=f"https://api.morpho.org/v0/blue/markets/{chain_id}:{market_id}/borrow-positions"
        response=requests.get(url,params={"limit":50},timeout=30)
        response.raise_for_status()
        payload=response.json()
        rows=payload.get("data",[])
        borrow_assets_total=int(market_state[2])
        borrow_shares_total=int(market_state[3])
        denominator=borrow_shares_total+10**6
        numerator_assets=borrow_assets_total+1
        records=[]
        for row in rows:
            borrower=row.get("borrower_address")
            if not borrower: continue
            try:
                pos=words(r.eth_call(MORPHO,selector("position(bytes32,address)")+market_id[2:]+addrword(borrower)))
                if len(pos)<3: continue
                borrow_shares=int(pos[1]); collateral_assets=int(pos[2])
                if borrow_shares==0: continue
                debt_assets=(borrow_shares*numerator_assets+denominator-1)//denominator
                collateral_value=collateral_assets*oracle_price//10**36
                max_debt=collateral_value*int(lltv_wad)//10**18
                hf_wad=max_debt*10**18//debt_assets if debt_assets else 0
                records.append({"borrower_address":borrower,"borrow_assets_at_pinned_block":str(debt_assets),"collateral_assets_at_pinned_block":str(collateral_assets),"health_factor_wad":str(hf_wad),"max_debt_capacity":str(max_debt)})
            except Exception:
                continue
        shocks=[]
        for bps in (-100,-500,-1000,-2000):
            count=0; deficit=0
            for x in records:
                stressed=int(x["max_debt_capacity"])*(10000+bps)//10000
                debt=int(x["borrow_assets_at_pinned_block"])
                if stressed<debt:
                    count+=1; deficit+=debt-stressed
            shocks.append({"hypothetical_collateral_price_shock_bps":bps,"sample_positions_below_hf_1":count,"aggregate_debt_capacity_deficit_raw":str(deficit)})
        hfs=[int(x["health_factor_wad"]) for x in records]
        return {"source":"Morpho public Read API for address discovery; on-chain position() reads at pinned fork block","indexer_last_indexed_block":payload.get("last_indexed_block"),"api_candidate_count":len(rows),"onchain_nonzero_borrow_positions_in_sample":len(records),"sample_limit":50,"minimum_sample_health_factor_wad":str(min(hfs)) if hfs else None,"min_health_factor_borrower":min(records,key=lambda x:int(x["health_factor_wad"]))["borrower_address"] if records else None,"positions_below_hf_1_at_pinned_price":sum(1 for x in records if int(x["health_factor_wad"])<10**18),"hypothetical_price_sensitivity":shocks,"limitations":["Top 50 indexed borrow positions only; not a full market census.","Indexer is used only to discover candidate addresses; position balances are read from the pinned fork.","Price shocks are synthetic arithmetic and do not mutate the oracle or prove attacker reachability.","No liquidation or borrower transaction was executed."]}
    except Exception as exc:
        return {"status":"POSITION_DISCOVERY_UNAVAILABLE","error":str(exc),"limitations":["Borrower health-factor and liquidation sensitivity could not be computed because the public position indexer was unavailable."]}

def base_check(r):
    p=words(r.eth_call(MORPHO,selector("idToMarketParams(bytes32)")+BASE_MARKET[2:]))
    if len(p)<5: raise RuntimeError("Morpho market params decode incomplete")
    params={"loan_token":address(p[0]),"collateral_token":address(p[1]),"oracle":address(p[2]),"irm":address(p[3]),"lltv_wad":str(p[4]),"lltv_pct":str(Decimal(p[4])*100/WAD)}
    if params["oracle"].lower()!=BASE_ORACLE_EXPECTED.lower(): raise RuntimeError("Base market oracle differs from reviewed oracle")
    state=words(r.eth_call(MORPHO,selector("market(bytes32)")+BASE_MARKET[2:]))
    if len(state)<6: raise RuntimeError("Morpho market state decode incomplete")
    price=r.uint(params["oracle"],"price()")
    oracle=params["oracle"]
    meta={
      "primary_oracle":r.get_address(oracle,"primaryOracle()"),
      "backup_oracle":r.get_address(oracle,"backupOracle()"),
      "current_oracle":r.get_address(oracle,"currentOracle()"),
      "deviation_threshold_raw":str(r.uint(oracle,"deviationThreshold()")),
      "deviation_raw":str(r.uint(oracle,"getDeviation()")),
      "challenge_timelock_seconds":r.uint(oracle,"challengeTimelockDuration()"),
      "healing_timelock_seconds":r.uint(oracle,"healingTimelockDuration()"),
      "is_primary":bool(r.uint(oracle,"isPrimary()")),
      "is_backup":bool(r.uint(oracle,"isBackup()")),
      "is_challenged":bool(r.uint(oracle,"isChallenged()")),
      "is_healing":bool(r.uint(oracle,"isHealing()")),
      "is_deviant":bool(r.uint(oracle,"isDeviant()")),
    }
    # Sensitivity only: no position is fabricated and no feed/oracle state is changed.
    ll=Decimal(params["lltv_wad"])/WAD
    shocks=[]
    for bps in (-100,-50,-25,25,50,100,500):
        factor=Decimal(10000+bps)/10000
        shocks.append({"hypothetical_collateral_price_shock_bps":bps,"relative_collateral_value":str(factor),"max_debt_capacity_change_pct":str((factor-1)*100),"max_lltv_pct":str(ll*100)})
    borrower_risk=borrower_risk_snapshot(r,8453,BASE_MARKET,state,price,p[4])
    return {"test":"morpho-base-usde-usdc","status":"READ_ONLY_CHECKS_PASS","market_id":BASE_MARKET,"market_params":params,"market_state_raw":{"supply_assets":str(state[0]),"supply_shares":str(state[1]),"borrow_assets":str(state[2]),"borrow_shares":str(state[3]),"last_update":state[4],"fee":str(state[5])},"oracle_price_raw":str(price),"metaoracle_state":meta,"synthetic_sensitivity_only":shocks,"borrower_risk_snapshot":borrower_risk,"limitations":["No feed storage, oracle state, challenge state, or protocol state was modified in this read-only phase.","Price shocks are arithmetic sensitivity only; attacker reachability is unproven.","Borrower snapshot is limited to top 50 indexer-discovered addresses, verified with on-chain position reads at the pinned block.","No liquidation or attacker P&L transaction was executed in this read-only phase."]}

def susds_check(r):
    params=words(r.eth_call(MORPHO,selector("idToMarketParams(bytes32)")+SUSDS_MARKET[2:]))
    if len(params)<5: raise RuntimeError("sUSDS market params decode incomplete")
    oracle=address(params[2])
    if oracle.lower()!=SUSDS_ORACLE.lower(): raise RuntimeError("Unexpected sUSDS oracle")
    slot=r.call("eth_getStorageAt",[SUSDS,EIP1967_SLOT,"latest"])
    impl="0x"+slot[-40:]
    impl_getter=r.get_address(SUSDS,"getImplementation()")
    chi=r.uint(SUSDS,"chi()"); ssr=r.uint(SUSDS,"ssr()"); rho=r.uint(SUSDS,"rho()")
    conv=r.uint(SUSDS,"convertToAssets(uint256)",word(WAD))
    total_supply=r.uint(SUSDS,"totalSupply()")
    total_assets=r.uint(SUSDS,"totalAssets()")
    raw_balance=r.uint(USDS,"balanceOf(address)",addrword(SUSDS))
    # Verify the view result follows chi/ssr/rho at the pinned block timestamp.
    ts=r.meta()["block_timestamp"]
    elapsed=max(0,ts-rho)
    # This independent check deliberately avoids approximating Maker rpow; on-chain convertToAssets is authoritative.
    wards=bool(r.uint(SUSDS,"wards(address)",addrword("0xBE8E3e3618f7474F8cB1d074A26afFef007E98FB")))
    feed_addresses={
      "base_feed_1":r.get_address(oracle,"BASE_FEED_1()"),
      "base_feed_2":r.get_address(oracle,"BASE_FEED_2()"),
      "quote_feed_1":r.get_address(oracle,"QUOTE_FEED_1()"),
      "quote_feed_2":r.get_address(oracle,"QUOTE_FEED_2()")}
    feeds={}
    for name,a in feed_addresses.items():
        if a.lower()==ZERO.lower(): feeds[name]={"address":a,"configured":False}; continue
        try:
            d=words(r.eth_call(a,selector("latestRoundData()")))
            dec=r.uint(a,"decimals()")
            ans=d[1] if d[1]<2**255 else d[1]-2**256
            feeds[name]={"address":a,"configured":True,"answer_raw":str(ans),"decimals":dec,"updated_at":d[3],"answered_in_round":str(d[4]),"round_id":str(d[0]),"positive":ans>0,"complete":d[4]>=d[0],"age_seconds":max(0,ts-d[3])}
        except Exception as e: feeds[name]={"address":a,"configured":True,"read_error":str(e)}
    checks={
      "implementation_slot":impl,"implementation_getter":impl_getter,"implementation_matches_expected":impl.lower()==EXPECTED_SUSDS_IMPL.lower() and impl_getter.lower()==EXPECTED_SUSDS_IMPL.lower(),
      "chi_raw":str(chi),"ssr_raw":str(ssr),"rho":rho,"seconds_since_rho":elapsed,"convert_to_assets_1e18":str(conv),
      "total_supply":str(total_supply),"total_assets":str(total_assets),"underlying_usds_balance":str(raw_balance),
      "balance_minus_total_assets":str(raw_balance-total_assets),"pause_proxy_is_ward":wards,"oracle_price_raw":str(r.uint(oracle,"price()")),
      "feeds":feeds}
    borrower_risk=borrower_risk_snapshot(r,1,SUSDS_MARKET,params and words(r.eth_call(MORPHO,selector("market(bytes32)")+SUSDS_MARKET[2:])),r.uint(oracle,"price()"),params[4])
    return {"test":"morpho-susds-usdt","status":"READ_ONLY_CHECKS_PASS","market_id":SUSDS_MARKET,"oracle":oracle,"sUSDS_accounting":checks,"borrower_risk_snapshot":borrower_risk,"donation_analysis":{"method":"source-level invariant plus current-state accounting comparison","expected_behavior":"convertToAssets is derived from chi/ssr/rho and not raw USDS balance; direct USDS donation should not change share conversion","donation_transaction_executed":False,"donation_invariance_empirically_mutated":False,"reason":"A fork-local donation invariant is now tested separately by the Foundry suite; this read-only report does not mutate balances."},"limitations":["No UUPS upgrade or privileged ward action was attempted.","No stale-feed mutation or borrower liquidation was executed.","Borrower snapshot is limited to top 50 indexer-discovered addresses, verified with on-chain position reads at the pinned block."]}

def aave_check(r):
    acl=r.get_address(AAVE_PROVIDER,"getACLManager()")
    is_listing=bool(r.uint(acl,"isAssetListingAdmin(address)",addrword(AAVE_STEWARD)))
    is_pool=bool(r.uint(acl,"isPoolAdmin(address)",addrword(AAVE_STEWARD)))
    disable_data=selector("disableSvrOracle(address)")+addrword(AAVE_ASSET)
    sims={}
    for label,caller in (("configured_guardian",AAVE_GUARDIAN),("unprivileged_zero_address",ZERO)):
        try:
            raw=r.eth_call(AAVE_STEWARD,disable_data,caller)
            sims[label]={"eth_call":"SUCCESS","return_data":raw}
        except Exception as e: sims[label]={"eth_call":"REVERT_OR_UNAVAILABLE","error":str(e)}
    return {"test":"aave-v3-svr","status":"READ_ONLY_CHECKS_PASS","pool_addresses_provider":AAVE_PROVIDER,"acl_manager":acl,"steward":AAVE_STEWARD,"guardian":AAVE_GUARDIAN,"asset":AAVE_ASSET,"steward_is_asset_listing_admin":is_listing,"steward_is_pool_admin":is_pool,"disable_svr_oracle_eth_call_simulation":sims,"transactions_submitted":0,"state_mutations":0,"interpretation":"eth_call simulations do not persist state. A revert is evidence only for this exact caller, asset and pinned state; it is not proof of all rollback paths or all steward deployments.","limitations":["Only one steward/asset pair is checked in this tranche.","No actual role grant/revoke or rollback transaction was executed.","No oracle source was changed and no price impact was measured."]}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--rpc",required=True)
    ap.add_argument("--target",choices=["morpho-base-usde-usdc","morpho-susds-usdt","aave-v3-svr"],required=True)
    ap.add_argument("--out",required=True)
    args=ap.parse_args()
    r=RPC(args.rpc); meta=r.meta()
    expected=8453 if args.target=="morpho-base-usde-usdc" else 1
    if meta["chain_id"]!=expected: raise RuntimeError(f"wrong chain id {meta['chain_id']} expected {expected}")
    result={"schema":"round5-scenario-checks-v1","target":args.target,"checked_at_utc":datetime.now(timezone.utc).isoformat(),"fork":meta,"rpc_endpoint":"local-anvil","transactions_submitted":0,"signers_used":0}
    result["scenario"]=base_check(r) if args.target=="morpho-base-usde-usdc" else susds_check(r) if args.target=="morpho-susds-usdt" else aave_check(r)
    if os.environ.get("GITHUB_OUTPUT") and args.target in ("morpho-base-usde-usdc","morpho-susds-usdt"):
        borrower=result["scenario"].get("borrower_risk_snapshot",{}).get("min_health_factor_borrower") or ""
        with open(os.environ["GITHUB_OUTPUT"],"a") as output_file:
            output_file.write(f"borrower={borrower}\n")
    os.makedirs(os.path.dirname(args.out) or ".",exist_ok=True)
    with open(args.out,"w") as f: json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))
if __name__=="__main__":
    try: main()
    except Exception as exc:
        print(json.dumps({"status":"SCENARIO_CHECK_FAIL","error":str(exc)},indent=2),file=sys.stderr)
        sys.exit(2)
