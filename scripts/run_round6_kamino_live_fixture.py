#!/usr/bin/env python3
"""Export a read-only, current Kamino NOPAL obligation + reserve fixture for LiteSVM.

No transaction is signed or submitted. The fixture is consumed only by a local LiteSVM test.
"""
import argparse, base64, hashlib, json, os, struct, sys, time
from datetime import datetime, timezone
import requests
from solders.pubkey import Pubkey

KLEND="KLend2g3cP87fffoy8q1mQqGKjrxjC8boSyAYavgmjD"
SCOPE="HFn8GnPADiny6XqUoWE8uRPPxb29ikn4yTuPa9MF2fWJ"
MARKET="HMNm3ZrAvG4zKVv5zpMDA6DKduc612156RUsdAAZf4TC"
NOPAL_RESERVE="nusghtnbEsKDW9xKfj2sUwHRrkkot9k8khtsVncQHsH"
OBLIGATION_SIZE=3344
RPCS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"]
def u32(b,o): return struct.unpack_from("<I",b,o)[0]
def u64(b,o): return struct.unpack_from("<Q",b,o)[0]
def u128(b,o): return int.from_bytes(b[o:o+16],"little")
def b58(b):
 return str(Pubkey.from_bytes(bytes(b)))
def b58decode(value):
 alphabet="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
 n=0
 for char in value:
  n=n*58+alphabet.index(char)
 raw=n.to_bytes((n.bit_length()+7)//8,"big") if n else b""
 zeros=len(value)-len(value.lstrip("1"))
 return bytes(zeros)+raw
def parse_pyth_lazer_payload(payload):
 # Scope v0.45 uses Kamino's Pyth Lazer protocol 0.32.0 tagged-property layout:
 # magic:u32, timestamp_us:u64, channel_id:u8, feeds_len:u8,
 # then feed_id:u32, properties_len:u8, followed by PriceFeedProperty tags.
 if len(payload)<14 or u32(payload,0)!=2479346549: return []
 payload_ts=u64(payload,4)
 channel=payload[12]
 feed_count=payload[13]
 pos=14
 out=[]
 for _ in range(feed_count):
  if pos+5>len(payload): return []
  feed_id=struct.unpack_from("<I",payload,pos)[0]; pos+=4
  prop_count=payload[pos]; pos+=1
  row={"feed_id":feed_id,"payload_timestamp_us":payload_ts,"channel_id":channel}
  for _ in range(prop_count):
   if pos>=len(payload): return []
   prop=payload[pos]; pos+=1
   if prop in (0,1,2,5,10,11):
    if pos+8>len(payload): return []
    value=struct.unpack_from("<q",payload,pos)[0]; pos+=8
    key={0:"price",1:"best_bid",2:"best_ask",5:"confidence",10:"ema_price",11:"ema_confidence"}[prop]
    row[key]=value if value!=0 else None
   elif prop==3:
    if pos+2>len(payload): return []
    row["publisher_count"]=struct.unpack_from("<H",payload,pos)[0]; pos+=2
   elif prop==4:
    if pos+2>len(payload): return []
    row["exponent"]=struct.unpack_from("<h",payload,pos)[0]; pos+=2
   elif prop in (6,7,8,12):
    if pos+1>len(payload): return []
    present=payload[pos]; pos+=1
    if present:
     if prop==6:
      if pos+8>len(payload): return []
      value=struct.unpack_from("<q",payload,pos)[0]; pos+=8
      row["funding_rate"]=value
     else:
      if pos+8>len(payload): return []
      value=struct.unpack_from("<Q",payload,pos)[0]; pos+=8
      key={7:"funding_timestamp_us",8:"funding_rate_interval_us",12:"feed_update_timestamp_us"}[prop]
      row[key]=value
    else:
     key={6:"funding_rate",7:"funding_timestamp_us",8:"funding_rate_interval_us",12:"feed_update_timestamp_us"}[prop]
     row[key]=None
   elif prop==9:
    if pos+2>len(payload): return []
    row["market_session"]=struct.unpack_from("<h",payload,pos)[0]; pos+=2
   else:
    # Unknown property tags are not silently reinterpreted.
    return []
  out.append(row)
 return out
def parse_pyth_lazer_solana_message(message):
 if len(message)<102 or u32(message,0)!=2182742457: return []
 payload_len=struct.unpack_from("<H",message,100)[0]
 if len(message)<102+payload_len: return []
 return parse_pyth_lazer_payload(message[102:102+payload_len])
class Rpc:
 def __init__(self): self.s=requests.Session(); self.endpoint=None; self.i=0
 def call(self,method,params):
  errors=[]
  for endpoint in ([self.endpoint] if self.endpoint else [])+ [x for x in RPCS if x!=self.endpoint]:
   try:
    self.i+=1; r=self.s.post(endpoint,json={"jsonrpc":"2.0","id":self.i,"method":method,"params":params},timeout=(15,120)); r.raise_for_status(); j=r.json()
    if j.get("error"): raise RuntimeError(j["error"])
    self.endpoint=endpoint; return j["result"]
   except Exception as e: errors.append({"rpc":endpoint,"error":str(e)})
  raise RuntimeError(json.dumps({"method":method,"errors":errors}))
def account_record(pubkey,value):
 if value is None: raise RuntimeError(f"required account missing: {pubkey}")
 return {"pubkey":pubkey,"lamports":int(value["lamports"]),"owner":value["owner"],
  "executable":bool(value["executable"]),"rent_epoch":int(value.get("rentEpoch",0)),
  "data_hex":base64.b64decode(value["data"][0]).hex()}
def main():
 ap=argparse.ArgumentParser(); ap.add_argument("--out",required=True); a=ap.parse_args()
 rpc=Rpc(); slot_ctx=rpc.call("getSlot",[{"commitment":"finalized"}])
 epoch_info=rpc.call("getEpochInfo",[{"commitment":"finalized"}])
 block_time=rpc.call("getBlockTime",[slot_ctx])
 result=rpc.call("getProgramAccounts",[KLEND,{"encoding":"base64","commitment":"finalized","withContext":True,
  "filters":[{"dataSize":OBLIGATION_SIZE},{"memcmp":{"offset":32,"bytes":MARKET}}]}])
 slot=int(result["context"]["slot"]); rows=[]
 for item in result["value"]:
  v=item["account"]; raw=base64.b64decode(v["data"][0])
  if v["owner"]!=KLEND or len(raw)!=OBLIGATION_SIZE: continue
  if raw[2287]!=1: continue
  debt=u128(raw,2208)
  referrer=raw[2288:2320]
  deposit_reserves=[]; borrow_reserves=[]
  for i in range(8):
   o=96+i*136; key=raw[o:o+32]
   if key!=bytes(32): deposit_reserves.append(b58(key))
  for i in range(5):
   o=1208+i*200; key=raw[o:o+32]
   if key!=bytes(32): borrow_reserves.append(b58(key))
  reserves=sorted(set(deposit_reserves+borrow_reserves))
  referrer_present=referrer!=bytes(32)
  rows.append({"obligation":item["pubkey"],"debt_value_sf":str(debt),"last_update_slot":u64(raw,16),
   "stale_flag":raw[24],"referrer_present":referrer_present,"referrer":b58(referrer) if referrer_present else None,
   "deposit_reserves":deposit_reserves,"borrow_reserves":borrow_reserves,"reserves":reserves})
 eligible=[x for x in rows if NOPAL_RESERVE in x["deposit_reserves"] and x["reserves"]]
 if not eligible: raise RuntimeError("no active-debt obligation using NOPAL collateral found")
 chosen=max(eligible,key=lambda x:int(x["debt_value_sf"]))
 program_pk=Pubkey.from_string(KLEND)
 eligible_with_referrers=[]
 all_referrer_token_states=[]
 for obligation_row in eligible:
  row_referrer_states=[]
  if obligation_row["referrer_present"]:
   referrer_pk=Pubkey.from_string(obligation_row["referrer"])
   for reserve in obligation_row["borrow_reserves"]:
    reserve_pk=Pubkey.from_string(reserve)
    state_pk,_=Pubkey.find_program_address([b"referrer_acc",bytes(referrer_pk),bytes(reserve_pk)],program_pk)
    row_referrer_states.append(str(state_pk))
  all_referrer_token_states.extend(row_referrer_states)
  eligible_with_referrers.append({**obligation_row,"referrer_token_states":row_referrer_states})
 referrer_token_states=next(x["referrer_token_states"] for x in eligible_with_referrers if x["obligation"]==chosen["obligation"])
 all_reserves=sorted(set(reserve for obligation_row in eligible for reserve in obligation_row["reserves"]))
 addresses=[MARKET]+[x["obligation"] for x in eligible]+all_reserves+sorted(set(all_referrer_token_states))
 accounts=rpc.call("getMultipleAccounts",[addresses,{"encoding":"base64","commitment":"finalized"}])
 values=accounts["value"]
 if len(values)!=len(addresses): raise RuntimeError("getMultipleAccounts returned unexpected result length")
 nopal_index=addresses.index(NOPAL_RESERVE)
 nopal_raw=base64.b64decode(values[nopal_index]["data"][0])
 # Cross-market inventory: discover every KLend reserve using the NOPAL mint,
 # then count active-debt obligations that actually list each reserve as collateral.
 nopal_mint="GArhnnDj3GYhmQeApKVXaRv4TQFwhPcs3SNF6FXsTeXq"
 if len(nopal_raw)!=8624 or b58(nopal_raw[128:160])!=nopal_mint:
  raise RuntimeError("Pinned KLend Reserve layout check failed for NOPAL mint at offset 128")
 reserve_scan=rpc.call("getProgramAccounts",[KLEND,{"encoding":"base64","commitment":"finalized","withContext":True,
  "filters":[{"dataSize":8624},{"memcmp":{"offset":128,"bytes":nopal_mint}}]}])
 nopal_market_inventory=[]
 for reserve_item in reserve_scan["value"]:
  reserve_raw=base64.b64decode(reserve_item["account"]["data"][0])
  if reserve_item["account"]["owner"]!=KLEND or len(reserve_raw)!=8624:
   continue
  market_key=b58(reserve_raw[32:64])
  market_obligations=rpc.call("getProgramAccounts",[KLEND,{"encoding":"base64","commitment":"finalized","withContext":True,
   "filters":[{"dataSize":OBLIGATION_SIZE},{"memcmp":{"offset":32,"bytes":market_key}}]}])
  active_debt_positions=0
  nopal_collateral_positions=0
  positive_stored_debt_positions=0
  aggregate_debt_value_sf=0
  for obligation_item in market_obligations["value"]:
   obligation_raw=base64.b64decode(obligation_item["account"]["data"][0])
   if obligation_raw[2287]!=1:
    continue
   active_debt_positions+=1
   debt_value_sf=u128(obligation_raw,2208)
   if debt_value_sf>0:
    positive_stored_debt_positions+=1
   aggregate_debt_value_sf+=debt_value_sf
   has_nopal=False
   for deposit_idx in range(8):
    deposit_offset=96+deposit_idx*136
    if obligation_raw[deposit_offset:deposit_offset+32]==bytes(Pubkey.from_string(reserve_item["pubkey"])):
     has_nopal=True
     break
   if has_nopal:
    nopal_collateral_positions+=1
  nopal_market_inventory.append({
   "reserve":reserve_item["pubkey"],"market":market_key,
   "active_debt_positions":active_debt_positions,"positive_stored_debt_positions":positive_stored_debt_positions,
   "active_nopal_collateral_positions":nopal_collateral_positions,
   "aggregate_active_debt_value_sf":str(aggregate_debt_value_sf),
   "market_scan_slot":int(market_obligations["context"]["slot"])
  })
 nopal_market_inventory.sort(key=lambda x:x["market"])
 # Obtain executable Jupiter quotes in both directions to test whether oracle
 # collateral value can be monetized through a buy-deposit-borrow loop.
 usdc_mint="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
 nopal_market_liquidity={"quote_api":"https://lite-api.jup.ag/swap/v1/quote","status":"unavailable"}
 try:
  supply_result=rpc.call("getTokenSupply",[nopal_mint,{"commitment":"finalized"}])
  nopal_decimals=int(supply_result["value"]["decimals"])
  quote_rows=[]
  quote_requests=[]
  for usd_amount in (100,1000,5000,10000):
   quote_requests.append(("USDC_to_NOPAL",str(usd_amount*1_000_000),usdc_mint,nopal_mint))
  for nopal_amount in (1,100,1000,5000,10000):
   quote_requests.append(("NOPAL_to_USDC",str(nopal_amount*(10**nopal_decimals)),nopal_mint,usdc_mint))
  for direction,amount,input_mint,output_mint in quote_requests:
   try:
    quote_response=requests.get("https://lite-api.jup.ag/swap/v1/quote",
     params={"inputMint":input_mint,"outputMint":output_mint,"amount":amount,"slippageBps":50,"swapMode":"ExactIn"},
     timeout=(10,30))
    quote_response.raise_for_status()
    quote=quote_response.json()
    out_amount=int(quote["outAmount"])
    in_amount=int(quote["inAmount"])
    if direction=="USDC_to_NOPAL":
     implied_price=(in_amount/1_000_000)/(out_amount/(10**nopal_decimals)) if out_amount else None
    else:
     implied_price=(out_amount/1_000_000)/(in_amount/(10**nopal_decimals)) if in_amount else None
    quote_rows.append({"direction":direction,"in_amount":str(in_amount),"out_amount":str(out_amount),
     "implied_average_price_usd":implied_price,"price_impact_pct":quote.get("priceImpactPct"),
     "context_slot":quote.get("contextSlot"),"route_labels":[x.get("swapInfo",{}).get("label") for x in quote.get("routePlan",[])]})
   except Exception as quote_exc:
    quote_rows.append({"direction":direction,"input_amount":amount,"status":"error","error":str(quote_exc)})
  nopal_market_liquidity={"status":"complete","nopal_decimals":nopal_decimals,
   "nopal_token_supply_raw":str(supply_result["value"]["amount"]),"quotes":quote_rows}
 except Exception as exc:
  nopal_market_liquidity={"status":"error","error":str(exc)}
 scope_prices=b58(nopal_raw[5112:5144])
 # A live obligation can borrow against reserves whose oracle accounts differ
 # from NOPAL's Scope account. Export every configured oracle dependency for
 # every collateral/debt reserve so LiteSVM can perform genuine refreshes.
 null_key=bytes(Pubkey.from_string("nu11111111111111111111111111111111111111111"))
 oracle_addresses=set()
 for reserve in all_reserves:
  reserve_raw=base64.b64decode(values[addresses.index(reserve)]["data"][0])
  for offset in (5112,5160,5192,5224):  # TokenInfo layout: Scope, Switchboard price/TWAP, Pyth
   key=reserve_raw[offset:offset+32]
   if key not in (bytes(32),null_key):
    oracle_addresses.add(b58(key))
 for oracle in sorted(oracle_addresses):
  if oracle not in addresses: addresses.append(oracle)
 accounts=rpc.call("getMultipleAccounts",[addresses,{"encoding":"base64","commitment":"finalized"}])
 values=accounts["value"]
 if len(values)!=len(addresses): raise RuntimeError("getMultipleAccounts returned unexpected result length after oracle dependency expansion")
 # Align LiteSVM's Clock timestamp with the exact account-batch slot, not the
 # earlier getSlot/programAccounts context, so 180s oracle freshness is tested
 # against a coherent snapshot.
 block_time=rpc.call("getBlockTime",[int(accounts["context"]["slot"])])
 # Some public RPCs return null for recent finalized slots. A zero Clock timestamp
 # would make every zero-valued synthetic timestamp appear fresh, invalidating stale-feed tests.
 if block_time is None:
  block_time=int(time.time())
 if block_time <= 0:
  raise RuntimeError(f"invalid block_time for LiteSVM freshness checks: {block_time}")
 referrer_set=set(all_referrer_token_states)
 fixture_accounts=[]
 for k,v in zip(addresses,values):
  if v is None and k in referrer_set:
   continue
  fixture_accounts.append(account_record(k,v))
 core_accounts={MARKET,*[x["obligation"] for x in eligible],*all_reserves,*referrer_set}
 for arow in fixture_accounts:
  if arow["pubkey"] in core_accounts and arow["owner"]!=KLEND:
   raise RuntimeError(f"unexpected KLend owner for core account {arow['pubkey']}: {arow['owner']}")
  if arow["pubkey"]==scope_prices and arow["owner"]!=SCOPE:
   raise RuntimeError(f"unexpected Scope owner for NOPAL oracle account {scope_prices}: {arow['owner']}")
 oracle_set=oracle_addresses
 missing=[x for x in oracle_set if x not in {row["pubkey"] for row in fixture_accounts}]
 if missing: raise RuntimeError(f"oracle dependency accounts missing from fixture: {missing}")
 # Scope OraclePrices stores its OracleMappings address immediately after the
 # 8-byte Anchor discriminator. Export that account too so we can inspect the
 # upstream Pyth Lazer feed's ref-price and confidence configuration rather
 # than assuming the synthetic Spot move is publishable.
 scope_raw=bytes.fromhex(next(x["data_hex"] for x in fixture_accounts if x["pubkey"]==scope_prices))
 scope_mappings=b58(scope_raw[8:40])
 mapping_result=rpc.call("getMultipleAccounts",[[scope_mappings],{"encoding":"base64","commitment":"finalized"}])
 mapping_value=mapping_result["value"][0]
 mapping_record=account_record(scope_mappings,mapping_value)
 if mapping_record["owner"]!=SCOPE:
  raise RuntimeError(f"unexpected Scope owner for OracleMappings {scope_mappings}: {mapping_record['owner']}")
 mapping_raw=bytes.fromhex(mapping_record["data_hex"])
 # Export Pyth Lazer's on-chain trusted-signer registry. Scope verifies the
 # Ed25519 signer against this registry before accepting a Lazer payload.
 pyth_program="pytd2yyk641x7ak7mkaasSJVXh6YYZnC7wTmtgAyxPt"
 pyth_storage="3rdJbqfnagQ4yx9HXJViD4zc4xpiSqmFsKpPuSCQVyQL"
 pyth_result=rpc.call("getMultipleAccounts",[[pyth_storage],{"encoding":"base64","commitment":"finalized"}])
 pyth_storage_record=account_record(pyth_storage,pyth_result["value"][0])
 if pyth_storage_record["owner"]!=pyth_program:
  raise RuntimeError(f"unexpected owner for Pyth Lazer signer registry {pyth_storage}: {pyth_storage_record['owner']}")
 pyth_program_account=rpc.call("getAccountInfo",[pyth_program,{"encoding":"base64","commitment":"finalized"}])["value"]
 pyth_program_record=account_record(pyth_program,pyth_program_account)
 upgradeable_loader="BPFLoaderUpgradeab1e11111111111111111111111"
 if pyth_program_record["owner"]!=upgradeable_loader or not pyth_program_record["executable"]:
  raise RuntimeError(f"Pyth Lazer program is not an executable Upgradeable Loader program: owner={pyth_program_record['owner']}")
 pyth_program_raw=bytes.fromhex(pyth_program_record["data_hex"])
 if len(pyth_program_raw)<36:
  raise RuntimeError("Pyth Lazer program account is too short to contain ProgramData address")
 programdata_address=b58(pyth_program_raw[4:36])
 programdata_value=rpc.call("getMultipleAccounts",[[programdata_address],{"encoding":"base64","commitment":"finalized"}])["value"][0]
 programdata_record=account_record(programdata_address,programdata_value)
 if programdata_record["owner"]!=upgradeable_loader:
  raise RuntimeError(f"Pyth Lazer ProgramData has unexpected owner: {programdata_record['owner']}")
 programdata_raw=bytes.fromhex(programdata_record["data_hex"])
 if len(programdata_raw)<13:
  raise RuntimeError("Pyth Lazer ProgramData account is too short")
 authority_option=programdata_raw[12]
 if authority_option not in (0,1):
  raise RuntimeError(f"invalid ProgramData upgrade authority option: {authority_option}")
 upgrade_authority=b58(programdata_raw[13:45]) if authority_option==1 else None
 pyth_storage_raw=bytes.fromhex(pyth_storage_record["data_hex"])
 if len(pyth_storage_raw)!=381:
  raise RuntimeError(f"Pyth Lazer Solana Storage layout mismatch: expected 381 bytes, got {len(pyth_storage_raw)}")
 signer_count=pyth_storage_raw[80]
 if signer_count==0 or signer_count>2:
  raise RuntimeError(f"Pyth Lazer Ed25519 trusted signer count is outside contract limits: {signer_count}")
 trusted_signers=[]
 for signer_idx in range(signer_count):
  signer_offset=81+signer_idx*40
  trusted_signers.append({
   "pubkey":b58(pyth_storage_raw[signer_offset:signer_offset+32]),
   "expires_at":int.from_bytes(pyth_storage_raw[signer_offset+32:signer_offset+40],"little",signed=True)
  })
 ecdsa_count=pyth_storage_raw[281]
 if ecdsa_count>2:
  raise RuntimeError(f"Pyth Lazer ECDSA signer registry exceeds crate capacity 2: {ecdsa_count}")
 trusted_ecdsa_signers=[]
 for signer_idx in range(ecdsa_count):
  signer_offset=282+signer_idx*28
  trusted_ecdsa_signers.append({
   "address_hex":pyth_storage_raw[signer_offset:signer_offset+20].hex(),
   "expires_at":int.from_bytes(pyth_storage_raw[signer_offset+20:signer_offset+28],"little",signed=True)
  })
 top_authority=b58(pyth_storage_raw[8:40])
 if top_authority==str(Pubkey.default()):
  raise RuntimeError("Pyth Lazer Storage top_authority is the default pubkey")
 for signer in trusted_signers:
  if signer["pubkey"]==str(Pubkey.default()):
   raise RuntimeError("Pyth Lazer trusted signer registry contains a default signer")
  if signer["expires_at"]<=block_time:
   raise RuntimeError(f"Pyth Lazer trusted signer is expired at fixture block_time: {signer}")
 for signer in trusted_ecdsa_signers:
  if signer["address_hex"]=="00"*20 or signer["expires_at"]<=block_time:
   raise RuntimeError(f"Pyth Lazer ECDSA signer is default or expired at fixture block_time: {signer}")
 pyth_signer_registry={
  "program_id":pyth_program,
  "storage":pyth_storage,
  "top_authority":top_authority,
  "treasury":b58(pyth_storage_raw[40:72]),
  "single_update_fee_lamports":u64(pyth_storage_raw,72),
  "trusted_signer_count":signer_count,
  "trusted_signers":trusted_signers,
  "trusted_ecdsa_signer_count":ecdsa_count,
  "trusted_ecdsa_signers":trusted_ecdsa_signers,
  "registry_layout":"Anchor Storage: top_authority, treasury, fee, Ed25519 signer slots, ECDSA signer slots, reserved bytes",
  "program_account_owner":pyth_program_record["owner"],
  "programdata_account":programdata_address,
  "programdata_account_owner":programdata_record["owner"],
  "upgrade_authority_option":authority_option,
  "upgrade_authority":upgrade_authority
 }
 # Current Scope OracleMappings zero-copy layout, including the 8-byte discriminator.
 price_types_offset=8+512*32
 tolerance_offset=price_types_offset+512
 twap_enabled_offset=tolerance_offset+512*2
 ref_price_offset=twap_enabled_offset+512
 generic_offset=ref_price_offset+512*2
 entry=505
 generic_entry=generic_offset+entry*20
 ref_idx=struct.unpack_from("<H",mapping_raw,ref_price_offset+entry*2)[0]
 ref_generic=generic_offset+ref_idx*20
 oracle_prices_offset=8+32
 dated_price_size=56
 ref_price_offset_bytes=oracle_prices_offset+ref_idx*dated_price_size
 ref_price_record={
  "entry":ref_idx,
  "price_info_account":b58(mapping_raw[8+ref_idx*32:8+(ref_idx+1)*32]),
  "price_type":mapping_raw[price_types_offset+ref_idx],
  "ref_price_index":struct.unpack_from("<H",mapping_raw,ref_price_offset+ref_idx*2)[0],
  "twap_enabled_bitmask":mapping_raw[twap_enabled_offset+ref_idx],
  "generic_hex":mapping_raw[ref_generic:ref_generic+20].hex(),
  "fixed_price_value":u64(mapping_raw,ref_generic),
  "fixed_price_exp":u64(mapping_raw,ref_generic+8),
  "price_value":u64(scope_raw,ref_price_offset_bytes),
  "price_exp":u64(scope_raw,ref_price_offset_bytes+8),
  "last_updated_slot":u64(scope_raw,ref_price_offset_bytes+16),
  "unix_timestamp":u64(scope_raw,ref_price_offset_bytes+24)
 }
 spot_offset_bytes=oracle_prices_offset+entry*dated_price_size
 spot_value=u64(scope_raw,spot_offset_bytes)
 spot_exp=u64(scope_raw,spot_offset_bytes+8)
 ref_value=ref_price_record["price_value"]
 ref_exp=ref_price_record["price_exp"]
 # Compare normalized integer prices without floating-point rounding.
 common_exp=max(spot_exp,ref_exp)
 spot_scaled=spot_value*10**(common_exp-spot_exp)
 ref_scaled=ref_value*10**(common_exp-ref_exp)
 diff_bps=(abs(spot_scaled-ref_scaled)*10000)//ref_scaled if ref_scaled else None
 tolerance_bps=struct.unpack_from("<H",mapping_raw,tolerance_offset+entry*2)[0]
 ref_price_record["current_spot_value"]=spot_value
 ref_price_record["current_spot_exp"]=spot_exp
 ref_price_record["current_spot_diff_bps"]=diff_bps
 ref_price_record["ref_tolerance_bps"]=tolerance_bps
 ref_price_record["current_spot_within_ref_guard"]=(diff_bps is not None and diff_bps<=tolerance_bps)
 ref_price_record["reference_age_seconds"]=max(0,block_time-ref_price_record["unix_timestamp"])
 synthetic_30pct_value=(spot_value*70)//100
 synthetic_scaled=synthetic_30pct_value*10**(common_exp-spot_exp)
 synthetic_diff_bps=(abs(synthetic_scaled-ref_scaled)*10000)//ref_scaled if ref_scaled else None
 ref_price_record["synthetic_spot_minus_30pct_value"]=synthetic_30pct_value
 ref_price_record["synthetic_minus_30pct_diff_bps"]=synthetic_diff_bps
 ref_price_record["synthetic_minus_30pct_within_ref_guard"]=(synthetic_diff_bps is not None and synthetic_diff_bps<=tolerance_bps)
 if mapping_raw[price_types_offset+ref_idx] != 23:
  raise RuntimeError(f"NOPAL Pyth Lazer reference entry {ref_idx} is not FixedPrice (type 23)")
 if ref_price_record["fixed_price_value"] != ref_price_record["price_value"] or ref_price_record["fixed_price_exp"] != ref_price_record["price_exp"]:
  raise RuntimeError("NOPAL fixed reference entry does not match its configured fixed-price mapping")
 if ref_price_record["reference_age_seconds"] > 180:
  raise RuntimeError(f"NOPAL Pyth Lazer reference price is stale: {ref_price_record['reference_age_seconds']}s")
 if not ref_price_record["current_spot_within_ref_guard"]:
  raise RuntimeError("current NOPAL Pyth Lazer Spot is outside its configured reference-price guard")
 if ref_price_record["synthetic_minus_30pct_within_ref_guard"]:
  raise RuntimeError("synthetic -30% Spot unexpectedly passes the configured Pyth Lazer reference-price guard")
 pyth_config={
  "oracle_mappings":scope_mappings,
  "entry":entry,
  "price_type":mapping_raw[price_types_offset+entry],
  "ref_price_index":ref_idx,
  "ref_price_tolerance_bps":struct.unpack_from("<H",mapping_raw,tolerance_offset+entry*2)[0],
  "twap_enabled_bitmask":mapping_raw[twap_enabled_offset+entry],
  "feed_id":struct.unpack_from("<H",mapping_raw,generic_entry)[0],
  "exponent":mapping_raw[generic_entry+2],
  "bid_ask_spread_factor":struct.unpack_from("<I",mapping_raw,generic_entry+3)[0],
  "ema_enabled":bool(mapping_raw[generic_entry+7]),
  "ema_confidence_factor":struct.unpack_from("<I",mapping_raw,generic_entry+8)[0],
  "price_confidence_factor":struct.unpack_from("<I",mapping_raw,generic_entry+12)[0],
  "ref_price":ref_price_record,
  "trusted_signer_registry":pyth_signer_registry
 }
 # Public Pyth Pro symbology lookup identifies the feed and its published metadata.
 pyth_feed_metadata={"lookup_status":"unavailable"}
 try:
  symbols_response=requests.get("https://pyth.dourolabs.app/v1/symbols",timeout=(10,45))
  symbols_response.raise_for_status()
  symbols_payload=symbols_response.json()
  symbols_rows=symbols_payload if isinstance(symbols_payload,list) else symbols_payload.get("data",symbols_payload.get("feeds",[]))
  matches=[row for row in symbols_rows if int(row.get("pyth_lazer_id",-1))==int(pyth_config["feed_id"])]
  if len(matches)==1:
   pyth_feed_metadata={"lookup_status":"matched","metadata":matches[0]}
  elif len(matches)>1:
   pyth_feed_metadata={"lookup_status":"ambiguous","matches":matches}
  else:
   pyth_feed_metadata={"lookup_status":"not_found","rows_checked":len(symbols_rows)}
 except Exception as exc:
  pyth_feed_metadata={"lookup_status":"error","error":str(exc)}
 pyth_config["feed_metadata"]=pyth_feed_metadata
 # Inspect recent public on-chain Pyth Lazer VerifyMessage CPIs. Their signatures
 # were accepted by the deployed verifier in successful Mainnet transactions.
 stored_spot_ts_us=u64(scope_raw,spot_offset_bytes+32)
 recent_signed_feed_updates=[]
 signed_scan_status={"status":"not_started"}
 try:
  verify_discriminator=hashlib.sha256(b"global:verify_message").digest()[:8]
  recent_signatures=rpc.call("getSignaturesForAddress",[pyth_program,{"limit":100,"commitment":"finalized"}])
  seen_messages=set()
  observed_feed_ids=set()
  for signature_row in recent_signatures:
   signature=signature_row["signature"]
   tx_result=rpc.call("getTransaction",[signature,{"encoding":"json","commitment":"finalized","maxSupportedTransactionVersion":1}])
   if not tx_result or not tx_result.get("meta") or tx_result["meta"].get("err") is not None:
    continue
   message_obj=tx_result["transaction"]["message"]
   account_keys=[x if isinstance(x,str) else x.get("pubkey") for x in message_obj.get("accountKeys",[])]
   instructions=list(message_obj.get("instructions",[]))
   for group in tx_result["meta"].get("innerInstructions") or []:
    instructions.extend(group.get("instructions",[]))
   for instruction in instructions:
    program_id=instruction.get("programId")
    if program_id is None:
     program_index=instruction.get("programIdIndex")
     if program_index is None or int(program_index)>=len(account_keys):
      continue
     program_id=account_keys[int(program_index)]
    if program_id!=pyth_program:
     continue
    try:
     instruction_data=b58decode(instruction["data"])
     if instruction_data[:8]!=verify_discriminator or len(instruction_data)<12:
      continue
     message_len=u32(instruction_data,8)
     signed_message=instruction_data[12:12+message_len]
     if len(signed_message)!=message_len or signed_message in seen_messages:
      continue
     seen_messages.add(signed_message)
     for feed in parse_pyth_lazer_solana_message(signed_message):
      observed_feed_ids.add(int(feed["feed_id"]))
      if int(feed["feed_id"])!=3273:
       continue
      feed_ts=feed.get("feed_update_timestamp_us")
      price_value=feed.get("price")
      exponent=feed.get("exponent")
      if feed_ts is None or price_value is None or exponent is None or price_value<=0:
       continue
      feed_exp=-int(exponent)
      common_exp=max(feed_exp,int(ref_price_record["price_exp"]))
      price_scaled=int(price_value)*10**(common_exp-feed_exp)
      reference_scaled=int(ref_price_record["price_value"])*10**(common_exp-int(ref_price_record["price_exp"]))
      current_scaled=int(ref_price_record["current_spot_value"])*10**(common_exp-int(ref_price_record["current_spot_exp"]))
      diff_bps=(abs(price_scaled-reference_scaled)*10000)//reference_scaled if reference_scaled else None
      vs_current_bps=((price_scaled-current_scaled)*10000)//current_scaled if current_scaled else None
      age_seconds=block_time-(int(feed_ts)//1_000_000)
      newer_than_stored=int(feed_ts)>stored_spot_ts_us
      within_guard=diff_bps is not None and diff_bps<=int(ref_price_record["ref_tolerance_bps"])
      fresh_for_kamino=0<=age_seconds<=180
      recent_signed_feed_updates.append({
       "transaction_signature":signature,"transaction_slot":int(tx_result["slot"]),
       "feed_id":int(feed["feed_id"]),"price_value":int(price_value),"price_exponent":int(exponent),
       "confidence_value":feed.get("confidence"),"publisher_count":feed.get("publisher_count"),
       "publisher_count_meets_minimum":feed.get("publisher_count") is not None and int(feed["publisher_count"])>=2,
       "feed_update_timestamp_us":int(feed_ts),"payload_timestamp_us":int(feed["payload_timestamp_us"]),
       "age_seconds":age_seconds,"newer_than_stored_scope_timestamp":newer_than_stored,
       "within_scope_reference_guard":within_guard,"fresh_for_kamino_180s":fresh_for_kamino,
       "diff_from_reference_bps":diff_bps,"diff_from_live_spot_bps":vs_current_bps,
       "adverse_to_live_spot":bool(price_scaled<current_scaled),
       "candidate_for_stale_selection":bool(newer_than_stored and within_guard and fresh_for_kamino),
       "candidate_for_downward_stale_selection":bool(newer_than_stored and within_guard and fresh_for_kamino and price_scaled<current_scaled),
       "signer_pubkey":b58(signed_message[68:100]),"signed_message_hex":signed_message.hex()
      })
    except Exception:
     continue
  recent_signed_feed_updates.sort(key=lambda x:x["feed_update_timestamp_us"],reverse=True)
  signed_scan_status={"status":"complete","pyth_program_transactions_scanned":len(recent_signatures),
   "unique_verified_message_payloads":len(seen_messages),"observed_feed_ids":sorted(observed_feed_ids),"matching_feed_updates":len(recent_signed_feed_updates),
   "stored_spot_feed_update_timestamp_us":stored_spot_ts_us}
 except Exception as exc:
  signed_scan_status={"status":"error","error":str(exc),"stored_spot_feed_update_timestamp_us":stored_spot_ts_us}
 eligible_signed_updates=[x for x in recent_signed_feed_updates if x["candidate_for_stale_selection"]]
 downward_signed_updates=[x for x in recent_signed_feed_updates if x.get("candidate_for_downward_stale_selection")]
 if eligible_signed_updates:
  candidate_prices=[int(x["price_value"]) for x in eligible_signed_updates]
  signed_price_range_bps=((max(candidate_prices)-min(candidate_prices))*10000)//max(1,int(ref_price_record["current_spot_value"]))
 else:
  signed_price_range_bps=0
 signed_scan_status["stored_spot_age_seconds"]=block_time-(stored_spot_ts_us//1_000_000)
 signed_scan_status["eligible_newer_signed_updates"]=len(eligible_signed_updates)
 signed_scan_status["downward_signed_update_candidates"]=len(downward_signed_updates)
 signed_scan_status["eligible_signed_price_range_bps"]=signed_price_range_bps
 pyth_config["recent_signed_feed_scan"]=signed_scan_status
 pyth_config["recent_signed_feed_updates"]=recent_signed_feed_updates
 fixture_accounts.append(pyth_storage_record)
 fixture_accounts.append(mapping_record)
 nopal_raw=bytes.fromhex(next(x["data_hex"] for x in fixture_accounts if x["pubkey"]==NOPAL_RESERVE))
 price_chain=list(struct.unpack_from("<4H",nopal_raw,5144))
 twap_chain=list(struct.unpack_from("<4H",nopal_raw,5152))
 token_info_start=5112-80
 oracle_config={"scope_prices":scope_prices,"price_chain":price_chain,"twap_chain":twap_chain,
  "max_twap_divergence_bps":u64(nopal_raw,token_info_start+56),
  "max_age_price_seconds":u64(nopal_raw,token_info_start+64),
  "max_age_twap_seconds":u64(nopal_raw,token_info_start+72),
  "pyth_lazer":pyth_config}
 fixture={"schema":"round6-kamino-litesvm-obligation-fixture-v1","collected_at_utc":datetime.now(timezone.utc).isoformat(),
  "market":MARKET,"nopal_reserve":NOPAL_RESERVE,"nopal_market_inventory":nopal_market_inventory,"nopal_market_liquidity":nopal_market_liquidity,"scope_program":SCOPE,"oracle_config":oracle_config,
  "klend_program":KLEND,"program_source_commit":"c3258aaab68c1820fb0e34cab33d0d5e09ebf118",
  "program_accounts_slot":slot,"account_batch_slot":int(accounts["context"]["slot"]),"block_time":block_time,"epoch":int(epoch_info["epoch"]),
  "obligations":{"active_debt_total":len(rows),"positive_stored_debt_positions":sum(int(x["debt_value_sf"])>0 for x in rows),"nopal_collateral_eligible":len(eligible),"selected":chosen,"referrer_token_states":referrer_token_states,"all":eligible_with_referrers,"all_referrer_token_states":sorted(set(all_referrer_token_states)),
   "selected_age_slots":slot-int(chosen["last_update_slot"]),"selected_was_stale":bool(chosen["stale_flag"])},
  "accounts":fixture_accounts,"safety":{"rpc_methods":["getSlot","getEpochInfo","getBlockTime","getProgramAccounts","getMultipleAccounts","getSignaturesForAddress","getTransaction","getTokenSupply"],
   "transactions_submitted":0,"signers_used":0,"state_mutations":0}}
 os.makedirs(os.path.dirname(a.out) or ".",exist_ok=True)
 with open(a.out,"w") as f: json.dump(fixture,f,indent=2)
 print("Round 7 fixture provenance: live account batch, no transactions submitted")
 print(json.dumps({k:v for k,v in fixture.items() if k!="accounts"} | {"account_count":len(fixture_accounts),"rpc":rpc.endpoint},indent=2))
if __name__=="__main__":
 try: main()
 except Exception as e: print(json.dumps({"status":"FIXTURE_ERROR","error":str(e)},indent=2),file=sys.stderr); sys.exit(2)
