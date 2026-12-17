#!/usr/bin/env python3
"""Run a controlled BMH byte-shift-table ablation and package experiment evidence."""
import argparse
import csv
import json
import math
import shutil
import statistics
import subprocess
import zipfile
from pathlib import Path

FLAGS = ["-std=c++20", "-O3", "-DNDEBUG", "-Wall", "-Wextra", "-Wpedantic"]
CPP = r'''
#include "bmh.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstddef>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>
using Positions=std::vector<std::size_t>;
using Clock=std::chrono::steady_clock;

// Only the shift-table storage/lookup changes; comparison order, shift rule,
// overlapping-match behavior and output vector match the existing BMH.
Positions dense_bmh(const std::string& text,const std::string& pattern){
    Positions matches;
    const auto m=pattern.size();
    if(m==0||m>text.size())return matches;
    std::array<std::size_t,256> shifts;
    shifts.fill(m);
    for(std::size_t i=0;i<m-1;++i)
        shifts[static_cast<unsigned char>(pattern[i])]=m-1-i;
    for(std::size_t start=0;start<=text.size()-m;){
        auto j=m;
        while(j>0&&pattern[j-1]==text[start+j-1])--j;
        if(j==0)matches.push_back(start);
        start+=shifts[static_cast<unsigned char>(text[start+m-1])];
    }
    return matches;
}
Positions reference(const std::string& text,const std::string& pattern){
    Positions matches;
    for(auto it=text.begin();it!=text.end();){
        auto hit=std::search(it,text.end(),pattern.begin(),pattern.end());
        if(hit==text.end())break;
        matches.push_back(static_cast<std::size_t>(hit-text.begin()));
        it=hit+1;
    }
    return matches;
}
std::vector<std::string> fields(const std::string& line){
    std::vector<std::string> out;
    std::size_t i=0;
    while(true){
        auto p=line.find('\t',i);
        out.push_back(line.substr(i,p==std::string::npos?p:p-i));
        if(p==std::string::npos)break;
        i=p+1;
    }
    return out;
}
std::string read_file(const std::string& path){
    std::ifstream f(path,std::ios::binary);
    if(!f)throw std::runtime_error("cannot open "+path);
    return {std::istreambuf_iterator<char>(f),{}};
}
int main(int argc,char**argv){
    try{
        if(argc!=4)throw std::runtime_error("usage: ablation workload.tsv output.csv repeats");
        std::ifstream in(argv[1],std::ios::binary);
        std::ofstream out(argv[2],std::ios::binary);
        if(!in||!out)throw std::runtime_error("cannot open workload/results");
        const auto repeats=std::stoi(argv[3]);
        out<<"instance,language,group,pattern_case,variant,repeat,input_utf8_bytes,pattern_utf8_bytes,matches,elapsed_ms\n";
        std::string line;
        std::size_t done=0;
        while(std::getline(in,line)){
            if(!line.empty()&&line.back()=='\r')line.pop_back();
            auto f=fields(line);
            if(f.size()!=6||f[5].empty())throw std::runtime_error("invalid workload");
            const auto text=read_file(f[4]);
            const auto& pattern=f[5];
            const auto expected=reference(text,pattern);
            if(bmh_search(text,pattern)!=expected||dense_bmh(text,pattern)!=expected)
                throw std::runtime_error("warm-up correctness failure");
            for(int round=0;round<repeats;++round){
                for(int slot=0;slot<2;++slot){
                    const int variant=(round+slot)%2;
                    const auto start=Clock::now();
                    const auto result=(variant==0)?bmh_search(text,pattern):dense_bmh(text,pattern);
                    const auto stop=Clock::now();
                    if(result!=expected)throw std::runtime_error("ablation correctness failure");
                    const auto elapsed=std::chrono::duration<double,std::milli>(stop-start).count();
                    out<<f[0]<<','<<f[1]<<','<<f[2]<<','<<f[3]<<','
                       <<(variant==0?"hash_table":"dense_array_256")<<','<<round<<','
                       <<text.size()<<','<<pattern.size()<<','<<expected.size()<<','
                       <<std::fixed<<std::setprecision(9)<<elapsed<<'\n';
                }
            }
            if(++done%25==0)std::cout<<"Ablation: "<<done<<" workloads"<<std::endl;
        }
        if(!out)throw std::runtime_error("output write failed");
        std::cout<<"Ablation complete: "<<done<<" workloads; all positions verified."<<std::endl;
        return 0;
    }catch(const std::exception&e){std::cerr<<"ERROR: "<<e.what()<<'\n';return 1;}
}
'''

KEYS=("instance","language","group","pattern_case")
VARIANTS=("hash_table","dense_array_256")

def validate_main(result):
    env_path=result/"environment_recovered.json"
    env=json.loads(env_path.read_text(encoding="utf-8"))
    workload=[line.rstrip("\r\n").split("\t") for line in
              (result/"workload.tsv").read_text(encoding="utf-8").splitlines()]
    if any(len(row)!=6 for row in workload):raise RuntimeError("Invalid workload")
    expected={tuple(row[:4]) for row in workload}
    if len(expected)!=len(workload):raise RuntimeError("Duplicate workloads")
    rows={}
    with (result/"summary.csv").open(encoding="utf-8",newline="") as f:
        for row in csv.DictReader(f):
            k=tuple(row[key] for key in KEYS)+(row["representation"],row["algorithm"])
            if k in rows:raise RuntimeError("Duplicate summary row")
            rows[k]=row
    algorithms=("KMP","BMH","Aho-Corasick","std_find")
    representations=("utf8_bytes","code_points")
    expected_keys={(*k,rep,algo) for k in expected for rep in representations for algo in algorithms}
    if rows.keys()!=expected_keys:raise RuntimeError("Main summary missing rows")
    return env,expected,rows

def summarize_ablation(raw,summary,expected,main,repeats):
    samples={}
    details={}
    with raw.open(encoding="utf-8",newline="") as f:
        for row in csv.DictReader(f):
            case=tuple(row[key] for key in KEYS)
            k=(*case,row["variant"])
            if case not in expected or row["variant"] not in VARIANTS:
                raise RuntimeError("Unexpected ablation key")
            value=float(row["elapsed_ms"])
            if not math.isfinite(value) or value<0:raise RuntimeError("Invalid timing")
            rounds=samples.setdefault(k,{})
            rep=int(row["repeat"])
            if rep in rounds:raise RuntimeError("Duplicate ablation repetition")
            rounds[rep]=value
            d=tuple(row[x] for x in ("input_utf8_bytes","pattern_utf8_bytes","matches"))
            if k in details and details[k]!=d:raise RuntimeError("Inconsistent ablation metadata")
            details[k]=d
            ref=main[(*case,"utf8_bytes","BMH")]
            if (d[0],d[1],d[2])!=(ref["input_utf8_bytes"],ref["pattern_symbols"],ref["matches"]):
                raise RuntimeError("Ablation and main workload disagree")
    if samples.keys()!={(*k,v) for k in expected for v in VARIANTS}:
        raise RuntimeError("Incomplete ablation variants")
    if any(set(rounds)!=set(range(repeats)) for rounds in samples.values()):
        raise RuntimeError("Missing ablation repetitions")
    with summary.open("w",encoding="utf-8",newline="") as f:
        writer=csv.writer(f)
        writer.writerow([*KEYS,"variant","input_utf8_bytes","pattern_utf8_bytes","matches","repetitions","median_ms","iqr_ms"])
        for k,rounds in samples.items():
            times=list(rounds.values())
            q=statistics.quantiles(times,n=4,method="inclusive")
            writer.writerow([*k,*details[k],len(times),f"{statistics.median(times):.9f}",f"{q[2]-q[0]:.9f}"])
    return len(samples)*repeats

def package(root,result,ablation):
    target=root/"results"/"analysis_bundle.zip"
    tmp=target.with_suffix(".tmp.zip")
    names=["runtime.csv","summary.csv","memory_process.csv","environment_recovered.json","environment.json","workload.tsv"]
    selected=[result/name for name in names]
    selected += [ablation/"ablation_runtime.csv",ablation/"ablation_summary.csv",ablation/"ablation_method.json"]
    for lang in ("arabic","english"):
        p=root/"datasets"/lang/"wikipedia"/"prepared"
        for name in ("manifest.csv","summary.json","SOURCE.txt"):
            if (p/name).is_file():selected.append(p/name)
    for name in ("CMakeLists.txt","README.md"):
        if (root/name).is_file():selected.append(root/name)
    for folder in ("include","src","tests","scripts","benchmarks"):
        selected.extend(p for p in (root/folder).rglob("*")
                        if p.is_file() and p.suffix in {".cpp",".hpp",".h",".py",".txt",".md",".cmake"})
    for name in ("research_benchmark.cpp","memory_worker.cpp","bmh_ablation.cpp"):
        if (root/"build"/"research_benchmark"/name).is_file():
            selected.append(root/"build"/"research_benchmark"/name)
    with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(set(selected)):
            if not p.is_file():raise RuntimeError(f"Required file missing: {p}")
            z.write(p,p.relative_to(root).as_posix())
        z.writestr("BUNDLE_NOTE.txt","Experiment evidence and source files only. Full datasets, binaries, failed memory.csv and personal files are excluded. Wikipedia manifests preserve article revision attribution.\n")
    with zipfile.ZipFile(tmp) as z:
        if z.testzip() is not None:raise RuntimeError("ZIP verification failed")
    tmp.replace(target)
    print(f"ANALYSIS BUNDLE READY: {target} ({target.stat().st_size:,} bytes)",flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path.cwd())
    parser.add_argument("--result",type=Path,default=Path("results/benchmark_final"))
    args=parser.parse_args()
    root=args.root.resolve()
    result=root/args.result
    env,expected,main_rows=validate_main(result)
    repeats=int(env["repetitions"])
    compiler=shutil.which("g++")
    if not compiler:raise RuntimeError("g++ not found. Open MSYS2 UCRT64.")
    scripts=root/"scripts"
    scripts.mkdir(exist_ok=True)
    dst=scripts/"run_ablation_and_export.py"
    if not dst.exists():shutil.copy2(Path(__file__).resolve(),dst)
    build=root/"build"/"research_benchmark"
    build.mkdir(parents=True,exist_ok=True)
    source=build/"bmh_ablation.cpp"
    source.write_text(CPP,encoding="utf-8")
    exe=build/"bmh_ablation.exe"
    ablation=root/"results"/"ablation_bmh"
    ablation.mkdir(parents=True,exist_ok=True)
    raw=ablation/"ablation_runtime.csv"
    summary=ablation/"ablation_summary.csv"
    if not raw.exists():
        subprocess.run([compiler,*FLAGS,"-Iinclude",str(source),"-o",str(exe)],cwd=root,check=True)
        tmp=raw.with_suffix(".partial.csv")
        subprocess.run([str(exe),str(result/"workload.tsv"),str(tmp),str(repeats)],cwd=root,check=True)
        tmp.rename(raw)
    total=summarize_ablation(raw,summary,expected,main_rows,repeats)
    print(f"Verified {total:,} ablation timings.",flush=True)
    method={
        "question":"Does replacing BMH's hash-map shift table with a 256-entry dense byte table change runtime?",
        "representation":"UTF-8 bytes only",
        "control":"Existing bmh_search (unordered_map)",
        "variant":"Fixed std::array<size_t,256>; identical shifts, search, match reporting, and inputs",
        "compiler_flags":FLAGS,"repetitions":repeats,"warm_up":1,
        "timing":"Preprocessing and search plus materialized result; excludes I/O, verification and final result destruction",
        "limits":"No Unicode dense table comparison. This ablation changes an implementation component, not the BMH algorithm.",
    }
    (ablation/"ablation_method.json").write_text(json.dumps(method,indent=2)+"\n",encoding="utf-8")
    package(root,result,ablation)

if __name__=="__main__":
    try:main()
    except (OSError,RuntimeError,ValueError,KeyError,subprocess.CalledProcessError) as e:
        raise SystemExit(f"ERROR: {e}") from e
