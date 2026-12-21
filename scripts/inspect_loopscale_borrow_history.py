#!/usr/bin/env python3
"""Read-only search for successful historical BorrowPrincipal instructions for a Loopscale loan."""
import argparse, concurrent.futures, json, requests, time
from pathlib import Path

PROGRAM="1oopBoJG58DgkUVKkEzKgyG9dvRmpgeEm1AVjoHkF78"
DISCRIMINATOR=bytes.fromhex("6a0a26cc8bbc7c32")
RPCS=["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"]
ALPHABET="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

def b58decode(s):
    n=0
    for ch in s:
        n=n*58+ALPHABET.index(ch)
    raw=n.to_bytes((n.bit_length()+7)//8,"big") if n else b""
    return b"\0"*(len(s)-len(s.lstrip("1")))+raw

class RPC:
    def __init__(self):
        self.s=requests.Session()
        self.s.headers.update({"User-Agent":"defi-lab-readonly-history/1.0"})
        self.url=None
    def call(self,method,params):
        errors=[]
        urls=([self.url] if self.url else [])+[u for u in RPCS if u!=self.url]
        for url in urls:
            try:
                r=self.s.post(url,json={"jsonrpc":"2.0","id":1,"method":method,"params":params},timeout=(8,35))
                r.raise_for_status(); d=r.json()
                if d.get("error"): raise RuntimeError(d["error"])
                self.url=url
                return d.get("result")
            except Exception as e: errors.append(f"{url}: {e}")
        raise RuntimeError("; ".join(errors))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--loan",required=True)
    ap.add_argument("--limit",type=int,default=200)
    ap.add_argument("--out",default="artifacts/loopscale/local_fork/borrow_history.json")
    a=ap.parse_args()
    rpc=RPC()
    sigs=rpc.call("getSignaturesForAddress",[a.loan,{"limit":min(max(a.limit,1),1000),"commitment":"finalized"}])
    candidates=[x for x in sigs if x.get("err") is None]
    def get_tx(item):
        try:
            tx=rpc.call("getTransaction",[item["signature"],{"encoding":"json","commitment":"finalized","maxSupportedTransactionVersion":0}])
            if not tx: return None
            msg=tx["transaction"]["message"]
            keys=[x["pubkey"] if isinstance(x,dict) else x for x in msg.get("accountKeys",[])]
            found=[]
            for ix in msg.get("instructions",[]):
                pid=ix.get("programId")
                if pid is None and "programIdIndex" in ix: pid=keys[ix["programIdIndex"]]
                if pid!=PROGRAM: continue
                try: data=b58decode(ix["data"])
                except Exception: continue
                if data.startswith(DISCRIMINATOR):
                    account_keys=[keys[i] if isinstance(i,int) else i for i in ix.get("accounts",[])]
                    found.append({"accounts":account_keys,"account_count":len(account_keys),
                      "instruction_data_hex":data.hex(),"instruction_data_length":len(data)})
            if not found: return None
            return {"signature":item["signature"],"slot":item.get("slot"),
              "block_time":item.get("blockTime"),"meta_err":tx.get("meta",{}).get("err"),
              "borrow_principal_instructions":found,"log_messages":(tx.get("meta",{}).get("logMessages") or [])[-40:]}
        except Exception as e:
            return {"signature":item["signature"],"error":str(e)}
    rows=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for row in ex.map(get_tx,candidates):
            if row: rows.append(row)
    result={"scope":"read-only finalized RPC history; no transactions submitted",
      "loan":a.loan,"signatures_checked":len(candidates),"matching_transactions":len(rows),
      "rpc_used":rpc.url,"transactions":rows}
    Path(a.out).parent.mkdir(parents=True,exist_ok=True)
    Path(a.out).write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="transactions"},indent=2))
    for row in rows[:20]:
        print(json.dumps(row,indent=2))
if __name__=="__main__": main()
