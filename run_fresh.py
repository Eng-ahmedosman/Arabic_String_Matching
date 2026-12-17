#!/usr/bin/env python3
"""Rerun the 192 frozen workloads on Windows without overwriting archived evidence."""
from __future__ import annotations
import argparse
import bz2
import csv
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
EVIDENCE=ROOT/"evidence"/"analysis_bundle.zip"
DATE="20261201"
DUMPS={
    "ar":"https://dumps.wikimedia.org/arwiki/20261201/arwiki-20261201-pages-articles1.xml-p1p340838.bz2",
    "en":"https://dumps.wikimedia.org/enwiki/20261201/enwiki-20261201-pages-articles1.xml-p1p41242.bz2",
}
LANGS={"ar":"arabic","en":"english"}
FLAGS=["-std=c++20","-O3","-DNDEBUG","-Wall","-Wextra","-Wpedantic"]
TESTS=["kmp_tests","bmh_tests","aho_tests","shared_correctness"]
sys.path.insert(0,str(ROOT/"scripts"))

def manifest(data: bytes):
    return list(csv.DictReader(data.decode("utf-8").splitlines()))

def command(args, cwd):
    print("+",subprocess.list2cmdline([str(a) for a in args]),flush=True)
    subprocess.run([str(a) for a in args],cwd=cwd,check=True)

def copy_or_prepare(lang, source_root, work, allow_download):
    rel=Path("datasets")/LANGS[lang]/"wikipedia"/"prepared"
    source=source_root/rel
    dest=work/rel
    if (source/"manifest.csv").is_file() and (source/"articles").is_dir() and (source/"corpus.txt").is_file():
        print(f"[{lang}] Using existing prepared articles from {source}",flush=True)
        dest.mkdir(parents=True)
        shutil.copytree(source/"articles",dest/"articles")
        for name in ("corpus.txt","manifest.csv","summary.json","SOURCE.txt"):
            if (source/name).is_file():shutil.copy2(source/name,dest/name)
        return dest
    # Use a local dated shard when available; otherwise download only needed prefix.
    local=source.parent/DUMPS[lang].rsplit("/",1)[-1]
    if not local.is_file() and not allow_download:
        raise RuntimeError(f"Prepared {lang} corpus or exact dump is not available. Use --download or --dataset-root.")
    import mwparserfromhell
    if mwparserfromhell.__version__!="0.7.3":
        raise RuntimeError("Install the exact parser: python -m pip install mwparserfromhell==0.7.3")
    from prepare_datasets import prepare, request
    if local.is_file():
        with bz2.open(local,"rb") as f:prepare(f,dest,lang,DUMPS[lang],DATE,250)
    else:
        print(f"[{lang}] Streaming exact dated shard: {DUMPS[lang]}",flush=True)
        with request(DUMPS[lang]) as response, bz2.BZ2File(response,"rb") as f:
            prepare(f,dest,lang,DUMPS[lang],DATE,250)
    return dest

def verify_corpus(dest, expected_manifest, expected_sha=None):
    actual=manifest((dest/"manifest.csv").read_bytes())
    expected=manifest(expected_manifest)
    if actual!=expected or len(actual)!=250:
        raise RuntimeError(f"Manifest differs from paper dataset: {dest}")
    reconstructed=bytearray()
    for row in actual:
        path=dest/"articles"/row["filename"]
        b=path.read_bytes();s=b.decode("utf-8")
        if len(b)!=int(row["bytes"]) or len(s)!=int(row["code_points"]):
            raise RuntimeError(f"Article length differs from manifest: {path}")
        reconstructed.extend(b+b"\n\n")
    if bytes(reconstructed)!=(dest/"corpus.txt").read_bytes():
        raise RuntimeError(f"Article concatenation differs from corpus: {dest}")
    if expected_sha and hashlib.sha256(reconstructed).hexdigest()!=expected_sha:
        raise RuntimeError(f"Corpus hash differs from original: {dest}")
    return reconstructed.decode("utf-8")

def count_overlap(text,pattern):
    hits=0;offset=0
    while True:
        offset=text.find(pattern,offset)
        if offset<0:return hits
        hits+=1;offset+=1

def setup_workload(work, archive, corpus):
    result=work/"results"/"benchmark_final"
    result.mkdir(parents=True)
    raw=archive.read("results/benchmark_final/workload.tsv")
    refs=manifest(archive.read("results/benchmark_final/summary.csv"))
    ref={(r["instance"],r["pattern_case"]):r for r in refs}
    (result/"workload.tsv").write_bytes(raw)
    entries=[line.split("\t") for line in raw.decode("utf-8").splitlines()]
    if len(entries)!=192:raise RuntimeError("Incorrect frozen workload count.")
    for instance,lang,group,case,relative,pattern in entries:
        target=work/relative
        if not target.resolve().is_relative_to(work.resolve()):raise RuntimeError("Unsafe workload path.")
        if group=="scaling":
            length=int(instance.rsplit("_",1)[1])
            target.parent.mkdir(parents=True,exist_ok=True)
            text=corpus[lang][:length]
            target.write_bytes(text.encode("utf-8"))
        else:
            text=target.read_text(encoding="utf-8")
        r=ref[(instance,case)]
        if (len(text),len(text.encode("utf-8")),count_overlap(text,pattern))!=(
                int(r["input_code_points"]),int(r["input_utf8_bytes"]),int(r["matches"])):
            raise RuntimeError(f"Dataset diverges from frozen workload: {instance}/{case}")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset-root",type=Path,default=ROOT)
    p.add_argument("--download",action="store_true",help="Stream the exact dated dumps if local prepared data are absent.")
    p.add_argument("--output",type=Path,default=ROOT/"runs"/datetime.now().strftime("%Y%m%d-%H%M%S"))
    args=p.parse_args()
    if os.name!="nt":p.error("Fresh comparable process-memory runs require Windows (MSYS2 UCRT64). Use reproduce.py for cross-platform replay.")
    compiler=shutil.which("g++")
    if not compiler:p.error("g++ is missing; use UCRT64.")
    work=args.output.resolve()
    if work.exists():p.error("Choose a new output directory; archived evidence is never overwritten.")
    work.mkdir(parents=True)
    for name in ("include","src","tests","benchmarks","scripts"):
        shutil.copytree(ROOT/name,work/name,ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(ROOT/"CMakeLists.txt",work)
    with ZipFile(EVIDENCE) as z:
        corpus={}
        for lang,folder in LANGS.items():
            d=copy_or_prepare(lang,args.dataset_root.resolve(),work,args.download)
            expected=z.read(f"datasets/{folder}/wikipedia/prepared/manifest.csv")
            sha=json.loads(z.read("datasets/english/wikipedia/prepared/summary.json"))["corpus_sha256"] if lang=="en" else None
            corpus[lang]=verify_corpus(d,expected,sha)
        result=setup_workload(work,z,corpus)
    print("Verified all frozen workload lengths, revision manifests, and match counts.",flush=True)
    env={"compiler":subprocess.check_output([compiler,"--version"],text=True),"flags":FLAGS,"os":platform.platform(),
         "machine":platform.machine(),"cpu":os.environ.get("PROCESSOR_IDENTIFIER",platform.processor()) or "not reported",
         "logical_cpus":os.cpu_count(),"python":platform.python_version(),"seed":20261201,"documents_per_language":30,
         "scaling_code_points":[10000,50000,100000,250000,500000,1000000],"repetitions":9,"warmup_per_method":1,"smoke":False,
         "timing":"preprocessing + search + materialized output; excludes input I/O, decoding, verification and final output destruction",
         "memory":"fresh Windows process counters; no legacy heap tracker","sampling":"frozen workload manifest of original experiment",
         "baseline":"std::string::find and std::u32string::find","provenance":"Fresh timing run; do not use as original paper results."}
    (result/"environment.json").write_text(json.dumps(env,indent=2)+"\n",encoding="utf-8")
    build=work/"build"/"research_benchmark"
    build.mkdir(parents=True)
    base=[compiler,*FLAGS,"-Iinclude"]
    for name in TESTS:
        exe=build/(name+".exe")
        command([*base,f"tests/{name}.cpp","src/utf8.cpp","-o",exe],work)
        command([exe],work)
    exe=build/"benchmark.exe"
    command([*base,"benchmarks/research_benchmark.cpp","src/utf8.cpp","-o",exe],work)
    command([exe,result/"workload.tsv",result/"runtime.csv","9"],work)
    # Run the successful OS-counter protocol directly, avoiding the historical shutdown crash.
    command([sys.executable,work/"scripts"/"recover_benchmark.py","--root",work],work)
    command([sys.executable,work/"scripts"/"run_ablation_and_export.py","--root",work],work)
    path=work/"results"/"analysis_bundle.zip"
    print(f"FRESH MEASUREMENTS: {path}")
    print("Analyze with a CPython environment containing requirements.txt:")
    print(subprocess.list2cmdline([sys.executable,ROOT/"scripts"/"analyze_results.py",path,work/"analysis"]))
if __name__=="__main__":
    main()
