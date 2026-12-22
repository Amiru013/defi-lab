from web3 import Web3
import json
RPCS=["https://mainnet.base.org","https://base-rpc.publicnode.com","https://base.drpc.org"]
TOKENS={"IMO":"0x5A7a2bf9fFae199f088B25837DcD7E115CF8E1bb","DIEM":"0xF4d97F2da56e8c3098f3a8D538DB630A2606a024","PLAZM":"0xA1FBB38bF486b97108aA87E92008187CA06998f6","GDEX":"0x53Cb59D32a8d08fC6D3f81454f150946A028A44d","TREB":"0xDd2fc771dDAB2b787AEDFd100a67d8a4754A380c","DUB":"0x30457a1ab7cd796d6E55E4e5BA12e09f2283e856","REKT":"0xB3e3c89B8D9c88B1fe96856E382959eE6291ebbA","TYBG":"0x0d97F261b1e88845184f678e2d1e7a98D9FD38dE"}
L=Web3.to_checksum_address("0x278CfeaDeAaCBe88f24692ef199247cF17c5141F");A=Web3.to_checksum_address("0xA93407aE856Ee3241550292B8A8B7cF8B98b1212")
labi=[{"type":"function","name":"getMatchableLiquidity","stateMutability":"view","inputs":[{"name":"asset","type":"address"},{"name":"minFillPerLender","type":"uint256"}],"outputs":[{"name":"matchable","type":"uint256"},{"name":"lenderCount","type":"uint256"}]}]
aabi=[
{"type":"function","name":"isConfigured","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"name":"","type":"bool"}]},
{"type":"function","name":"isActive","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"name":"","type":"bool"}]},
{"type":"function","name":"getRiskParams","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"name":"maxDeviationBps","type":"uint256"},{"name":"maxLtvBps","type":"uint16"},{"name":"minSources","type":"uint8"},{"name":"active","type":"bool"}]},
{"type":"function","name":"getSourceCount","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"name":"","type":"uint256"}]},
{"type":"function","name":"getSourceAt","stateMutability":"view","inputs":[{"name":"asset","type":"address"},{"name":"index","type":"uint256"}],"outputs":[{"name":"adapter","type":"address"},{"name":"data","type":"bytes"},{"name":"sourceType","type":"uint8"}]}]
w=None
for u in RPCS:
 try:
  x=Web3(Web3.HTTPProvider(u,request_kwargs={"timeout":8}))
  if x.is_connected() and x.eth.chain_id==8453:w=x;rpc=u;break
 except Exception as e:print("rpc",u,str(e)[:100])
if not w:raise SystemExit("no RPC")
l=w.eth.contract(address=L,abi=labi);a=w.eth.contract(address=A,abi=aabi)
print("BLOCK",w.eth.block_number,"RPC",rpc)
for sym,addr in TOKENS.items():
 t=Web3.to_checksum_address(addr)
 try:
  configured=a.functions.isConfigured(t).call()
  if not configured:print(sym,"NOT_CONFIGURED");continue
  active=a.functions.isActive(t).call()
  dev,ltv,mins,ractive=a.functions.getRiskParams(t).call()
  n=a.functions.getSourceCount(t).call()
  src=[]
  for i in range(n):
   ad,data,typ=a.functions.getSourceAt(t,i).call();src.append({"adapter":ad,"type":typ,"data":data.hex()})
  amount,count=l.functions.getMatchableLiquidity(t,0).call()
  print("RESULT",json.dumps({"symbol":sym,"address":t,"active":active,"ltv_bps":ltv,"min_sources":mins,"risk_active":ractive,"sources":src,"matchable_usdc":amount/1e6,"lenders":count},separators=(",",":")),flush=True)
 except Exception as e:print("ERROR",sym,str(e)[:180],flush=True)
