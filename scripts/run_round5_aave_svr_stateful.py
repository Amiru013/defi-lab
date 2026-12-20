#!/usr/bin/env python3
"""Fork-local Aave SVR rollback test. All mutations are reverted to an Anvil snapshot."""
import argparse, json, os, sys
from datetime import datetime, timezone
import requests
from Crypto.Hash import keccak

PROVIDER="0x2f39d218133AFaB8F2B819B1066c7E434Ad94E9e"
STEWARD="0x8b493f416f5f7933cc146b1899c069f2361cad60"
ASSET="0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
ZERO="0x"+"0"*40

def sel(sig):
 h=keccak.new(digest_bits=256); h.update(sig.encode()); return "0x"+h.hexdigest()[:8]
def aw(a): return a.lower().replace("0x","").rjust(64,"0")
def addr(raw): return "0x"+raw[-40:]
def uint(raw): return int(raw,16)
def dec(raw):
 h=raw[2:] if raw.startswith("0x") else raw
 return [int(h[i:i+64],16) for i in range(0,len(h),64) if len(h[i:i+64])==64]
class RPC:
 def __init__(self,url): self.url=url; self.i=0
 def call(self,m,p):
  self.i+=1; r=requests.post(self.url,json={"jsonrpc":"2.0","id":self.i,"method":m,"params":p},timeout=30); r.raise_for_status(); j=r.json()
  if j.get("error"): raise RuntimeError(f"{m}: {j['error']}")
  return j["result"]
 def eth_call(self,to,data,frm=None):
  tx={"to":to,"data":data}
  if frm: tx["from"]=frm
  return self.call("eth_call",[tx,"latest"])
 def send(self,frm,to,data):
  self.call("anvil_impersonateAccount",[frm])
  self.call("anvil_setBalance",[frm,hex(10**20)])
  tx=self.call("eth_sendTransaction",[{"from":frm,"to":to,"data":data,"gas":"0x7a120","gasPrice":"0x3b9aca00"}])
  self.call("anvil_mine",["0x1"])
  return tx
 def stop_impersonating(self,a):
  try:self.call("anvil_stopImpersonatingAccount",[a])
  except Exception:pass
def main():
 ap=argparse.ArgumentParser(); ap.add_argument("--rpc",required=True); ap.add_argument("--out",required=True); a=ap.parse_args()
 r=RPC(a.rpc); result={"schema":"round5-aave-svr-stateful-v1","checked_at_utc":datetime.now(timezone.utc).isoformat(),"mutations_local_only":True,"transactions_submitted_to_mainnet":0}
 snap=r.call("evm_snapshot",[])
 try:
  guardian=addr(r.eth_call(STEWARD,sel("guardian()")))
  owner=addr(r.eth_call(STEWARD,sel("owner()")))
  acl_admin=addr(r.eth_call(PROVIDER,sel("getACLAdmin()")))
  acl=addr(r.eth_call(PROVIDER,sel("getACLManager()")))
  oracle=addr(r.eth_call(PROVIDER,sel("getPriceOracle()")))
  cfg=dec(r.eth_call(STEWARD,sel("getOracleConfig(address)")+aw(ASSET)))
  cached,svr=addr(hex(cfg[0])[2:].rjust(64,"0")),addr(hex(cfg[1])[2:].rjust(64,"0"))
  current=addr(r.eth_call(oracle,sel("getSourceOfAsset(address)")+aw(ASSET)))
  is_listing=bool(uint(r.eth_call(acl,sel("isAssetListingAdmin(address)")+aw(STEWARD))))
  is_pool=bool(uint(r.eth_call(acl,sel("isPoolAdmin(address)")+aw(STEWARD))))
  result.update({"guardian_from_contract":guardian,"owner_from_contract":owner,"acl_admin":acl_admin,"acl_manager":acl,"aave_oracle":oracle,"asset":ASSET,"cached_non_svr_oracle":cached,"configured_svr_oracle":svr,"current_oracle_source":current,"steward_is_asset_listing_admin_before":is_listing,"steward_is_pool_admin_before":is_pool})
  if cached.lower()==ZERO.lower() or svr.lower()==ZERO.lower() or current.lower()!=svr.lower():
   result.update({"status":"PRECONDITION_NOT_MET","detail":"No cached previous oracle + active configured SVR feed for this asset at the pinned block; rollback path cannot be exercised for this asset."})
  else:
   unpriv= "0x000000000000000000000000000000000000dEaD"
   try:r.eth_call(STEWARD,sel("disableSvrOracle(address)")+aw(ASSET),unpriv); result["unprivileged_call"]="unexpected success"
   except Exception as e:result["unprivileged_call"]="reverted: "+str(e)
   try:
    r.eth_call(STEWARD,sel("disableSvrOracle(address)")+aw(ASSET),guardian)
    result["guardian_before_acl_restore"]="success"
   except Exception as e:result["guardian_before_acl_restore"]="reverted: "+str(e)
   if not is_listing and not is_pool:
    try:
     r.send(acl_admin,acl,sel("addAssetListingAdmin(address)")+aw(STEWARD))
     result["local_only_acl_grant"]="submitted_and_mined"
    except Exception as e:
     result["local_only_acl_grant"]="failed: "+str(e)
   now_listing=bool(uint(r.eth_call(acl,sel("isAssetListingAdmin(address)")+aw(STEWARD))))
   result["steward_is_asset_listing_admin_after_local_grant"]=now_listing
   if now_listing or is_pool:
    try:
     tx=r.send(guardian,STEWARD,sel("disableSvrOracle(address)")+aw(ASSET))
     after=addr(r.eth_call(oracle,sel("getSourceOfAsset(address)")+aw(ASSET)))
     result.update({"guardian_rollback_tx_local":tx,"oracle_source_after_rollback":after,"rollback_restored_cached_oracle":after.lower()==cached.lower(),"status":"STATEFUL_ROLLBACK_TEST_PASS" if after.lower()==cached.lower() else "STATEFUL_ROLLBACK_TEST_FAIL"})
    except Exception as e:
     result.update({"guardian_rollback_local_tx":"failed: "+str(e),"status":"ROLLBACK_BLOCKED"})
   else:
    result["status"]="ACL_RESTORE_FAILED"
 finally:
  r.call("evm_revert",[snap])
  r.stop_impersonating(guardian if "guardian" in locals() else ZERO)
  r.stop_impersonating(acl_admin if "acl_admin" in locals() else ZERO)
 result["fork_state_reverted"]=True
 os.makedirs(os.path.dirname(a.out) or ".",exist_ok=True)
 with open(a.out,"w") as f:json.dump(result,f,indent=2)
 print(json.dumps(result,indent=2))
 if result.get("status") in ("STATEFUL_ROLLBACK_TEST_FAIL","ACL_RESTORE_FAILED","ROLLBACK_BLOCKED"):sys.exit(2)
if __name__=="__main__":
 try:main()
 except Exception as e:print(json.dumps({"status":"STATEFUL_CHECK_ERROR","error":str(e)},indent=2),file=sys.stderr);sys.exit(2)
