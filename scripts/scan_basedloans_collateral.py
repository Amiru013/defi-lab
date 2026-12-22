import json,sys,time
from web3 import Web3
RPCS=["https://mainnet.base.org","https://base-rpc.publicnode.com","https://base.drpc.org"]
LEDGER=Web3.to_checksum_address("0x278CfeaDeAaCBe88f24692ef199247cF17c5141F")
AM=Web3.to_checksum_address("0xA93407aE856Ee3241550292B8A8B7cF8B98b1212")
CORE=Web3.to_checksum_address("0x88Df29c4c2D564A2996d99bbe3C85da505881Aa3")
TOKENS={
"A51":"0x515e72aF68A374C8f375534B59752277Ee9b4a51","ACU":"0xc5fEd7c8cCC75D8A72b601a66DffD7A489073F0b","ADS":"0xb20A4Bd059F5914a2F8B9c18881c637f79efb7df","ANY":"0xC17dda248E2D50fC006d8fEbb5A406dd31972712","AUKI":"0xF9569cFb8FD265e91aa478d86ae8c78b8AF55Df4","AVNT":"0x696F9436B67233384889472Cd7cD58A6fB5DF4f1","B3":"0xB3B32F9f8827D4634fE7d973Fa1034Ec9fdDB3B3","BENJI":"0xBC45647eA894030a4E9801Ec03479739FA2485F0","BID":"0xa1832f7F4e534aE557f9B5AB76dE54B1873e498B","BIO":"0x226A2FA2556C48245E57cd1cbA4C6c9e67077DD2","BRETT":"0x532f27101965dd16442E59d40670FaF5eBB142E4","CHECK":"0x9126236476eFBA9Ad8aB77855c60eB5BF37586Eb","CHIP":"0x0C1c1C109FE34733fca54b82d7B46B75CFb71F6e","CIRCLE":"0x5baBfc2F240bc5De90Eb7e19D789412dB1dEc402","CX":"0x000000000000012DeF132E61759048bE5b5C6033","DEUS":"0x940A319B75861014A220D9c6c144d108552B089B","DIEM":"0xF4d97F2da56e8c3098f3a8D538DB630A2606a024","DOGINME":"0x6921B130D297cc43754afba22e5EAc0FBf8Db75b","DRB":"0x3ec2156D4c0A9CBdAB4a016633b7BcF6a8d68Ea2","DUB":"0x30457a1ab7cd796d6E55E4e5BA12e09f2283e856","ELON":"0x4a9f3ed92892c0168DC194eC3867f8316288B32a","ESHARE":"0xb7C10146bA1b618956a38605AB6496523d450871","GDEX":"0x53Cb59D32a8d08fC6D3f81454f150946A028A44d","GHST":"0xcD2F22236DD9Dfe2356D7C543161D4d260FD9BcB","HOME":"0x4bfaa776991e85e5f8b1255461cbbd216cfc714f","HUNT":"0x37f0c2915CeCC7e977183B8543Fc0864d03E064C","HYDX":"0x00000e7efa313F4E11Bfff432471eD9423AC6B30","ICNT":"0xE0Cd4cAcDdcBF4f36e845407CE53E87717b6601d","IMO":"0x5A7a2bf9fFae199f088B25837DcD7E115CF8E1bb","kVCM":"0x00fBAC94Fec8D4089d3fe979F39454F48c71A65d","LINGO":"0xfb42Da273158B0F642F59F2Ba7cc1d5457481677","LMWR":"0xE997017e0Cb0CEB503565F181e9ea922CD979c35","LSK":"0xac485391EB2d7D88253a7F1eF18C37f4242D1A24","LSTEAK":"0x39Cd7417080695f4e49b64F6F243b7804a0ea8EF","MAMO":"0x7300B37DfdfAb110d83290A29DfB31B1740219fE","MEY":"0x8bFAc1b375bf2894D6F12fb2Eb48B1C1a7916789","MOCA":"0x2B11834Ed1FeAEd4b4b3a86A6F571315E25A884D","MOEW":"0x15aC90165f8B45A80534228BdCB124A011F62Fee","MONSTRO":"0x1d3bE1CC80cA89DDbabe5b5C254AF63200e708f7","NOCK":"0x9B5E262cF9bb04869ab40b19AF91D2dc85761722","NYA":"0x38F9bf9dCe51833Ec7f03C9dC218197999999999","OFC":"0x752C5a95d202972E124390F30a50154409d3c858","OLAS":"0x54330d28ca3357F294334BDC454a032e7f353416","OMI":"0x3792DBDD07e87413247DF995e692806aa13D3299","OPG":"0xFbC2051AE2265686a469421b2C5A2D5462FbF5eB","PARTI":"0x59264f02D301281f3393e1385c0aEFd446Eb0F00","PEAS":"0x02f92800F57BCD74066F5709F1Daa1A4302Df875","PEPE":"0x52b492a33E447Cdb854c7FC19F1e57E8BfA1777D","PLAY":"0x853a7c99227499DbA9dB8C3A02aA691aFDeBf841","PLAZM":"0xA1FBB38bF486b97108aA87E92008187CA06998f6","PONKE":"0x4A0c64af541439898448659AEdcEC8E8e819FC53","PRO":"0x18dD5B087bCA9920562aFf7A0199b96B9230438b","PROMPT":"0x30c7235866872213F68cb1F08c37Cb9eCCB93452","RAVE":"0x1aA8fD5BCce2231C6100d55Bf8B377cff33Acfc3","RECALL":"0x1f16e03C1a5908818F47f6EE7bB16690b40D0671","REKT":"0xB3e3c89B8D9c88B1fe96856E382959eE6291ebbA","RSC":"0xFbB75A59193A3525a8825BeBe7D4b56899E2f7e1","SEDA":"0x306aCd0c07c430AbBBb2e74Ef7bdE94F32A898c0","SIGN":"0x868FCEd65edBF0056c4163515dD840e9f287A4c3","SOSO":"0x624e2e7fDc8903165F64891672267AB0FCB98831","SPX":"0x50dA645f148798F68EF2d7dB7C1CB22A6819bb2C","TIG":"0x0C03Ce270B4826Ec62e7DD007f0B716068639F7B","TOSHI":"0xAC1Bd2486aAf3B5C0fc3Fd868558b082a531B2B4","TOWNS":"0x00000000A22C618fd6b4D7E9A335C4B96B189a38","TRAC":"0xA81a52B4dda010896cDd386C7fBdc5CDc835ba23","TRASH":"0x6Be0745b111839D58609B09818cac71e47023e92","TREB":"0xDd2fc771dDAB2b787AEDFd100a67d8a4754A380c","TREE":"0x52C2b317eb0bb61e650683D2f287f56C413E4CF6","TYBG":"0x0d97F261b1e88845184f678e2d1e7a98D9FD38dE","VANA":"0x7FF7Fa94b8b66Ef313f7970d4EEbd2CB3103a2C0","VCNT":"0xdCf5130274753c8050aB061B1a1DCbf583f5bFd0","VELVET":"0xbF927b841994731C573BDF09ceB0c6B0Aa887cDd","WMTX":"0x3e31966d4f81C72D2a55310A6365A56A4393E98D","WOO":"0xF3df0A31ec5EA438150987805e841F960b9471b6","ZEN":"0xf43eB8De897Fbc7F2502483B2Bef7Bb9EA179229","ZORA":"0x1111111111166b7FE7bd91427724B487980aFc69","ZRO":"0x6985884C4392D348587B19cb9eAAf157F13271cd"}
ledger_abi=[
{"type":"function","name":"getMatchableLiquidity","stateMutability":"view","inputs":[{"name":"asset","type":"address"},{"name":"minFillPerLender","type":"uint256"}],"outputs":[{"name":"matchable","type":"uint256"},{"name":"lenderCount","type":"uint256"}]},
{"type":"function","name":"getQueue","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"name":"head","type":"address"},{"name":"tail","type":"address"}]},
{"type":"function","name":"nextInLine","stateMutability":"view","inputs":[{"name":"","type":"address"},{"name":"","type":"address"}],"outputs":[{"name":"","type":"address"}]},
{"type":"function","name":"getAssetCap","stateMutability":"view","inputs":[{"name":"lender","type":"address"},{"name":"asset","type":"address"}],"outputs":[{"name":"maxCap","type":"uint256"},{"name":"utilized","type":"uint256"},{"name":"remaining","type":"uint256"}]},
{"type":"function","name":"getAccount","stateMutability":"view","inputs":[{"name":"lender","type":"address"}],"outputs":[{"name":"deposited","type":"uint256"},{"name":"locked","type":"uint256"},{"name":"idle","type":"uint256"}]}]
am_abi=[
{"type":"function","name":"isConfigured","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"name":"","type":"bool"}]},
{"type":"function","name":"isActive","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"name":"","type":"bool"}]},
{"type":"function","name":"getRiskParams","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"name":"maxDeviationBps","type":"uint256"},{"name":"maxLtvBps","type":"uint16"},{"name":"minSources","type":"uint8"},{"name":"active","type":"bool"}]},
{"type":"function","name":"getSourceCount","stateMutability":"view","inputs":[{"name":"asset","type":"address"}],"outputs":[{"name":"","type":"uint256"}]},
{"type":"function","name":"getSourceAt","stateMutability":"view","inputs":[{"name":"asset","type":"address"},{"name":"index","type":"uint256"}],"outputs":[{"name":"adapter","type":"address"},{"name":"data","type":"bytes"},{"name":"sourceType","type":"uint8"}]}]
def main():
 w3=None
 for u in RPCS:
  try:
   x=Web3(Web3.HTTPProvider(u,request_kwargs={"timeout":15}))
   if x.is_connected() and x.eth.chain_id==8453:w3=x;rpc=u;break
  except Exception as e:print("RPC_ERR",u,str(e)[:100])
 if w3 is None:raise SystemExit("No Base RPC")
 l=w3.eth.contract(address=LEDGER,abi=ledger_abi);a=w3.eth.contract(address=AM,abi=am_abi)
 block=w3.eth.block_number; rows=[]
 for sym,addr in TOKENS.items():
  t=Web3.to_checksum_address(addr)
  try:
   configured=a.functions.isConfigured(t).call()
   if not configured:continue
   active=a.functions.isActive(t).call()
   dev,ltv,mins,riskactive=a.functions.getRiskParams(t).call()
   n=a.functions.getSourceCount(t).call(); sources=[]
   for i in range(n):
    ad,data,typ=a.functions.getSourceAt(t,i).call()
    sources.append({"adapter":ad,"source_type":typ,"data":data.hex()})
   matchable,count=l.functions.getMatchableLiquidity(t,0).call()
   head,tail=l.functions.getQueue(t).call()
   queue=[];cur=head;seen=set()
   for _ in range(50):
    if int(cur,16)==0 or cur.lower() in seen:break
    seen.add(cur.lower())
    dep,locked,idle=l.functions.getAccount(cur).call()
    cap,used,remaining=l.functions.getAssetCap(cur,t).call()
    queue.append({"lender":cur,"idle_usdc":idle/1e6,"remaining_cap_usdc":remaining/1e6,"contribution_usdc":min(idle,remaining)/1e6})
    cur=l.functions.nextInLine(t,cur).call()
   row={"symbol":sym,"address":t,"active":active,"ltv_bps":ltv,"min_sources":mins,"risk_active":riskactive,"sources":sources,"matchable_usdc":matchable/1e6,"lenders":count,"queue":queue}
   rows.append(row);print("TOKEN_RESULT="+json.dumps(row,separators=(",",":")),flush=True)
  except Exception as e:print("TOKEN_ERROR",sym,str(e)[:180],flush=True)
 result={"chain":8453,"block":block,"rpc":rpc,"configured_count":len(rows),"assets":rows}
 with open("basedloans-collateral-scan.json","w") as f:json.dump(result,f,indent=2)
 print("SUMMARY="+json.dumps({"block":block,"configured":len(rows),"active_with_funds":[{"symbol":x["symbol"],"active":x["active"],"matchable_usdc":x["matchable_usdc"],"lenders":x["lenders"],"sources":x["sources"]} for x in rows if x["active"] and x["matchable_usdc"]>0]},separators=(",",":")),flush=True)
if __name__=="__main__":main()
