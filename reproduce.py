#!/usr/bin/env python3
"""One-command regeneration of the reported results using the original archived measurements."""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
ARCHIVE=ROOT/"evidence"/"analysis_bundle.zip"
EXPECTED="d6ec4aa7226912938b67cbe74426a104570eee5da395af51e1ca4c89c798e883"

def dependencies():
    expected=[line.strip().split("==") for line in (ROOT/"requirements.txt").read_text().splitlines() if line.strip()]
    wrong=[]
    for package,version in expected:
        try: found=importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError: found="not installed"
        if found!=version:wrong.append(f"{package} {found}; required {version}")
    if wrong:
        raise SystemExit("Use standard CPython 3.12 and install the pinned dependencies first:\n"
                         "python -m pip install -r requirements.txt\n"+ "\n".join(wrong))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"reproduced")
    args=parser.parse_args()
    output=args.output.resolve()
    if output.exists():
        parser.error(f"Refusing to overwrite {output}; choose --output OTHER_FOLDER.")
    dependencies()
    actual=hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    if actual!=EXPECTED:raise SystemExit("Archived evidence hash mismatch.")
    print("Verified archived experiment evidence (no benchmark timing rerun).",flush=True)
    env=dict(os.environ, MPLBACKEND="Agg",PYTHONUTF8="1")
    subprocess.run([sys.executable,str(ROOT/"scripts"/"analyze_results.py"),str(ARCHIVE),str(output)],cwd=ROOT,env=env,check=True)
    import pandas as pd
    reference=ROOT/"evidence"/"reference_tables"
    files=sorted(reference.glob("*.csv"))
    assert len(files)==11
    for file in files:
        expected=pd.read_csv(file)
        obtained=pd.read_csv(output/"tables"/file.name)
        pd.testing.assert_frame_equal(obtained,expected,check_exact=False,rtol=1e-9,atol=1e-12)
    sys.path.insert(0,str(ROOT/"scripts"))
    from paper_tables import emit
    emit(ARCHIVE,output,output/"paper_tables")
    figures=list((output/"plots").glob("*.png"))
    assert len(figures)==5
    print(f"SUCCESS: {len(files)} analysis tables matched; 7 paper tables and {len(figures)} plots regenerated.")
    print(output)

if __name__=="__main__":
    main()
