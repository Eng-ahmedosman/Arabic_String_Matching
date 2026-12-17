#!/usr/bin/env python3
"""Recover verified runtime measurements and replace the failed heap tracker.

Run once from the project root. No timing rerun. A fresh process measures
each algorithm/representation with OS counters, not custom allocators.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import shutil
import statistics
import subprocess
from pathlib import Path

FLAGS=["-std=c++20","-O3","-DNDEBUG","-Wall","-Wextra","-Wpedantic"]
ALGORITHMS=("KMP","BMH","Aho-Corasick","std_find")
REPS=("utf8_bytes","code_points")
KEYS=("instance","language","group","pattern_case","representation","algorithm")
DETAILS=("input_utf8_bytes","input_code_points","input_symbols","pattern_code_points","pattern_symbols","matches")
MEMORY_FIELDS=("working_set_before_bytes","working_set_after_bytes","peak_working_set_before_bytes",
               "peak_working_set_after_bytes","private_commit_before_bytes","private_commit_after_bytes",
               "peak_private_commit_before_bytes","peak_private_commit_after_bytes")
CPP=r'''
#include "kmp.hpp"
#include "bmh.hpp"
#include "aho_corasick.hpp"
#include "utf8.hpp"
#include <cstddef>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <psapi.h>
#else
#include <sys/resource.h>
#endif
struct Memory {
    std::uint64_t working, peak_working, commit, peak_commit;
};
Memory snapshot(){
#ifdef _WIN32
    PROCESS_MEMORY_COUNTERS_EX p{};
    p.cb=sizeof(p);
    if(!GetProcessMemoryInfo(GetCurrentProcess(),
        reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&p),sizeof(p)))
        throw std::runtime_error("GetProcessMemoryInfo failed");
    return {p.WorkingSetSize,p.PeakWorkingSetSize,p.PrivateUsage,p.PeakPagefileUsage};
#else
    // Local Linux fixture validation only. Windows reports full counters.
    rusage r{};
    if(getrusage(RUSAGE_SELF,&r)) throw std::runtime_error("getrusage failed");
    auto peak=static_cast<std::uint64_t>(r.ru_maxrss)*1024u;
    return {0,peak,0,0};
#endif
}
std::vector<std::string> split(const std::string& line){
    std::vector<std::string> v;
    std::size_t i=0;
    while(true){
        auto p=line.find('\t',i);
        v.push_back(line.substr(i,p==std::string::npos?p:p-i));
        if(p==std::string::npos) break;
        i=p+1;
    }
    return v;
}
std::string read_file(const std::string& path){
    std::ifstream f(path,std::ios::binary);
    if(!f) throw std::runtime_error("cannot open "+path);
    return {std::istreambuf_iterator<char>(f),{}};
}
template<class R>
void report(const Memory& before,const Memory& after,const R& result){
    std::uint64_t hash=1469598103934665603ULL;
    for(auto& item:result){
        std::size_t pos;
        if constexpr(requires{item.start;}) pos=item.start;
        else pos=item;
        hash=(hash^pos)*1099511628211ULL;
    }
    std::cout<<result.size()<<','<<hash<<','
    <<before.working<<','<<after.working<<','<<before.peak_working<<','<<after.peak_working<<','
    <<before.commit<<','<<after.commit<<','<<before.peak_commit<<','<<after.peak_commit<<'\n';
}
template<class S>
void measure(const S& text,const S& pattern,int method){
    const std::vector<S> patterns{pattern};
    auto before=snapshot();
    if(method==0){
        auto result=kmp_search(text,pattern); auto after=snapshot();report(before,after,result);
    }else if(method==1){
        auto result=bmh_search(text,pattern); auto after=snapshot();report(before,after,result);
    }else if(method==2){
        const AhoCorasick matcher(patterns);
        auto result=matcher.search(text); auto after=snapshot();report(before,after,result);
    }else if(method==3){
        std::vector<std::size_t> result;
        for(auto p=text.find(pattern);p!=S::npos;p=text.find(pattern,p+1))result.push_back(p);
        auto after=snapshot();report(before,after,result);
    }else throw std::runtime_error("invalid method");
}
int main(int argc,char** argv){
    try{
        if(argc!=5)throw std::runtime_error("usage: memory_worker workload.tsv row representation method");
        const auto index=std::stoull(argv[2]);
        const int rep=std::stoi(argv[3]),method=std::stoi(argv[4]);
        std::ifstream f(argv[1],std::ios::binary);
        if(!f)throw std::runtime_error("cannot open workload");
        std::string line;
        for(std::size_t i=0;i<=index;++i)
            if(!std::getline(f,line))throw std::runtime_error("invalid workload index");
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        auto fields=split(line);
        if(fields.size()!=6||fields[5].empty())throw std::runtime_error("invalid workload row");
        std::string text=read_file(fields[4]),pattern=fields[5];
        if(rep==0){
            measure(text,pattern,method);
        }else if(rep==1){
            auto td=decode_utf8(text),pd=decode_utf8(pattern);
            std::string().swap(text); std::string().swap(pattern);
            std::u32string t(td.begin(),td.end()),p(pd.begin(),pd.end());
            decltype(td)().swap(td);decltype(pd)().swap(pd);
            measure(t,p,method);
        }else throw std::runtime_error("invalid representation");
        return 0;
    }catch(const std::exception&e){std::cerr<<"ERROR: "<<e.what()<<'\n';return 1;}
}
'''


def load_runtime(result:Path):
    env=json.loads((result/"environment.json").read_text(encoding="utf-8"))
    repeats=int(env["repetitions"])
    workload=[line.rstrip("\r\n").split("\t") for line in
              (result/"workload.tsv").read_text(encoding="utf-8").splitlines()]
    if any(len(row)!=6 or not row[5] for row in workload):
        raise RuntimeError("Invalid workload.tsv")
    cases=[tuple(row[:4]) for row in workload]
    if len(set(cases))!=len(cases):
        raise RuntimeError("Duplicate workload identity")
    expected={(*case,rep,algo) for case in cases for rep in REPS for algo in ALGORITHMS}
    samples={}
    info={}
    with (result/"runtime.csv").open(encoding="utf-8",newline="") as f:
        for row in csv.DictReader(f):
            key=tuple(row[field] for field in KEYS)
            if key not in expected:raise RuntimeError(f"Unexpected runtime key: {key}")
            rep=int(row["repeat"])
            val=float(row["elapsed_ms"])
            if not math.isfinite(val) or val<0:raise RuntimeError("Invalid runtime")
            hits=samples.setdefault(key,{})
            if rep in hits:raise RuntimeError(f"Duplicate runtime repetition: {key}")
            hits[rep]=val
            details=tuple(row[field] for field in DETAILS)
            if key in info and info[key]!=details:raise RuntimeError("Inconsistent runtime metadata")
            info[key]=details
    if samples.keys()!=expected or any(set(v)!=set(range(repeats)) for v in samples.values()):
        raise RuntimeError("Runtime.csv is incomplete; recovery aborted without changing it.")
    for case in cases:
        counts={info[(*case,rep,algo)][-1] for rep in REPS for algo in ALGORITHMS}
        if len(counts)!=1:raise RuntimeError(f"Match count disagreement: {case}")
    print(f"Verified {len(workload)} workloads and {len(samples)*repeats:,} saved timings. No timing rerun.",flush=True)
    return env,workload,samples,info


def recover(root,result):
    env,workload,samples,info=load_runtime(result)
    compiler=shutil.which("g++")
    if not compiler:raise RuntimeError("g++ not found. Open UCRT64.")

    scripts=root/"scripts"
    scripts.mkdir(exist_ok=True)
    dst=scripts/"recover_benchmark.py"
    if not dst.exists():shutil.copy2(Path(__file__).resolve(),dst)
    build=root/"build"/"research_benchmark"
    build.mkdir(parents=True,exist_ok=True)
    source=build/"memory_worker.cpp"
    source.write_text(CPP,encoding="utf-8")
    exe=build/"memory_worker.exe"
    cmd=[compiler,*FLAGS,"-Iinclude",str(source),"src/utf8.cpp","-o",str(exe)]
    # UCRT64 Python reports Windows. A Linux fallback only validates fixtures.
    import os
    windows=os.name=="nt"
    if windows:cmd.append("-lpsapi")
    subprocess.run(cmd,check=True,cwd=root)
    print("Memory worker compiled. Each measurement uses a fresh process.",flush=True)

    # The old CSV came from a crashing executable and is not trusted.
    old=result/"memory.csv"
    quarantine=result/"memory_failed_untrusted.csv"
    if old.exists() and not quarantine.exists():
        old.rename(quarantine)
    memory_path=result/"memory_process.csv"
    part=result/"memory_process.partial.csv"
    fieldnames=[*KEYS,"matches","position_checksum",*MEMORY_FIELDS]
    measurements={}
    if memory_path.exists() or part.exists():
        previous=memory_path if memory_path.exists() else part
        with previous.open(encoding="utf-8",newline="") as f:
            for row in csv.DictReader(f):
                k=tuple(row[field] for field in KEYS)
                if k in measurements or k not in samples:raise RuntimeError("Invalid saved memory key")
                int(row["position_checksum"])
                if row["matches"]!=info[k][-1]:raise RuntimeError("Saved memory count mismatch")
                if any(int(row[field])<0 for field in MEMORY_FIELDS):raise RuntimeError("Invalid memory counter")
                measurements[k]=row
        print(f"Resuming from {len(measurements)} memory measurements.",flush=True)
    if not memory_path.exists():
        with part.open("a",encoding="utf-8",newline="") as out:
            writer=csv.DictWriter(out,fieldnames=fieldnames)
            if part.stat().st_size==0:writer.writeheader()
            for index,case in enumerate(workload):
                for ri,rep in enumerate(REPS):
                    for ai,algo in enumerate(ALGORITHMS):
                        k=(*case[:4],rep,algo)
                        if k in measurements:continue
                        completed=subprocess.run([str(exe),str(result/"workload.tsv"),
                                                   str(index),str(ri),str(ai)],cwd=root,
                                                  capture_output=True,text=True,check=True)
                        values=completed.stdout.strip().split(",")
                        if len(values)!=10:raise RuntimeError(f"Invalid memory worker output: {completed.stdout}")
                        count,checksum,*metrics=map(int,values)
                        if count!=int(info[k][-1]):raise RuntimeError(f"Memory count mismatch: {k}")
                        row=dict(zip(fieldnames,[*k,str(count),str(checksum),*map(str,metrics)]))
                        writer.writerow(row)
                        out.flush()
                        measurements[k]=row
                        if len(measurements)%64==0 or len(measurements)==len(samples):
                            print(f"Memory: {len(measurements)}/{len(samples)}",flush=True)
        if measurements.keys()!=samples.keys():raise RuntimeError("Incomplete memory measurements")
        part.rename(memory_path)
    if measurements.keys()!=samples.keys():raise RuntimeError("Missing completed memory results")
    for case in workload:
        for rep in REPS:
            checksums={measurements[(*case[:4],rep,a)]["position_checksum"] for a in ALGORITHMS}
            if len(checksums)!=1:raise RuntimeError(f"Position checksum mismatch: {case[:4]} {rep}")
    fields=[*KEYS,*DETAILS,"repetitions","median_ms","iqr_ms",*MEMORY_FIELDS]
    temp=result/"summary.tmp.csv"
    with temp.open("w",encoding="utf-8",newline="") as f:
        writer=csv.writer(f);writer.writerow(fields)
        for k,rounds in samples.items():
            values=list(rounds.values())
            q=statistics.quantiles(values,n=4,method="inclusive")
            writer.writerow([*k,*info[k],len(values),f"{statistics.median(values):.9f}",
                             f"{q[2]-q[0]:.9f}",*(measurements[k][field] for field in MEMORY_FIELDS)])
    temp.replace(result/"summary.csv")
    env["memory"]="Fresh OS process per workload/representation/algorithm. Windows peak working set and peak private commit in bytes, including process, input setup/decoding, and outputs; before/after snapshots provided. Not isolated algorithm heap allocation. Linux fallback for fixture checks only."
    env["memory_previous_failure"]=("Old allocation-instrumented binary crashed at shutdown; its results were quarantined and were not used." if quarantine.exists() else "Legacy heap instrumentation is not used in this run.")
    env["runtime_sha256"]=hashlib.sha256((result/"runtime.csv").read_bytes()).hexdigest()
    env["memory_platform"]="Windows" if windows else "Linux fixture"
    (result/"environment_recovered.json").write_text(json.dumps(env,indent=2)+"\n",encoding="utf-8")
    print(f"RECOVERY COMPLETE: {len(samples)} summary rows",flush=True)
    print(f"Results: {result/'summary.csv'}",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path.cwd())
    p.add_argument("--result",type=Path,default=Path("results/benchmark_final"))
    args=p.parse_args()
    root=args.root.resolve()
    try:
        recover(root,root/args.result)
    except subprocess.CalledProcessError as e:
        raise SystemExit(f"ERROR: process failed ({e.returncode}): {e.stderr or e}") from e
    except (OSError,RuntimeError,ValueError,KeyError) as e:
        raise SystemExit(f"ERROR: {e}") from e
