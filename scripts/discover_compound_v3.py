#!/usr/bin/env python3
"""Read-only Compound III (Comet) deployment, reserve and oracle discovery."""
from __future__ import annotations
import argparse,csv,hashlib,json,sqlite3,sys,time
from datetime import datetime,timezone
from pathlib import Path
import requests
from Crypto.Hash import keccak

TREE_URL="https://api.github.com/repos/compound-finance/comet/git/trees/main?recursive=1"
RAW_ROOT="https://raw.githubusercontent.com/compound-finance/comet/main/"
NETWORKS={"mainnet":(1,"Ethereum"),"arbitrum":(42161,"Arbitrum"),"base":(8453,"Base"),
          "optimism":(10,"Optimism"),"polygon":(137,"Polygon")}
RPCS={1:["https://ethereum-rpc.publicnode.com","https://eth.llamarpc.com","https://eth.drpc.org","https://1rpc.io/eth","https://cloudflare-eth.com"],
 42161:["https://arbitrum-one-rpc.publicnode.com","https://arb1.arbitrum.io/rpc","https://arbitrum.drpc.org","https://1rpc.io/arb"],
 8453:["https://base-rpc.publicnode.com","https://mainnet.base.org","https://base.drpc.org","https://1rpc.io/base"],
 10:["https://optimism-rpc.publicnode.com","https://mainnet.optimism.io","https://optimism.drpc.org","https://1rpc.io/op"],
 137:["https://polygon-bor-rpc.publicnode.com","https://polygon-rpc.com","https://polygon.drpc.org","https://1rpc.io/matic"]}
HEADERS={"User-Agent":"defi-lab-readonly-research/1.0","Content-Type":"application/json"}
ZERO="0x"+"0"*40

def now():return datetime.now(timezone.utc).isoformat()
def sel(s):
 h=keccak.new(digest_bits=256);h.update(s.encode());return "0x"+h.hexdigest()[:8]
def addrword(a):return a.lower().replace("0x","").rjust(64,"0")
def data(sig,args=""):return sel(sig)+args
def word(h,i=0):return int(h[2+i*64:2+(i+1)*64],16)
def signed(v):return v-2**256 if v>=2**255 else v
def address(h,i=0):return "0x"+h[2+i*64+24:2+(i+1)*64].lower()
def string(h):
 if not h or h=="0x":return None
 raw=h[2:];off=int(raw[:64],16);n=int(raw[off*2:off*2+64],16)
 return bytes.fromhex(raw[off*2+64:off*2+64+n*2]).decode("utf-8","replace")

class RPC:
 def __init__(self,urls):self.urls=urls;self.url=None;self.s=requests.Session();self.i=0;self.failures=[];self.block_tag="latest"
 def call(self,method,params):
  urls=([self.url] if self.url else [])+[x for x in self.urls if x!=self.url];last=None
  for u in urls:
   try:
    self.i+=1;r=self.s.post(u,headers=HEADERS,json={"jsonrpc":"2.0","id":self.i,"method":method,"params":params},timeout=(8,25))
    r.raise_for_status();b=r.json()
    if b.get("error"):raise RuntimeError(str(b["error"]))
    self.url=u;return b.get("result")
   except Exception as e:
    last=f"{u}: {type(e).__name__}: {e}";self.failures.append({"url":u,"method":method,"error":last,"time":now()})
  raise RuntimeError(last or method)
 def batch(self,calls):
  if len(calls)>25:
   out=[]
   for start in range(0,len(calls),25):
    out.extend(self.batch(calls[start:start+25]));time.sleep(0.15)
   return out
  payload=[]
  for method,params in calls:self.i+=1;payload.append({"jsonrpc":"2.0","id":self.i,"method":method,"params":params})
  urls=([self.url] if self.url else [])+[x for x in self.urls if x!=self.url];last=None
  for u in urls:
   try:
    r=self.s.post(u,headers=HEADERS,json=payload,timeout=(8,45));r.raise_for_status();b=r.json()
    if not isinstance(b,list):raise ValueError("RPC batch disabled")
    m={x.get("id"):x for x in b};out=[]
    for p in payload:
     x=m.get(p["id"],{});out.append({"result":x.get("result"),"error":x.get("error")})
    self.url=u;return out
   except Exception as e:
    last=f"{u}: {type(e).__name__}: {e}";self.failures.append({"url":u,"method":"batch","error":last,"time":now()})
  out=[]
  for p in payload:
   try:out.append({"result":self.call(p["method"],p["params"])})
   except Exception as e:out.append({"error":str(e)})
  return out
 def ethcall(self,to,sig,args=""):
  return self.call("eth_call",[{"to":to,"data":data(sig,args)},self.block_tag])

def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--db",default="database/defi_intelligence.sqlite")
 ap.add_argument("--out-dir",default="artifacts/compound")
 a=ap.parse_args();started=now()
 out=Path(a.out_dir);out.mkdir(parents=True,exist_ok=True)
 s=requests.Session();s.headers.update({"User-Agent":"defi-lab-readonly-research/1.0"})
 tr=s.get(TREE_URL,timeout=(10,45));tr.raise_for_status();tree=tr.json().get("tree",[])
 roots=[x["path"] for x in tree if x["path"].startswith("deployments/") and x["path"].endswith("/roots.json")
        and x["path"].split("/")[1] in NETWORKS]
 markets=[];assets=[];oracles=[];underlying_rows=[];failures=[]
 for path in roots:
  net=path.split("/")[1];cid,cname=NETWORKS[net];market_name=path.split("/")[2]
  try:
   rr=s.get(RAW_ROOT+path,timeout=(8,25));rr.raise_for_status();root=rr.json()
   cfg_path=path.rsplit("/",1)[0]+"/configuration.json"
   try:
    cr=s.get(RAW_ROOT+cfg_path,timeout=(8,25));cr.raise_for_status();cfg=cr.json()
   except Exception as config_error:
    cfg={"_config_fetch_error":str(config_error)}
    failures.append({"stage":"deployment_config","path":cfg_path,"error":str(config_error),"time":now()})
   markets.append({"network":net,"chain_id":cid,"chain_name":cname,"market_name":market_name,
     "comet":root["comet"].lower(),"configurator":root.get("configurator"),"rewards":root.get("rewards"),
     "roots_path":path,"config_path":cfg_path,"configuration":cfg,"retrieved_at":now()})
  except Exception as e:failures.append({"stage":"deployment_registry","path":path,"error":str(e),"time":now()})
 for cid in sorted({m["chain_id"] for m in markets}):
  rpc=RPC(RPCS[cid])
  for m in [x for x in markets if x["chain_id"]==cid]:
   net=m["network"];cname=NETWORKS[net][1];market_name=m["market_name"]
   comet=m["comet"]
   try:
    code=rpc.call("eth_getCode",[comet,"latest"])
    if not code or code=="0x":raise ValueError("Comet address has no code")
    comet_code_bytes=bytes.fromhex(code[2:])
    block=rpc.call("eth_getBlockByNumber",["latest",False]);bn=int(block["number"],16);bt=int(block["timestamp"],16)
    rpc.block_tag=hex(bn)
    base=address(rpc.ethcall(comet,"baseToken()"))
    base_feed=address(rpc.ethcall(comet,"baseTokenPriceFeed()"))
    n=word(rpc.ethcall(comet,"numAssets()"))
    total_supply=word(rpc.ethcall(comet,"totalSupply()"))
    total_borrow=word(rpc.ethcall(comet,"totalBorrow()"))
    reserves=signed(word(rpc.ethcall(comet,"getReserves()")))
    util=word(rpc.ethcall(comet,"getUtilization()"))
    try:gov=address(rpc.ethcall(comet,"governor()"))
    except Exception:gov=None
    try:guardian=address(rpc.ethcall(comet,"pauseGuardian()"))
    except Exception:guardian=None
    pauses={}
    for fn in ["isSupplyPaused()","isTransferPaused()","isWithdrawPaused()","isAbsorbPaused()","isBuyPaused()"]:
     try:pauses[fn]=bool(word(rpc.ethcall(comet,fn)))
     except Exception:pauses[fn]=None
    base_dec=word(rpc.ethcall(base,"decimals()"))
    try:base_sym=string(rpc.ethcall(base,"symbol()"))
    except Exception:base_sym=None
    def feed_read(feed,role,asset=None,idx=None):
     sigs=["decimals()","description()","latestAnswer()","latestRoundData()","aggregator()",
       "priceFeedA()","priceFeedB()","underlyingPriceFeed()","constantPrice()","priceFeedScale()","combinedScale()"]
     calls=[("eth_getCode",[feed,rpc.block_tag])]
     calls += [("eth_call",[{"to":feed,"data":data(sig)},rpc.block_tag]) for sig in sigs]
     calls += [("eth_call",[{"to":comet,"data":data("getPrice(address)",addrword(feed))},rpc.block_tag])]
     res=rpc.batch(calls);fcode=res[0].get("result")
     dec=desc=la=rd=agg=feed_a=feed_b=underlying=None
     cap=scale=combined=const_price=None;err=[]
     for j,sig in enumerate(sigs,1):
      raw=res[j].get("result")
      if not raw or raw=="0x":
       if res[j].get("error"):err.append({"method":sig,"error":str(res[j]["error"])})
       continue
      try:
       if sig=="decimals()":dec=word(raw)
       elif sig=="description()":desc=string(raw)
       elif sig=="latestAnswer()":la=signed(word(raw))
       elif sig=="latestRoundData()":
        if len(raw)>=322:
         w=[word(raw,i) for i in range(5)];rid,ans,st,up,air=w
         rd={"round_id":rid,"answer":signed(ans),"started_at":st,"updated_at":up,
             "answered_in_round":air,"round_complete":air>=rid,"age_seconds":max(0,bt-up) if up else None}
       elif sig=="aggregator()":agg=address(raw)
       elif sig=="priceFeedA()":feed_a=address(raw)
       elif sig=="priceFeedB()":feed_b=address(raw)
       elif sig=="underlyingPriceFeed()":underlying=address(raw)
       elif sig=="constantPrice()":const_price=signed(word(raw))
       elif sig=="priceFeedScale()":scale=word(raw)
       elif sig=="combinedScale()":combined=word(raw)
      except Exception as e:err.append({"method":sig,"error":str(e)})
     pr=res[-1];price=word(pr["result"]) if pr.get("result") and len(pr["result"])>=66 else None
     price_err=pr.get("error")
     oracles.append({"network":net,"chain_id":cid,"market_name":market_name,"comet":comet,
       "asset":asset or base,"asset_index":idx,"role":role,"price_feed":feed,"feed_code_present":bool(fcode and fcode!="0x"),
       "feed_code_sha256":hashlib.sha256(bytes.fromhex(fcode[2:])).hexdigest() if fcode and fcode!="0x" else None,
       "feed_decimals":dec,"feed_description":desc,"latest_answer":la,"aggregator_address":agg,
       "price_feed_a":feed_a,"price_feed_b":feed_b,"underlying_price_feed":underlying,
       "constant_price":const_price,"price_feed_scale":scale,"combined_scale":combined,"comet_price":price,
       "latest_round_data":rd,"feed_method_errors":json.dumps(err,separators=(",",":")),
       "comet_get_price_error":price_err,"block_number":bn,"block_timestamp":bt,"rpc":rpc.url,"retrieved_at":now()})
    feed_read(base_feed,"base",base,None)
    for i in range(n):
     raw=rpc.ethcall(comet,"getAssetInfo(uint8)",f"{i:064x}")
     if len(raw)<2+8*64:raise ValueError(f"getAssetInfo({i}) returned short data")
     info={"offset":word(raw,0),"asset":address(raw,1),"price_feed":address(raw,2),
       "scale":word(raw,3),"borrow_collateral_factor":word(raw,4),
       "liquidate_collateral_factor":word(raw,5),"liquidation_factor":word(raw,6),"supply_cap":word(raw,7)}
     token=info["asset"]
     try:dec=word(rpc.ethcall(token,"decimals()"))
     except Exception:dec=None
     try:sym=string(rpc.ethcall(token,"symbol()"))
     except Exception:sym=None
     info.update({"network":net,"chain_id":cid,"chain_name":cname,"market_name":market_name,"comet":comet,
       "token_symbol":sym,"token_decimals":dec,"block_number":bn,"retrieved_at":now()})
     assets.append(info);feed_read(info["price_feed"],"collateral",token,i)
    price_rows=[x for x in oracles if x["comet"]==comet]
    base_price=next((x["comet_price"] for x in price_rows if x["role"]=="base"),None)
    base_usd=(base_price/1e8) if base_price is not None else None
    scale=10**base_dec
    market_row={"network":net,"chain_id":cid,"chain_name":cname,"market_name":market_name,"comet":comet,
      "comet_code_size_bytes":len(comet_code_bytes),"comet_code_sha256":hashlib.sha256(comet_code_bytes).hexdigest(),
      "block_hash":block.get("hash"),"base_token":base,"base_symbol":base_sym,"base_decimals":base_dec,"base_price_feed":base_feed,
      "base_price_raw":base_price,"base_price_usd":base_usd,
      "total_supply_base":str(total_supply),"total_borrow_base":str(total_borrow),
      "total_supply_usd":total_supply/scale*base_usd if base_usd else None,
      "total_borrow_usd":total_borrow/scale*base_usd if base_usd else None,
      "reserves_base":str(reserves),"reserves_usd":reserves/scale*base_usd if base_usd else None,
      "utilization_wad":str(util),"num_collateral_assets":n,"governor":gov,"pause_guardian":guardian,
      "pauses":json.dumps(pauses,separators=(",",":")),"block_number":bn,"block_timestamp":bt,
      "rpc":rpc.url,"status":"success","retrieved_at":now()}
    m.update(market_row)
   except Exception as e:
    m.update({"status":"failed","error":str(e),"rpc":rpc.url})
    failures.append({"stage":"onchain","network":net,"market":market_name,"comet":comet,"error":str(e),"rpc_failures":rpc.failures})
 # Follow one level deeper through Comet scaling/multiplicative feed wrappers.
 deps={}
 for x in oracles:
  for field in ("price_feed_a","price_feed_b","underlying_price_feed"):
   addr=x.get(field)
   if addr and addr.lower()!=ZERO:
    key=(x["chain_id"],int(x["block_number"]),addr.lower())
    deps.setdefault(key,[]).append({"comet":x["comet"],"market_name":x["market_name"],
      "parent_feed":x["price_feed"],"asset":x["asset"],"role":x["role"],"relation":field})
 for cid,block_number in sorted({(k[0],k[1]) for k in deps}):
  rpc=RPC(RPCS[cid]);addresses=sorted({a for chain,bn,a in deps if chain==cid and bn==block_number})
  rpc.block_tag=hex(block_number)
  calls=[]
  for addr in addresses:
   calls += [("eth_call",[{"to":addr,"data":data("decimals()")},rpc.block_tag]),
             ("eth_call",[{"to":addr,"data":data("description()")},rpc.block_tag]),
             ("eth_call",[{"to":addr,"data":data("latestAnswer()")},rpc.block_tag]),
             ("eth_call",[{"to":addr,"data":data("latestRoundData()")},rpc.block_tag]),
             ("eth_call",[{"to":addr,"data":data("aggregator()")},rpc.block_tag])]
  try:
   vals=rpc.batch(calls) if calls else []
   block=rpc.call("eth_getBlockByNumber",[rpc.block_tag,False]);bt=int(block["timestamp"],16)
   for i,addr in enumerate(addresses):
    chunk=vals[i*5:i*5+5]
    parsed=[]
    for j in range(5):parsed.append(chunk[j].get("result"))
    dec,desc,la,rd,agg=parsed
    latest_answer=signed(word(la)) if la and len(la)>=66 else None
    rd_data={"round_id":None,"answer":None,"updated_at":None,"answered_in_round":None,
      "round_complete":None,"age_seconds":None}
    if rd and len(rd)>=322:
     w=[word(rd,k) for k in range(5)];rid,ans,st,up,air=w
     rd_data={"round_id":rid,"answer":signed(ans),"updated_at":up,"answered_in_round":air,
       "round_complete":air>=rid,"age_seconds":max(0,bt-up) if up else None}
    code=rpc.call("eth_getCode",[addr,rpc.block_tag])
    code_bytes=bytes.fromhex(code[2:]) if code and code!="0x" else b""
    underlying_rows.append({"chain_id":cid,"address":addr,"code_present":bool(code_bytes),
      "code_size_bytes":len(code_bytes),"code_sha256":hashlib.sha256(code_bytes).hexdigest() if code_bytes else None,
      "decimals":int(dec,16) if dec and len(dec)>=66 else None,"description":string(desc) if desc else None,
      "latest_answer":latest_answer,"latest_round_data_error":chunk[3].get("error"),
      "aggregator_address":address(agg) if agg and len(agg)>=66 else None,**rd_data,
      "block_number":block_number,"block_timestamp":bt,"parents":json.dumps(deps[(cid,block_number,addr)],separators=(",",":")),
      "rpc":rpc.url,"retrieved_at":now()})
  except Exception as e:failures.append({"stage":"underlying_feed_trace","chain_id":cid,"error":str(e),"rpc_failures":rpc.failures})
 # Follow custom Comet price-feed wrappers to their underlying feeds and rate providers.
 dependencies=[]; queue=[]
 for row in oracles:
  if row.get("price_feed"):
   queue.append((row["chain_id"],row["network"],row["market_name"],row["comet"],row["asset"],row["price_feed"],int(row["block_number"]),0,"configured_asset_feed"))
 seen=set()
 getters=["priceFeedA()","priceFeedB()","underlyingPriceFeed()","rateProvider()",
          "stETHtoETHPriceFeed()","wstETH()","WBTCToBTCPriceFeed()","BTCToUSDPriceFeed()",
          "asset()","underlying()"]
 while queue:
  cid,net,mname,comet,asset,feed,block_number,depth,parent=queue.pop(0)
  key=(cid,block_number,feed.lower())
  if key in seen or depth>3:continue
  seen.add(key);rpc=RPC(RPCS[cid]);rpc.block_tag=hex(block_number)
  numeric_getters=[("getRate()",""),("convertToAssets(uint256)",f"{10**18:064x}"),("totalAssets()",""),("totalSupply()","")]
  all_getters=getters+ [x[0] for x in numeric_getters]
  args={x[0]:x[1] for x in numeric_getters}
  results=rpc.batch([("eth_call",[{"to":feed,"data":data(g,args.get(g,""))},rpc.block_tag]) for g in all_getters])
  for getter,result in zip(all_getters,results):
   raw=result.get("result")
   if not raw or raw=="0x":continue
   if getter in getters:
    try:
     dep=address(raw)
     if dep!=ZERO:
      dependencies.append({"chain_id":cid,"network":net,"market_name":mname,"comet":comet,
        "asset":asset,"parent_feed":feed,"getter":getter,"dependency_address":dep,
        "dependency_kind":"address","depth":depth+1,"block_number":block_number,"rpc":rpc.url,"retrieved_at":now()})
      queue.append((cid,net,mname,comet,asset,dep,block_number,depth+1,getter))
    except Exception:pass
   else:
    try:
     val=word(raw)
     dependencies.append({"chain_id":cid,"network":net,"market_name":mname,"comet":comet,
       "asset":asset,"parent_feed":feed,"getter":getter,"dependency_address":None,
       "dependency_kind":"numeric","numeric_value":str(val),"depth":depth,"block_number":block_number,"rpc":rpc.url,"retrieved_at":now()})
    except Exception:pass
 def write_csv(name,rows):
  if not rows:return
  fields=list(dict.fromkeys(k for row in rows for k in row.keys()))
  with (out/name).open("w",newline="",encoding="utf-8") as f:
   w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
   for row in rows:w.writerow({k:(json.dumps(v,separators=(",",":")) if isinstance(v,(dict,list)) else v) for k,v in row.items()})
 write_csv("compound_v3_markets.csv",markets);write_csv("compound_v3_assets.csv",assets);write_csv("compound_v3_oracles.csv",oracles);write_csv("compound_v3_oracle_dependencies.csv",dependencies)
 write_csv("compound_v3_underlying_feeds.csv",underlying_rows)
 db=Path(a.db);db.parent.mkdir(parents=True,exist_ok=True);con=sqlite3.connect(db)
 con.executescript("""
 CREATE TABLE IF NOT EXISTS compound_v3_markets(chain_id INTEGER,comet TEXT,market_name TEXT,block_number INTEGER,retrieved_at TEXT,raw_json TEXT,PRIMARY KEY(chain_id,comet));
 CREATE TABLE IF NOT EXISTS compound_v3_assets(chain_id INTEGER,comet TEXT,asset TEXT,price_feed TEXT,block_number INTEGER,retrieved_at TEXT,raw_json TEXT,PRIMARY KEY(chain_id,comet,asset));
 CREATE TABLE IF NOT EXISTS compound_v3_oracles(chain_id INTEGER,comet TEXT,asset TEXT,role TEXT,price_feed TEXT,block_number INTEGER,retrieved_at TEXT,raw_json TEXT,PRIMARY KEY(chain_id,comet,asset,role));
 """)
 for x in markets:
  if x.get("status")=="success":
   con.execute("INSERT OR REPLACE INTO compound_v3_markets VALUES(?,?,?,?,?,?)",(x["chain_id"],x["comet"],x["market_name"],x["block_number"],x["retrieved_at"],json.dumps(x,separators=(",",":"))))
 for x in assets:con.execute("INSERT OR REPLACE INTO compound_v3_assets VALUES(?,?,?,?,?,?,?)",(x["chain_id"],x["comet"],x["asset"],x["price_feed"],x["block_number"],x["retrieved_at"],json.dumps(x,separators=(",",":"))))
 for x in oracles:con.execute("INSERT OR REPLACE INTO compound_v3_oracles VALUES(?,?,?,?,?,?,?,?)",(x["chain_id"],x["comet"],x["asset"],x["role"],x["price_feed"],x["block_number"],x["retrieved_at"],json.dumps(x,separators=(",",":"))))
 con.commit();con.close()
 completed=now()
 report={"started_at":started,"completed_at":completed,"official_source":"https://github.com/compound-finance/comet/tree/main/deployments",
  "networks_scanned":sorted({m["network"] for m in markets}),"deployment_roots_discovered":len(roots),
  "markets_onchain_verified":sum(m.get("status")=="success" for m in markets),
  "markets_failed":sum(m.get("status")!="success" for m in markets),
  "latest_block_by_network":{n:max((m.get("block_number",0) or 0) for m in markets if m.get("network")==n) for n in sorted({m.get("network") for m in markets})},
  "unique_comet_code_hashes":len({m.get("comet_code_sha256") for m in markets if m.get("comet_code_sha256")}),
  "markets_with_nonzero_supply":sum(int(m.get("total_supply_base","0") or 0)>0 for m in markets),
  "markets_with_nonzero_borrow":sum(int(m.get("total_borrow_base","0") or 0)>0 for m in markets),
  "markets_with_positive_reserves":sum(int(m.get("reserves_base","0") or 0)>0 for m in markets),
  "collateral_asset_rows":len(assets),
  "oracle_source_rows":len(oracles),"unique_price_feeds":len({x["price_feed"] for x in oracles}),
  "oracle_rows_with_round_data":sum(bool(x.get("latest_round_data")) for x in oracles),
  "oracle_rows_with_nonpositive_answer":sum(bool(x.get("latest_round_data")) and x["latest_round_data"].get("answer",0)<=0 for x in oracles),
  "oracle_rows_with_incomplete_round":sum(bool(x.get("latest_round_data")) and not x["latest_round_data"].get("round_complete",False) for x in oracles),
  "oracle_rows_older_than_1h":sum(bool(x.get("latest_round_data")) and (x["latest_round_data"].get("age_seconds") or 0)>3600 for x in oracles),
  "oracle_dependency_rows":len(dependencies),"unique_underlying_dependencies":len({x["dependency_address"] for x in dependencies if x.get("dependency_address")}),
  "underlying_feed_rows":len(underlying_rows),"unique_underlying_feeds":len({x["address"] for x in underlying_rows}),
  "failures":failures,"method_note":"Reads official Comet roots/configuration, verifies deployed Comet code, reads base/collateral assets and factors, total supply/borrow/reserves/utilization, and traces configured priceFeed addresses. Compound Comet getPrice reads latestRoundData and checks positive answer; it does not check updatedAt or answeredInRound in the reviewed source.",
  "references":["https://github.com/compound-finance/comet/blob/main/contracts/CometCore.sol","https://github.com/compound-finance/comet/blob/main/contracts/CometWithExtendedAssetList.sol","https://github.com/compound-finance/comet/blob/main/contracts/CometMainInterface.sol"]}
 (out/"compound_v3_discovery_run.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
 print(json.dumps(report,indent=2))
 return 0 if report["markets_onchain_verified"] else 2
if __name__=="__main__":sys.exit(main())
