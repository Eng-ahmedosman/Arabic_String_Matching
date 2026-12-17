#!/usr/bin/env python3
"""Create one PUBLIC GitHub repository from this prepared folder, after user confirmation."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
ALLOW=[".github",".gitignore",".gitattributes","CMakeLists.txt","README.md","README_AR.md","DATA_PROVENANCE.md",
       "requirements.txt","include","src","tests","benchmarks","scripts","evidence","reproduce.py","run_fresh.py","publish.py"]

def run(args,capture=False,check=True):
    return subprocess.run(args,cwd=ROOT,text=True,capture_output=capture,check=check)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--name",default="Arabic_String_Matching")
    args=p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+",args.name):p.error("Invalid repository name.")
    git=shutil.which("git")
    gh=shutil.which("gh")
    if not gh and os.name=="nt":
        for base in (os.environ.get("ProgramFiles"),os.environ.get("LOCALAPPDATA")):
            if base:
                candidates=[Path(base)/"GitHub CLI"/"gh.exe",Path(base)/"Programs"/"GitHub CLI"/"gh.exe"]
                gh=next((str(p) for p in candidates if p.is_file()),None)
                if gh:break
    if not git or not gh:
        raise SystemExit("Git and GitHub CLI are required. In MSYS2 UCRT64, run 'pacman -S git' if git is missing. "
                         "For gh on Windows, install it in PowerShell with 'winget install --id GitHub.cli -e', then reopen the terminal.")
    if any(not (ROOT/n).exists() for n in ALLOW):
        raise SystemExit("Extract the complete ZIP into a separate folder, then run this script there.")
    # Never reuse a parent checkout or overwrite an existing remote.
    parent=run([git,"rev-parse","--show-toplevel"],capture=True,check=False)
    if parent.returncode==0 and Path(parent.stdout.strip()).resolve()!=ROOT:
        raise SystemExit("This folder is inside another Git repository. Extract it separately.")
    if (ROOT/".git").exists():
        if not (ROOT/".git"/"course-publish-created").exists():
            raise SystemExit("Existing Git history was not created by this script. Extract a fresh ZIP in a separate folder.")
        remotes=run([git,"remote"],capture=True).stdout.strip()
        if remotes:raise SystemExit("A remote already exists; inspect it with git remote -v. No remote changed.")
    if run([gh,"auth","status","--hostname","github.com"],check=False).returncode:
        run([gh,"auth","login","--hostname","github.com","--git-protocol","https","--web"])
    user=json.loads(run([gh,"api","user"],capture=True).stdout)
    owner=user["login"];repo=f"{owner}/{args.name}"
    exists=run([gh,"repo","view",repo,"--json","url"],capture=True,check=False)
    if exists.returncode==0:
        raise SystemExit(f"{repo} already exists. Nothing overwritten. Use --name ANOTHER_NAME if appropriate.")
    print(f"Destination: https://github.com/{repo}\nVisibility: PUBLIC")
    print("The prepared source, benchmark archive, manifests and analysis instructions will become public. "
          "No raw Wikipedia corpora, build files, draft paper with student names, or login tokens are included.")
    if input("Type PUBLIC to confirm that the six authors approve publishing this material: ").strip()!="PUBLIC":
        raise SystemExit("Cancelled. No repository was created.")
    if not (ROOT/".git").exists():
        run([git,"init","-b","main"])
        (ROOT/".git"/"course-publish-created").write_text("created by publish.py\n")
    run([git,"add","--",*ALLOW])
    staged=run([git,"diff","--cached","--name-only"],capture=True).stdout
    for fname in staged.splitlines():
        if any(part in (".env",".venv","datasets","build","runs") for part in Path(fname).parts):
            raise SystemExit(f"Unexpected private/generated file staged: {fname}")
    run([git,"diff","--cached","--stat"])
    if staged:
        run([git,"-c",f"user.name={owner}","-c",f"user.email={user['id']}+{owner}@users.noreply.github.com",
             "commit","-m","Initial reproducible string matching course project"])
    elif run([git,"rev-parse","HEAD"],capture=True,check=False).returncode:
        raise SystemExit("Nothing to commit.")
    run([gh,"auth","setup-git","--hostname","github.com"])
    run([gh,"repo","create",repo,"--public","--source",str(ROOT),"--remote","origin","--push",
         "--description","Exact string matching on Arabic UTF-8 text: reproducible algorithms course experiment"])
    verified=json.loads(run([gh,"repo","view",repo,"--json","url,visibility"],capture=True).stdout)
    if verified["visibility"]!="PUBLIC":raise SystemExit("Repository was created but visibility is not PUBLIC; check it.")
    print("\nPUBLISHED:",verified["url"])
    print("Send this URL to your team and insert it in the report's Reproducibility section.")

if __name__=="__main__":
    main()
