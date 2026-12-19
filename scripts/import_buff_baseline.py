#!/usr/bin/env python3
"""Import the Buff Phase-39 SQLite baseline into the live DB without overwriting live tables.

Usage:
  python scripts/import_buff_baseline.py --zip database/incoming/DeFi_Intelligence_Oracle_Risk_Research_2026_12_19_part1_reports.zip
"""
import argparse
import csv
import hashlib
import io
import json
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def json_load(value):
    if not value:
        return None
    try:
        return json.loads(value)
    except Exception:
        return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True, help="Buff part-1 reports ZIP")
    ap.add_argument("--db", default="database/defi_intelligence.sqlite", help="Target live SQLite DB")
    ap.add_argument("--out", default="reports/buff_import_manifest.json")
    args = ap.parse_args()

    zip_path = Path(args.zip)
    target_path = Path(args.db)
    out_path = Path(args.out)
    if not zip_path.exists():
        raise SystemExit(f"Buff archive not found: {zip_path}")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    zip_sha = sha256_file(zip_path)
    imported_at = datetime.now(timezone.utc).isoformat()
    with tempfile.TemporaryDirectory(prefix="buff-import-") as td:
        tmp_db = Path(td) / "buff_baseline.sqlite"
        with zipfile.ZipFile(zip_path) as zf:
            db_member = "database/defi_intelligence.sqlite"
            if db_member not in zf.namelist():
                raise SystemExit(f"Missing {db_member} in Buff archive")
            with zf.open(db_member) as src, open(tmp_db, "wb") as dst:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    dst.write(chunk)

            source_db_sha = sha256_file(tmp_db)
            src = sqlite3.connect(f"file:{tmp_db}?mode=ro", uri=True)
            source_tables = [r[0] for r in src.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )]
            source_counts = {
                name: src.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
                for name in source_tables
            }
            src.close()

            con = sqlite3.connect(target_path)
            con.execute("PRAGMA foreign_keys=OFF")
            con.execute("ATTACH DATABASE ? AS buffsrc", (str(tmp_db),))

            # Preserve the Buff schema in a separate namespace; never replace live tables.
            for name in source_tables:
                dest = "buff_" + name
                con.execute(f'DROP TABLE IF EXISTS "{dest}"')
                con.execute(f'CREATE TABLE "{dest}" AS SELECT * FROM buffsrc."{name}"')

            con.execute("""CREATE TABLE IF NOT EXISTS buff_import_manifest(
              source_zip_sha256 TEXT PRIMARY KEY, source_db_sha256 TEXT, imported_at TEXT,
              source_zip_name TEXT, source_table_counts_json TEXT, graph_nodes INTEGER,
              graph_edges INTEGER, graph_markets INTEGER)""")

            con.execute("""CREATE TABLE IF NOT EXISTS buff_oracle_dependency_nodes_v2(
              market_uid TEXT,node_key TEXT,node_type TEXT,role TEXT,address TEXT,label TEXT,
              verified INTEGER,evidence_json TEXT,PRIMARY KEY(market_uid,node_key))""")
            con.execute("""CREATE TABLE IF NOT EXISTS buff_oracle_dependency_edges_v2(
              market_uid TEXT,from_node_key TEXT,to_node_key TEXT,relation TEXT,layer INTEGER,
              evidence_json TEXT,PRIMARY KEY(market_uid,from_node_key,to_node_key,relation))""")
            con.execute("""CREATE TABLE IF NOT EXISTS buff_oracle_dependency_graph_summary(
              market_uid TEXT PRIMARY KEY,buff_dependency_flag INTEGER,graph_status TEXT,
              graph_nodes INTEGER,graph_edges INTEGER,unresolved_sources INTEGER,
              source_notes TEXT,imported_at TEXT)""")

            con.execute("DELETE FROM buff_oracle_dependency_nodes_v2")
            con.execute("DELETE FROM buff_oracle_dependency_edges_v2")
            con.execute("DELETE FROM buff_oracle_dependency_graph_summary")

            dep_rows = {
                r[0]: {"source_chain_json": r[1], "dependency_complete": r[2], "layers": r[3]}
                for r in con.execute("SELECT market_uid,source_chain_json,dependency_complete,layers FROM buff_oracle_dependencies")
            } if source_counts.get("oracle_dependencies") else {}

            markets = con.execute("""SELECT market_uid,network,protocol,market_name,market_id,
              market_address,oracle_address,oracle_dependency_complete,oracle_dependency_notes,
              verification_status,underlying_price_sources,extras_json FROM buff_markets""").fetchall()

            node_count = 0
            edge_count = 0
            graph_market_count = 0
            graph_summary = []

            def add_node(muid, node_type, role, address=None, label=None, verified=None, evidence=None):
                nonlocal node_count
                norm = (address or "").lower()
                key = f"{node_type}:{norm}" if norm else f"{node_type}:{role or 'unknown'}"
                con.execute("""INSERT OR REPLACE INTO buff_oracle_dependency_nodes_v2
                  VALUES(?,?,?,?,?,?,?,?)""",
                  (muid,key,node_type,role,address,label,
                   None if verified is None else int(bool(verified)),
                   json.dumps(evidence or {},sort_keys=True)))
                node_count += 1
                return key

            def add_edge(muid, source, target, relation, layer, evidence=None):
                nonlocal edge_count
                con.execute("""INSERT OR REPLACE INTO buff_oracle_dependency_edges_v2
                  VALUES(?,?,?,?,?,?)""",
                  (muid,source,target,relation,layer,json.dumps(evidence or {},sort_keys=True)))
                edge_count += 1

            for row in markets:
                (muid,network,protocol,mname,mid,maddr,oracle,dep_flag,dep_notes,
                 verification_status,price_sources_raw,extras_raw) = row
                extras = json_load(extras_raw) or {}
                price_sources = json_load(price_sources_raw) or []
                dep = dep_rows.get(muid,{})
                source_chain = json_load(dep.get("source_chain_json")) or []
                if not isinstance(price_sources,list): price_sources=[]
                if not isinstance(source_chain,list): source_chain=[]

                market_label = mname or mid or muid
                market_addr = maddr or mid or muid
                market_verified = bool(extras.get("onchain_params_match")) or "onchain" in str(verification_status or "").lower()
                mk = add_node(muid,"market","market",market_addr,market_label,market_verified,
                              {"network":network,"protocol":protocol,"market_id":mid,"verification_status":verification_status})
                if not oracle:
                    graph_summary.append((muid,int(bool(dep_flag)),"incomplete",1,0,1,dep_notes or "missing oracle"))
                    continue
                source_meta = (extras.get("oracle_resolution_round2") or {}).get("source") or {}
                oracle_verified = bool(source_meta.get("has_source")) or source_meta.get("match") in ("exact_match","match")
                ok = add_node(muid,"oracle","price_oracle",oracle,oracle,oracle_verified,
                              {"oracle_dependency_flag":bool(dep_flag),"notes":dep_notes,"source":source_meta})
                add_edge(muid,mk,ok,"uses_oracle",0,{"source":"buff_markets.oracle_address"})

                unresolved = 0
                res2 = extras.get("oracle_resolution_round2") or {}
                vaults = res2.get("vaults") or []
                for v in vaults if isinstance(vaults,list) else []:
                    address=v.get("address")
                    if not address:
                        unresolved += 1
                        continue
                    vk=add_node(muid,"vault",v.get("role"),address,v.get("symbol"),v.get("has_code"),
                                {"vault":v,"source":"markets.extras_json.oracle_resolution_round2.vaults"})
                    add_edge(muid,ok,vk,"reads_vault_conversion",1,{"role":v.get("role")})
                    asset=v.get("asset")
                    if asset:
                        ak=add_node(muid,"underlying_asset","vault_asset",asset,asset,None,
                                    {"source":"vault.asset","vault":address})
                        add_edge(muid,vk,ak,"vault_asset",2,{"asset":asset})
                    else:
                        unresolved += 1

                feed_by_address={}
                for feed in price_sources:
                    address=feed.get("address")
                    if not address:
                        unresolved += 1
                        continue
                    fk=add_node(muid,"price_feed",feed.get("role"),address,
                                feed.get("description") or feed.get("role"),None,
                                {"feed":feed,"source":"markets.underlying_price_sources"})
                    feed_by_address[address.lower()]=fk
                    add_edge(muid,ok,fk,"reads_price_feed",1,{"role":feed.get("role")})

                for feed in source_chain:
                    if not isinstance(feed,dict): continue
                    address=feed.get("address")
                    if not address:
                        unresolved += 1
                        continue
                    fk=feed_by_address.get(address.lower())
                    if not fk:
                        fk=add_node(muid,"price_feed",feed.get("role"),address,
                                    feed.get("description") or feed.get("role"),feed.get("has_code"),
                                    {"feed":feed,"source":"oracle_dependencies.source_chain_json"})
                        feed_by_address[address.lower()]=fk
                        add_edge(muid,ok,fk,"reads_price_feed",1,{"role":feed.get("role")})
                    aggregator=feed.get("aggregator")
                    if aggregator:
                        ag=add_node(muid,"aggregator","chainlink_aggregator",aggregator,aggregator,True,
                                    {"source_feed":address,"source":"oracle_dependencies.source_chain_json"})
                        add_edge(muid,fk,ag,"proxy_uses_aggregator",2,{"aggregator":aggregator})
                    nested=feed.get("nested")
                    if isinstance(nested,dict):
                        na=nested.get("address")
                        if na:
                            nk=add_node(muid,"nested_source",nested.get("role"),na,nested.get("description") or na,
                                        nested.get("has_code"),{"nested":nested})
                            add_edge(muid,fk,nk,"depends_on_nested_source",3,{"nested":nested})
                        else:
                            unresolved += 1

                node_n=con.execute("SELECT COUNT(*) FROM buff_oracle_dependency_nodes_v2 WHERE market_uid=?",(muid,)).fetchone()[0]
                edge_n=con.execute("SELECT COUNT(*) FROM buff_oracle_dependency_edges_v2 WHERE market_uid=?",(muid,)).fetchone()[0]
                has_sources = bool(feed_by_address) or bool(vaults)
                if unresolved:
                    status="partial"
                elif not has_sources:
                    status="incomplete"
                else:
                    status="direct_dependencies_reconstructed"
                graph_summary.append((muid,int(bool(dep_flag)),status,node_n,edge_n,unresolved,dep_notes or res2.get("notes") or ""))

            con.executemany("""INSERT OR REPLACE INTO buff_oracle_dependency_graph_summary
              VALUES(?,?,?,?,?,?,?,?)""",
              [(muid,flag,status,nodes,edges,unresolved,notes,imported_at)
               for muid,flag,status,nodes,edges,unresolved,notes in graph_summary])
            graph_market_count = len(graph_summary)
            node_count = con.execute("SELECT COUNT(*) FROM buff_oracle_dependency_nodes_v2").fetchone()[0]
            edge_count = con.execute("SELECT COUNT(*) FROM buff_oracle_dependency_edges_v2").fetchone()[0]

            # Import the exported top-priority shortlist as a separate snapshot table.
            priority_member = "reports/priority_markets.csv"
            if priority_member in zf.namelist():
                raw = zf.read(priority_member).decode("utf-8-sig")
                reader = csv.DictReader(io.StringIO(raw))
                headers = reader.fieldnames or []
                con.execute("DROP TABLE IF EXISTS buff_priority_markets")
                cols = ",".join('"' + h.replace('"','""') + '" TEXT' for h in headers)
                if headers:
                    con.execute(f"CREATE TABLE buff_priority_markets ({cols})")
                    marks=",".join("?" for _ in headers)
                    con.executemany(f"INSERT INTO buff_priority_markets VALUES({marks})",
                                    [[row.get(h,"") for h in headers] for row in reader])

            con.execute("""INSERT OR REPLACE INTO buff_import_manifest
              VALUES(?,?,?,?,?,?,?,?)""",
              (zip_sha,source_db_sha,imported_at,zip_path.name,json.dumps(source_counts,sort_keys=True),
               node_count,edge_count,graph_market_count))
            con.execute("CREATE INDEX IF NOT EXISTS idx_buff_markets_uid ON buff_markets(market_uid)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_buff_oracle_nodes_market ON buff_oracle_dependency_nodes_v2(market_uid)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_buff_oracle_edges_market ON buff_oracle_dependency_edges_v2(market_uid)")
            con.commit()
            con.execute("DETACH DATABASE buffsrc")
            con.close()

            manifest = {
                "status":"imported",
                "imported_at":imported_at,
                "source_zip":zip_path.name,
                "source_zip_sha256":zip_sha,
                "source_db_sha256":source_db_sha,
                "source_table_counts":source_counts,
                "graph_markets":graph_market_count,
                "graph_nodes":node_count,
                "graph_edges":edge_count,
                "graph_status_counts":{},
                "note":"Buff tables are preserved under buff_* names; live discovery tables are not overwritten."
            }
            for _,_,status,_,_,_,_ in graph_summary:
                manifest["graph_status_counts"][status]=manifest["graph_status_counts"].get(status,0)+1
            out_path.write_text(json.dumps(manifest,indent=2,sort_keys=True),encoding="utf-8")
            print(json.dumps(manifest,indent=2,sort_keys=True))

if __name__ == "__main__":
    main()
