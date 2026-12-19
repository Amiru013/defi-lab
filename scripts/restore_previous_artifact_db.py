#!/usr/bin/env python3
"""Restore the latest persisted SQLite database from a prior Actions artifact.

Uses only the repository's built-in GITHUB_TOKEN (actions:read). It extracts
only database/defi_intelligence.sqlite from the artifact ZIP and validates the
SQLite header before replacing the workspace copy.
"""
from __future__ import annotations
import argparse, hashlib, os, shutil, tempfile, zipfile
from pathlib import Path
import requests

API="https://api.github.com"
HEADERS_BASE={"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--repo",default=os.getenv("GITHUB_REPOSITORY","Amiru013/defi-lab"))
    ap.add_argument("--current-run",default=os.getenv("GITHUB_RUN_ID",""))
    ap.add_argument("--output",default="database/defi_intelligence.sqlite")
    ap.add_argument("--artifact-name",default="defi-intelligence-discovery")
    args=ap.parse_args()
    token=os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if not token:
        print("No GITHUB_TOKEN; database restore skipped.")
        return 0
    headers={**HEADERS_BASE,"Authorization":f"Bearer {token}"}
    s=requests.Session()
    try:
        r=s.get(f"{API}/repos/{args.repo}/actions/runs",headers=headers,params={"per_page":30},timeout=(10,45))
        r.raise_for_status()
        runs=(r.json() or {}).get("workflow_runs",[])
    except Exception as e:
        print(f"Could not list prior workflow runs; database restore skipped: {e}")
        return 0
    candidates=[x for x in runs if str(x.get("id"))!=str(args.current_run) and x.get("status")=="completed"]
    candidates.sort(key=lambda x:x.get("created_at",""),reverse=True)
    artifact=None; source_run=None
    for run in candidates:
        try:
            r=s.get(f"{API}/repos/{args.repo}/actions/runs/{run['id']}/artifacts",
                    headers=headers,params={"per_page":100},timeout=(10,45))
            r.raise_for_status()
            items=(r.json() or {}).get("artifacts",[])
            match=next((x for x in items if x.get("name")==args.artifact_name and not x.get("expired")),None)
            if match:
                artifact=match; source_run=run; break
        except Exception as e:
            print(f"Artifact listing failed for run {run.get('id')}: {e}")
    if not artifact:
        print("No unexpired prior discovery artifact found; starting with an empty database.")
        return 0
    archive_url=artifact.get("archive_download_url") or artifact.get("url")
    if not archive_url:
        print("Prior artifact has no download URL; database restore skipped.")
        return 0
    out=Path(args.output); out.parent.mkdir(parents=True,exist_ok=True)
    tmp_zip=None; tmp_db=out.with_suffix(out.suffix+".restore.tmp")
    try:
        with tempfile.NamedTemporaryFile(prefix="defi-artifact-",suffix=".zip",delete=False) as f:
            tmp_zip=Path(f.name)
            with s.get(archive_url,headers=headers,stream=True,timeout=(15,180)) as response:
                response.raise_for_status()
                for chunk in response.iter_content(chunk_size=1024*1024):
                    if chunk: f.write(chunk)
        with zipfile.ZipFile(tmp_zip,"r") as zf:
            members=[n for n in zf.namelist() if n.replace("\\","/")=="database/defi_intelligence.sqlite"]
            if not members: raise FileNotFoundError("database/defi_intelligence.sqlite not found in prior artifact")
            with zf.open(members[0]) as src, tmp_db.open("wb") as dst:
                shutil.copyfileobj(src,dst,1024*1024)
        with tmp_db.open("rb") as f:
            if f.read(16)!=b"SQLite format 3\x00":
                raise ValueError("restored file does not have a valid SQLite header")
        hasher=hashlib.sha256()
        with tmp_db.open("rb") as f:
            for chunk in iter(lambda:f.read(1024*1024),b""):
                hasher.update(chunk)
        digest=hasher.hexdigest()
        size=tmp_db.stat().st_size
        os.replace(tmp_db,out)
        print({"restored":True,"source_run_id":source_run.get("id"),
          "source_run_conclusion":source_run.get("conclusion"),"artifact_id":artifact.get("id"),
          "artifact_created_at":artifact.get("created_at"),"database_bytes":size,"sha256":digest})
    except Exception as e:
        if tmp_db.exists(): tmp_db.unlink()
        print(f"Prior artifact download/restore failed; continuing without restored DB: {e}")
    finally:
        if tmp_zip and tmp_zip.exists(): tmp_zip.unlink()
    return 0

if __name__=="__main__": raise SystemExit(main())
