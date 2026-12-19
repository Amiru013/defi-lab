#!/usr/bin/env python3
"""Read-only extraction and Solana RPC verification of Loopscale public asset/oracle registry."""
from __future__ import annotations
import argparse,base64,csv,hashlib,json,re,sqlite3,sys
from datetime import datetime,timezone
from pathlib import Path
import requests

DOC_URL="https://raw.githubusercontent.com/LoopscaleLabs/legacy-docs/18e13425320bbf57f00bd76ec341b3ec7f43729f/docs/concepts/loopscale/asset-parameters.md"
RPCS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"]
LOOPSCALE_PROGRAM="1oopBoJG58DgkUVKkEzKgyG9dvRmpgeEm1AVjoHkF78"
MARKET_INFO_CANDIDATES=["Go6kfCbT9f1R1MFSfbh9uYviWE4TAG9MFrTWot8s7rCB","6TBbDMm1uoVbxVrcs8bWnmoyuks4wzHNyQqX3GaEFcgB"]
BEAM_PRICE_CANDIDATES=["E22Z2nKBdA3RpJhM8G2mB35zFA95Qdbs3WGbMNxFhmuH"]
LOAN_CANDIDATES=["5ZoEAKVyabv2YWuc4qB11x1BiHWuLDpordDaTMA9sQFV","Hp2jDpve9xSM6T65WPHUaTadLsVQn9EPZvkvEuPesCpV"]
TOKEN_PROGRAMS={"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA":"spl-token",
 "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb":"token-2022"}
ORACLE_PROGRAMS={"rec5EKMGg6MxZYaMdyBfgwp4d5rB9T1VQH5pJv5LtFJ":"pyth-receiver","FsJ3A3u2vn5cTVofAjvy6y5kwABJAqYWpe4975bi2epH":"pyth-legacy","SW1TCH7qEPTdLsDHRgPuMQjbQxKdH2aBStViMFnt64f":"switchboard-v2","SP12tWFxD9oJsVWNavTTBZvMbA6gkAmxtVgxdqvyvhY":"sanctum-single-validator","SPMBzsVUuoHA4Jm6KunbsotaahvVikZs1JyTW6iJvbn":"sanctum","SPoo1Ku8WFXoNDMHPsrGSTSG1Y47rzgn41SLUNakuHy":"spl-stake-pool","24Uqj9JCLxUeoC3hGfh5W3s9FM9uCHDS2SG3LYwBpyTi":"meteora-vault","whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc":"orca-whirlpool",
 "1oopBoJG58DgkUVKkEzKgyG9dvRmpgeEm1AVjoHkF78":"loopscale-core",
 "beamVVkNmKeXcuZ6zLpC9eM5YgVyAn4Z9xdPrz3gCW2":"loopscale-beam",
 "BondyhA24H696Y1HudTyBGzZH58PMPCeAoSinHdWMa1f":"etherfuse-stablebond",
 "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK":"raydium-clmm",
 "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB":"meteora-pools",
 "ExponentnaRg3CQbW6dqQNZKXp7gtZ9DGMp1cwC4HAS7":"exponent-core",
 "NUMERUNsFCP3kuNmWZuXtm1AaQCPj9uw6Guv2Ekoi5P":"perena-numeraire",
 "SBondMDrcV3K4kxZR1HNVT7osZxAHVHgYXL5Ze1oMUv":"switchboard-on-demand",
 "swapNyd8XiQwJ6ianp9snpu4brUqFxadzvHebnAXjJZ":"stabble-stable-swap"}
HEADERS={"User-Agent":"defi-lab-readonly-research/1.0","Content-Type":"application/json"}
def now():return datetime.now(timezone.utc).isoformat()
def parse_registry(md):
 section=None;rows=[]
 for line in md.splitlines():
  if line.strip().lower().startswith("## principal"):section="principal";continue
  if line.strip().lower().startswith("## collateral"):section="collateral";continue
  if line.startswith("## "):section=None
  if section not in ("principal","collateral") or "|" not in line:continue
  m=re.search(r"\[([^\]]+)\]\(https://solscan\.io/token/([^)]+)\)",line)
  if not m:continue
  cells=[x.strip() for x in line.strip().strip("|").split("|")]
  asset,mint=m.group(1).strip(),m.group(2).strip()
  if section=="principal":
   oracle=cells[-1].strip()
   rows.append({"role":"principal","asset":asset,"mint":mint,"oracle":oracle,"ltv_pct":None,"liquidation_ratio_pct":None})
  elif len(cells)>=4:
   rows.append({"role":"collateral","asset":asset,"mint":mint,"oracle":cells[-1].strip(),
    "ltv_pct":cells[1].strip().replace("%",""),"liquidation_ratio_pct":cells[2].strip().replace("%","")})
 return rows
class RPC:
 def __init__(self):self.s=requests.Session();self.url=None;self.failures=[];self.n=0
 def call(self,method,params):
  urls=([self.url] if self.url else [])+[x for x in RPCS if x!=self.url];last=None
  for url in urls:
   try:
    self.n+=1;r=self.s.post(url,headers=HEADERS,json={"jsonrpc":"2.0","id":self.n,"method":method,"params":params},timeout=(8,90 if method=="getProgramAccounts" else 25));r.raise_for_status();d=r.json()
    if d.get("error"):raise RuntimeError(str(d["error"]))
    self.url=url;return d.get("result")
   except Exception as e:
    last=f"{url}: {type(e).__name__}: {e}";self.failures.append({"url":url,"method":method,"error":last,"time":now()})
  raise RuntimeError(last or method)
 def multiple(self,addresses):
  out={}
  for start in range(0,len(addresses),100):
   chunk=addresses[start:start+100]
   try:
    result=self.call("getMultipleAccounts",[chunk,{"encoding":"base64","commitment":"finalized"}])
    for address,value in zip(chunk,result.get("value",[])):
     if value is not None:value=dict(value);value["_context_slot"]=result.get("context",{}).get("slot")
     out[address]=value
   except Exception as e:
    for address in chunk:
     try:
      result=self.call("getAccountInfo",[address,{"encoding":"base64","commitment":"finalized"}]);value=result.get("value")
      if value is not None:value=dict(value);value["_context_slot"]=result.get("context",{}).get("slot")
      out[address]=value
     except Exception as ee:out[address]={"error":str(ee)}
  return out
def b58encode(raw):
 alphabet="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
 n=int.from_bytes(raw,"big");zeros=len(raw)-len(raw.lstrip(bytes([0])));out=""
 while n:n,rem=divmod(n,58);out=alphabet[rem]+out
 return "1"*zeros+(out or ("" if zeros else "1"))
def decode_account(address,value):
 if value is None:return {"address":address,"exists":False}
 if "error" in value:return {"address":address,"exists":None,"error":value["error"]}
 raw=base64.b64decode(value["data"][0]) if value.get("data") else b""
 owner=value.get("owner");is_token=owner in TOKEN_PROGRAMS
 is_mint=bool(is_token and (len(raw)==82 or (owner=="TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb" and len(raw)>=166 and raw[165]==1)))
 is_token_account=bool(is_token and (len(raw)==165 or (owner=="TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb" and len(raw)>=166 and raw[165]==2)))
 out={"address":address,"exists":True,"owner":owner,"owner_type":TOKEN_PROGRAMS.get(owner,ORACLE_PROGRAMS.get(owner,"other")),
  "lamports":value.get("lamports"),"executable":value.get("executable"),"rent_epoch":value.get("rentEpoch"),"context_slot":value.get("_context_slot"),
  "data_length":len(raw),"data_sha256":hashlib.sha256(raw).hexdigest() if raw else None,
  "is_spl_mint_layout_candidate":is_mint,"token2022_account_type":raw[165] if owner=="TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb" and len(raw)>=166 else None,
  "mint_decimals":raw[44] if is_mint else None,
  "mint_supply_raw":str(int.from_bytes(raw[36:44],"little")) if is_mint else None,
  "mint_initialized":bool(raw[45]) if is_mint else None,
  "token_account_mint":b58encode(raw[0:32]) if is_token_account else None,
  "token_account_authority":b58encode(raw[32:64]) if is_token_account else None,
  "token_account_amount_raw":str(int.from_bytes(raw[64:72],"little")) if is_token_account else None,
  "token_account_state":raw[108] if is_token_account else None}
 if owner=="rec5EKMGg6MxZYaMdyBfgwp4d5rB9T1VQH5pJv5LtFJ" and len(raw)==134 and raw[:8]==bytes.fromhex("22f123639d7ef4cd"):
  variant=raw[40];off=42 if variant==0 else 41 if variant==1 else 42
  feed=raw[off:off+32].hex()
  price=int.from_bytes(raw[off+32:off+40],"little",signed=True)
  conf=int.from_bytes(raw[off+40:off+48],"little")
  exponent=int.from_bytes(raw[off+48:off+52],"little",signed=True)
  publish=int.from_bytes(raw[off+52:off+60],"little",signed=True)
  prev=int.from_bytes(raw[off+60:off+68],"little",signed=True)
  ema=int.from_bytes(raw[off+68:off+76],"little",signed=True)
  ema_conf=int.from_bytes(raw[off+76:off+84],"little")
  posted=int.from_bytes(raw[off+84:off+92],"little")
  now_unix=int(datetime.now(timezone.utc).timestamp())
  out.update({"pyth_price_update_discriminator_valid":True,"pyth_verification_variant":variant,
   "pyth_verification_level":"partial" if variant==0 else "full" if variant==1 else "unknown",
   "pyth_partial_num_signatures":raw[41] if variant==0 else None,"pyth_feed_id":feed,
   "pyth_price_raw":str(price),"pyth_conf_raw":str(conf),"pyth_exponent":exponent,
   "pyth_price":price*(10**exponent),"pyth_confidence":conf*(10**exponent),
   "pyth_confidence_ratio_bps":(conf/abs(price)*10000) if price else None,
   "pyth_publish_time":publish,"pyth_prev_publish_time":prev,"pyth_ema_price_raw":str(ema),
   "pyth_ema_conf_raw":str(ema_conf),"pyth_posted_slot":posted,
   "pyth_publish_age_seconds":max(0,now_unix-publish) if publish else None})
 if owner=="whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc" and len(raw)==653:
  out.update({"whirlpool_tick_spacing":int.from_bytes(raw[41:43],"little"),"whirlpool_fee_rate":int.from_bytes(raw[45:47],"little"),"whirlpool_protocol_fee_rate":int.from_bytes(raw[47:49],"little"),"whirlpool_liquidity_raw":str(int.from_bytes(raw[49:65],"little")),"whirlpool_sqrt_price_x64":str(int.from_bytes(raw[65:81],"little")),"whirlpool_tick_current_index":int.from_bytes(raw[81:85],"little",signed=True),"whirlpool_token_mint_a":b58encode(raw[101:133]),"whirlpool_token_vault_a":b58encode(raw[133:165]),"whirlpool_token_mint_b":b58encode(raw[181:213]),"whirlpool_token_vault_b":b58encode(raw[213:245])})
 return out
def main():
 ap=argparse.ArgumentParser();ap.add_argument("--db",default="database/defi_intelligence.sqlite");ap.add_argument("--out-dir",default="artifacts/loopscale");a=ap.parse_args()
 started=now();out=Path(a.out_dir);out.mkdir(parents=True,exist_ok=True)
 s=requests.Session();s.headers.update({"User-Agent":HEADERS["User-Agent"]})
 response=s.get(DOC_URL,timeout=(8,30));response.raise_for_status();md=response.text
 rows=parse_registry(md)
 addresses=sorted({x["oracle"] for x in rows}|{x["mint"] for x in rows})
 rpc=RPC();values=rpc.multiple(addresses)
 decoded={k:decode_account(k,v) for k,v in values.items()}
 market_info_accounts={};market_info_failures=[]
 try:
  discovered=rpc.call("getProgramAccounts",[LOOPSCALE_PROGRAM,{"encoding":"base64","commitment":"finalized","filters":[{"dataSize":25785},{"memcmp":{"offset":0,"bytes":"ZYucWUDnGKv"}}]}])
  for item in discovered:market_info_accounts[item["pubkey"]]=item["account"]
 except Exception as e:market_info_failures.append({"source":"getProgramAccounts_market_information","error":str(e)})
 for address in MARKET_INFO_CANDIDATES:
  if address not in market_info_accounts:
   try:market_info_accounts[address]=rpc.call("getAccountInfo",[address,{"encoding":"base64","commitment":"finalized"}]).get("value")
   except Exception as e:market_info_failures.append({"source":"getAccountInfo_market_information","address":address,"error":str(e)})
 for address in BEAM_PRICE_CANDIDATES:
  if address not in decoded:
   try:decoded[address]=decode_account(address,rpc.call("getAccountInfo",[address,{"encoding":"base64","commitment":"finalized"}]).get("value"))
   except Exception as e:market_info_failures.append({"source":"getAccountInfo_beam_price","address":address,"error":str(e)})
 market_info_rows=[];market_info_asset_rows=[]
 for address,value in market_info_accounts.items():
  if value is None:market_info_failures.append({"source":"market_info_decode","address":address,"error":"account_not_found"});continue
  raw=base64.b64decode(value["data"][0]) if value.get("data") else b""
  if len(raw)<25777 or raw[:8]!=bytes([194,154,190,99,64,111,37,205]):
   market_info_failures.append({"source":"market_info_decode","address":address,"error":"size_or_discriminator_mismatch","data_length":len(raw)});continue
  authority=b58encode(raw[8:40]);delegate=b58encode(raw[40:72]);principal=b58encode(raw[72:104])
  market_info_rows.append({"market_information":address,"owner":value.get("owner"),"authority":authority,"delegate":delegate,
   "principal_mint":principal,"account_data_length":len(raw),"trailing_bytes_after_decoded_layout":len(raw)-25777,"version":raw[25776],"retrieved_at":now()})
  for idx in range(200):
   off=104+idx*128;asset=b58encode(raw[off:off+32])
   if asset=="11111111111111111111111111111111":continue
   quote=b58encode(raw[off+32:off+64]);oracle=b58encode(raw[off+64:off+96])
   market_info_asset_rows.append({"market_information":address,"asset_index":idx,"asset_identifier":asset,
    "quote_mint":None if quote=="11111111111111111111111111111111" else quote,
    "oracle_account":None if oracle=="11111111111111111111111111111111" else oracle,
    "oracle_type":raw[off+96],"max_uncertainty_raw":int.from_bytes(raw[off+97:off+101],"little"),
    "max_age_raw":int.from_bytes(raw[off+101:off+103],"little"),"decimals":raw[off+103],
    "ltv_raw":int.from_bytes(raw[off+104:off+108],"little"),
    "liquidation_threshold_raw":int.from_bytes(raw[off+108:off+112],"little"),
    "collateral_caps_hex":raw[off+112:off+128].hex(),"retrieved_at":now()})
 market_asset_oracle_addresses=sorted({x[k] for x in market_info_asset_rows for k in ("asset_identifier","quote_mint","oracle_account") if x.get(k)})
 market_asset_oracle_values=rpc.multiple(market_asset_oracle_addresses) if market_asset_oracle_addresses else {}
 market_asset_oracle_decoded={k:decode_account(k,v) for k,v in market_asset_oracle_values.items()}
 decoded.update(market_asset_oracle_decoded)
 for x in market_info_asset_rows:
  aa=decoded.get(x["asset_identifier"],{});oo=decoded.get(x.get("oracle_account"),{});qq=decoded.get(x.get("quote_mint"),{})
  x.update({"asset_account_exists":aa.get("exists"),"asset_account_owner":aa.get("owner"),
   "asset_account_owner_type":aa.get("owner_type"),"asset_is_spl_mint":aa.get("is_spl_mint_layout_candidate"),
   "asset_mint_decimals":aa.get("mint_decimals"),"oracle_account_exists":oo.get("exists"),
   "oracle_account_owner":oo.get("owner"),"oracle_account_owner_type":oo.get("owner_type"),
   "oracle_account_data_length":oo.get("data_length"),"quote_account_owner":qq.get("owner"),
   "quote_account_owner_type":qq.get("owner_type")})
 loan_accounts={};loan_scan_failures=[];loan_discovery_method="memcmp_discriminator"
 try:
  found_loans=rpc.call("getProgramAccounts",[LOOPSCALE_PROGRAM,{"encoding":"base64","commitment":"finalized","filters":[{"memcmp":{"offset":0,"bytes":"4URf4twWraU"}}]}])
  if not found_loans:
   loan_discovery_method="data_size_1658_fallback"
   found_loans=rpc.call("getProgramAccounts",[LOOPSCALE_PROGRAM,{"encoding":"base64","commitment":"finalized","filters":[{"dataSize":1658}]}])
  for item in found_loans:loan_accounts[item["pubkey"]]=item["account"]
 except Exception as e:loan_scan_failures.append({"source":"getProgramAccounts_loans","error":str(e)})
 for address in LOAN_CANDIDATES:
  if address not in loan_accounts:
   try:loan_accounts[address]=rpc.call("getAccountInfo",[address,{"encoding":"base64","commitment":"finalized"}]).get("value")
   except Exception as e:loan_scan_failures.append({"source":"getAccountInfo_loan_candidate","address":address,"error":str(e)})
 loan_rows=[];loan_ledger_rows=[];loan_collateral_rows=[];loan_exposure_rows=[]
 loan_mints=set()
 for loan_address,value in loan_accounts.items():
  raw=base64.b64decode(value["data"][0]) if value.get("data") else b""
  if len(raw)<1634 or raw[:8]!=bytes([20,195,70,117,165,227,182,1]):
   loan_scan_failures.append({"source":"loan_decode","address":loan_address,"data_length":len(raw)});continue
  version=raw[8];loan_status=raw[10];borrower=b58encode(raw[11:43])
  nonce=int.from_bytes(raw[43:51],"little");loan_start=int.from_bytes(raw[51:59],"little")
  ledgers=[];collateral=[]
  for li in range(5):
   off=59+li*182
   status=raw[off];strategy=b58encode(raw[off+1:off+33]);principal=b58encode(raw[off+33:off+65])
   market=b58encode(raw[off+65:off+97]);due=int.from_bytes(raw[off+97:off+105],"little")
   repaid=int.from_bytes(raw[off+105:off+113],"little");interest=int.from_bytes(raw[off+113:off+121],"little")
   last_update=int.from_bytes(raw[off+121:off+129],"little");start_time=int.from_bytes(raw[off+158:off+166],"little")
   end_time=int.from_bytes(raw[off+166:off+174],"little");apy=int.from_bytes(raw[off+174:off+182],"little")
   if market!="11111111111111111111111111111111" or due or repaid or interest:
    loan_mints.add(principal)
    ledgers.append({"loan":loan_address,"ledger_index":li,"ledger_status":status,"strategy":strategy,
     "principal_mint":principal,"market_information":market,"principal_due_raw":str(due),
     "principal_repaid_raw":str(repaid),"interest_outstanding_raw":str(interest),
     "outstanding_principal_raw":str(max(0,due-repaid)),"outstanding_total_raw":str(max(0,due-repaid)+interest),
     "last_interest_updated_time":last_update,"start_time":start_time,"end_time":end_time,"apy_raw":str(apy),
     "has_outstanding_debt":(due>repaid or interest>0)})
  for ci in range(5):
   off=969+ci*73;mint=b58encode(raw[off:off+32]);amount=int.from_bytes(raw[off+32:off+40],"little")
   asset_type=raw[off+40];asset_identifier=b58encode(raw[off+41:off+73])
   if mint!="11111111111111111111111111111111" or amount:
    loan_mints.add(mint)
    collateral.append({"loan":loan_address,"collateral_index":ci,"asset_mint":mint,
     "amount_raw":str(amount),"asset_type":asset_type,"asset_identifier":asset_identifier})
  weights=[[int.from_bytes(raw[1334+(i*5+j)*4:1338+(i*5+j)*4],"little") for j in range(5)] for i in range(5)]
  ltvs=[[int.from_bytes(raw[1434+(i*5+j)*4:1438+(i*5+j)*4],"little") for j in range(5)] for i in range(5)]
  liqs=[[int.from_bytes(raw[1534+(i*5+j)*4:1538+(i*5+j)*4],"little") for j in range(5)] for i in range(5)]
  loan_collateral_rows.extend(collateral)
  loan_rows.append({"loan":loan_address,"version":version,"loan_status_raw":loan_status,"borrower":borrower,
   "nonce":nonce,"loan_start_time":loan_start,"ledger_slots":len(ledgers),"collateral_slots":len(collateral),
   "has_any_outstanding_debt":any(x["has_outstanding_debt"] for x in ledgers),
   "account_data_length":len(raw),"trailing_bytes_hex":raw[1634:].hex(),"trailing_bytes_sha256":hashlib.sha256(raw[1634:]).hexdigest(),
   "trailing_bytes_all_zero":not any(raw[1634:]),"retrieved_at":now()})
  for ledger in ledgers:
   loan_ledger_rows.append(ledger)
   for col in collateral:
    li=ledger["ledger_index"];ci=col["collateral_index"];weight=weights[li][ci]
    if weight<=0:continue
    match=next((x for x in market_info_asset_rows if x["market_information"]==ledger["market_information"] and x["asset_identifier"]==col["asset_identifier"]),None)
    if not match:continue
    oracle=decoded.get(match.get("oracle_account"),{})
    pyth_age=oracle.get("pyth_publish_age_seconds")
    max_age=int(match.get("max_age_raw") or 0)
    loan_exposure_rows.append({"loan":loan_address,"borrower":borrower,"ledger_index":li,"collateral_index":ci,
     "market_information":ledger["market_information"],"principal_mint":ledger["principal_mint"],
     "outstanding_total_raw":ledger["outstanding_total_raw"],"collateral_mint":col["asset_mint"],
     "collateral_amount_raw":col["amount_raw"],"asset_identifier":col["asset_identifier"],
     "weight_raw":weight,"ltv_matrix_raw":ltvs[li][ci],"liquidation_matrix_raw":liqs[li][ci],
     "oracle_type":match["oracle_type"],"oracle_account":match.get("oracle_account"),
     "oracle_owner":match.get("oracle_account_owner"),"max_age_raw":max_age,
     "pyth_publish_age_seconds":pyth_age,"pyth_age_exceeds_max_age_if_seconds":(pyth_age>max_age if pyth_age is not None and max_age>0 else None),
     "asset_ltv_raw":match["ltv_raw"],"asset_liquidation_threshold_raw":match["liquidation_threshold_raw"]})
 loan_mint_values=rpc.multiple(sorted(loan_mints)) if loan_mints else {}
 loan_mint_decoded={k:decode_account(k,v) for k,v in loan_mint_values.items()}
 decoded.update(loan_mint_decoded)
 for x in loan_ledger_rows:
  mint=loan_mint_decoded.get(x["principal_mint"],{});dec=mint.get("mint_decimals")
  x["principal_mint_decimals"]=dec
  x["outstanding_total_ui"]=(int(x["outstanding_total_raw"])/(10**dec)) if dec is not None else None
 for x in loan_collateral_rows:
  mint=loan_mint_decoded.get(x["asset_mint"],{});dec=mint.get("mint_decimals")
  x["asset_mint_decimals"]=dec;x["amount_ui"]=(int(x["amount_raw"])/(10**dec)) if dec is not None else None
 collateral_lookup={(x["loan"],str(x["collateral_index"])):x for x in loan_collateral_rows}
 for x in loan_exposure_rows:
  mint=loan_mint_decoded.get(x["principal_mint"],{});dec=mint.get("mint_decimals")
  x["outstanding_total_ui"]=(int(x["outstanding_total_raw"])/(10**dec)) if dec is not None else None
  col=collateral_lookup.get((x["loan"],str(x["collateral_index"])),{});x["collateral_amount_ui"]=col.get("amount_ui");x["collateral_decimals"]=col.get("asset_mint_decimals")
 whirlpools=[v for v in decoded.values() if v.get("owner_type")=="orca-whirlpool" and v.get("whirlpool_token_mint_a")]
 extra_mints=sorted({v[k] for v in whirlpools for k in ("whirlpool_token_mint_a","whirlpool_token_mint_b","whirlpool_token_vault_a","whirlpool_token_vault_b")})
 extra_values=rpc.multiple(extra_mints) if extra_mints else {}
 extra_decoded={k:decode_account(k,v) for k,v in extra_values.items()}
 decoded.update(extra_decoded)
 whirlpool_details=[]
 for w in whirlpools:
  ma=extra_decoded.get(w["whirlpool_token_mint_a"],{});mb=extra_decoded.get(w["whirlpool_token_mint_b"],{})
  da=ma.get("mint_decimals");dbb=mb.get("mint_decimals");sqrt=int(w["whirlpool_sqrt_price_x64"])
  spot=None
  if da is not None and dbb is not None:
   spot=(sqrt/(2**64))**2*(10**(da-dbb))
  balances={}
  for side,vault,mint_info in (("a",w["whirlpool_token_vault_a"],ma),("b",w["whirlpool_token_vault_b"],mb)):
   vinfo=extra_decoded.get(vault,{});amount=vinfo.get("token_account_amount_raw");dec=mint_info.get("mint_decimals")
   balances[side]={"amount":amount,"decimals":dec,
    "ui_amount":(int(amount)/(10**dec)) if amount is not None and dec is not None else None,
    "vault_owner":vinfo.get("owner"),"vault_state":vinfo.get("token_account_state")}
  whirlpool_details.append({"pool_account":w["address"],"context_slot":w.get("context_slot"),"tick_spacing":w.get("whirlpool_tick_spacing"),
   "fee_rate":w.get("whirlpool_fee_rate"),"liquidity_raw":w.get("whirlpool_liquidity_raw"),
   "sqrt_price_x64":w.get("whirlpool_sqrt_price_x64"),"tick_current_index":w.get("whirlpool_tick_current_index"),
   "token_mint_a":w["whirlpool_token_mint_a"],"token_a_decimals":da,
   "token_mint_b":w["whirlpool_token_mint_b"],"token_b_decimals":dbb,
   "spot_price_b_per_a":spot,"vault_a":w["whirlpool_token_vault_a"],"vault_a_balance":json.dumps(balances.get("a")),
   "vault_b":w["whirlpool_token_vault_b"],"vault_b_balance":json.dumps(balances.get("b")),"retrieved_at":now()})
 for x in rows:
  o=decoded.get(x["oracle"],{});m=decoded.get(x["mint"],{})
  x.update({"oracle_exists":o.get("exists"),"oracle_owner":o.get("owner"),"oracle_owner_type":o.get("owner_type"),
   "oracle_data_length":o.get("data_length"),"oracle_executable":o.get("executable"),
   "asset_address":x["mint"],"asset_account_owner":m.get("owner"),"asset_account_owner_type":m.get("owner_type"),"asset_address_is_spl_mint":m.get("is_spl_mint_layout_candidate",False),
   "oracle_equals_asset_address":x["oracle"]==x["mint"],"oracle_is_token_mint":o.get("is_spl_mint_layout_candidate",False),
   "mint_exists":m.get("exists"),"mint_owner":m.get("owner"),"mint_owner_type":m.get("owner_type"),
   "mint_decimals":m.get("mint_decimals"),"mint_supply_raw":m.get("mint_supply_raw"),
   "mint_initialized":m.get("mint_initialized"),"retrieved_at":now()})
 def write_csv(name,data):
  if not data:return
  keys=list(dict.fromkeys(k for row in data for k in row))
  with (out/name).open("w",newline="",encoding="utf-8") as f:
   w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(data)
 write_csv("loopscale_asset_oracle_registry.csv",rows)
 account_rows=[{"address":k,**v} for k,v in decoded.items()]
 write_csv("loopscale_account_probes.csv",account_rows)
 write_csv("loopscale_whirlpool_details.csv",whirlpool_details)
 write_csv("loopscale_market_information_accounts.csv",market_info_rows)
 write_csv("loopscale_market_information_assets.csv",market_info_asset_rows)
 pyth_updates=[{"address":k,**v} for k,v in decoded.items() if v.get("pyth_feed_id")]
 write_csv("loopscale_pyth_price_updates.csv",pyth_updates)
 write_csv("loopscale_loans.csv",loan_rows)
 write_csv("loopscale_loan_ledgers.csv",loan_ledger_rows)
 write_csv("loopscale_loan_collateral.csv",loan_collateral_rows)
 write_csv("loopscale_loan_collateral_oracle_exposure.csv",loan_exposure_rows)
 db=Path(a.db);db.parent.mkdir(parents=True,exist_ok=True);con=sqlite3.connect(db)
 con.executescript("""
 CREATE TABLE IF NOT EXISTS loopscale_asset_oracle_registry(role TEXT,asset TEXT,mint TEXT,oracle TEXT,retrieved_at TEXT,raw_json TEXT,PRIMARY KEY(role,asset,mint,oracle));
 CREATE TABLE IF NOT EXISTS loopscale_oracle_account_probes(address TEXT PRIMARY KEY,exists_flag INTEGER,owner TEXT,owner_type TEXT,data_length INTEGER,executable INTEGER,retrieved_at TEXT,raw_json TEXT);
 CREATE TABLE IF NOT EXISTS loopscale_market_information_accounts(address TEXT PRIMARY KEY,retrieved_at TEXT,raw_json TEXT);
 CREATE TABLE IF NOT EXISTS loopscale_market_information_assets(market_information TEXT,asset_index INTEGER,asset_identifier TEXT,oracle_account TEXT,oracle_type INTEGER,retrieved_at TEXT,raw_json TEXT,PRIMARY KEY(market_information,asset_index));
 CREATE TABLE IF NOT EXISTS loopscale_loans(loan TEXT PRIMARY KEY,retrieved_at TEXT,raw_json TEXT);
 CREATE TABLE IF NOT EXISTS loopscale_loan_ledgers(loan TEXT,ledger_index INTEGER,retrieved_at TEXT,raw_json TEXT,PRIMARY KEY(loan,ledger_index));
 CREATE TABLE IF NOT EXISTS loopscale_loan_collateral(loan TEXT,collateral_index INTEGER,retrieved_at TEXT,raw_json TEXT,PRIMARY KEY(loan,collateral_index));
 CREATE TABLE IF NOT EXISTS loopscale_loan_collateral_oracle_exposure(loan TEXT,ledger_index INTEGER,collateral_index INTEGER,retrieved_at TEXT,raw_json TEXT,PRIMARY KEY(loan,ledger_index,collateral_index));
 """)
 for x in rows:con.execute("INSERT OR REPLACE INTO loopscale_asset_oracle_registry VALUES(?,?,?,?,?,?)",(x["role"],x["asset"],x["mint"],x["oracle"],x["retrieved_at"],json.dumps(x,separators=(",",":"))))
 for x in account_rows:con.execute("INSERT OR REPLACE INTO loopscale_oracle_account_probes VALUES(?,?,?,?,?,?,?,?)",(x["address"],None if x.get("exists") is None else int(x["exists"]),x.get("owner"),x.get("owner_type"),x.get("data_length"),int(x["executable"]) if x.get("executable") is not None else None,now(),json.dumps(x,separators=(",",":"))))
 for x in market_info_rows:con.execute("INSERT OR REPLACE INTO loopscale_market_information_accounts VALUES(?,?,?)",(x["market_information"],now(),json.dumps(x,separators=(",",":"))))
 for x in market_info_asset_rows:con.execute("INSERT OR REPLACE INTO loopscale_market_information_assets VALUES(?,?,?,?,?,?,?)",(x["market_information"],x["asset_index"],x["asset_identifier"],x.get("oracle_account"),x["oracle_type"],now(),json.dumps(x,separators=(",",":"))))
 for x in loan_rows:con.execute("INSERT OR REPLACE INTO loopscale_loans VALUES(?,?,?)",(x["loan"],now(),json.dumps(x,separators=(",",":"))))
 for x in loan_ledger_rows:con.execute("INSERT OR REPLACE INTO loopscale_loan_ledgers VALUES(?,?,?,?)",(x["loan"],x["ledger_index"],now(),json.dumps(x,separators=(",",":"))))
 for x in loan_collateral_rows:con.execute("INSERT OR REPLACE INTO loopscale_loan_collateral VALUES(?,?,?,?)",(x["loan"],x["collateral_index"],now(),json.dumps(x,separators=(",",":"))))
 for x in loan_exposure_rows:con.execute("INSERT OR REPLACE INTO loopscale_loan_collateral_oracle_exposure VALUES(?,?,?,?,?)",(x["loan"],x["ledger_index"],x["collateral_index"],now(),json.dumps(x,separators=(",",":"))))
 con.commit();con.close()
 finalized_slot=rpc.call("getSlot",[{"commitment":"finalized"}])
 finalized_block_time=rpc.call("getBlockTime",[finalized_slot])
 report={"started_at":started,"completed_at":now(),"finalized_slot":finalized_slot,"finalized_block_time":finalized_block_time,"source":DOC_URL,"registry_rows":len(rows),
  "principal_rows":sum(x["role"]=="principal" for x in rows),"collateral_rows":sum(x["role"]=="collateral" for x in rows),
  "unique_oracle_accounts":len({x["oracle"] for x in rows}),"unique_token_mints":len({x["mint"] for x in rows}),
  "oracle_equals_asset_address_rows":sum(x["oracle_equals_asset_address"] for x in rows),
  "asset_addresses_that_are_not_spl_mint_layout":sum(not x["asset_address_is_spl_mint"] for x in rows),
  "oracle_accounts_found":sum(decoded[x].get("exists") is True for x in {r["oracle"] for r in rows}),
  "oracle_accounts_missing":sum(decoded[x].get("exists") is False for x in {r["oracle"] for r in rows}),
  "oracle_accounts_that_are_spl_mint_layout":sum(bool(decoded[x["oracle"]].get("is_spl_mint_layout_candidate")) for x in rows),
  "oracle_owner_program_counts":{owner:sum(1 for addr in {r["oracle"] for r in rows} if decoded[addr].get("owner")==owner) for owner in sorted({decoded[addr].get("owner") for addr in {r["oracle"] for r in rows} if decoded[addr].get("owner")})},
  "orca_whirlpool_accounts_decoded":sum(bool(decoded[addr].get("whirlpool_token_mint_a")) for addr in {r["oracle"] for r in rows}),
  "whirlpool_pool_details_rows":len(whirlpool_details),
  "pyth_receiver_price_update_accounts_decoded":len(pyth_updates),
  "pyth_verification_levels":{level:sum(1 for x in pyth_updates if x.get("pyth_verification_level")==level) for level in sorted({x.get("pyth_verification_level") for x in pyth_updates})},
  "pyth_publish_age_seconds_max":max((x.get("pyth_publish_age_seconds") or 0 for x in pyth_updates),default=None),
  "loan_accounts_discovered":len(loan_accounts),"loan_accounts_decoded":len(loan_rows),"loan_discovery_method":loan_discovery_method,
  "loan_account_data_lengths":sorted({len(base64.b64decode(v["data"][0])) for v in loan_accounts.values() if v and v.get("data")}),
  "loan_ledgers_with_debt":sum(x["has_outstanding_debt"] for x in loan_ledger_rows),
  "loan_collateral_oracle_exposure_rows":len(loan_exposure_rows),
  "loan_exposure_rows_with_stale_pyth_if_max_age_seconds":sum(x.get("pyth_age_exceeds_max_age_if_seconds") is True for x in loan_exposure_rows),
  "loan_scan_failures":loan_scan_failures,
  "market_information_accounts_decoded":len(market_info_rows),"market_information_asset_rows":len(market_info_asset_rows),
  "unique_market_asset_addresses":len({x["asset_identifier"] for x in market_info_asset_rows}),
  "unique_market_oracle_accounts":len({x["oracle_account"] for x in market_info_asset_rows if x.get("oracle_account")}),
  "market_oracle_accounts_found":sum(decoded[x].get("exists") is True for x in {r["oracle_account"] for r in market_info_asset_rows if r.get("oracle_account")}),
  "market_oracle_owner_program_counts":{owner:sum(1 for addr in {r["oracle_account"] for r in market_info_asset_rows if r.get("oracle_account")} if decoded[addr].get("owner")==owner) for owner in sorted({decoded[addr].get("owner") for addr in {r["oracle_account"] for r in market_info_asset_rows if r.get("oracle_account")} if decoded[addr].get("owner")})},
  "market_information_discovery_failures":market_info_failures,
  "rpc":rpc.url,"rpc_failures":rpc.failures,
  "limitations":"This is a read-only parse of the public Loopscale asset-parameter documentation and Solana account-owner/layout probe. It does not decode Pyth/Switchboard/BEAM price payloads, establish that every documented asset remains active, or prove that the listed oracle is the live oracle for every loan. Treat documentation as a published configuration list pending current market/account binding."}
 (out/"loopscale_oracle_registry_run.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
 print(json.dumps(report,indent=2))
 return 0 if report["registry_rows"] else 2
if __name__=="__main__":sys.exit(main())
