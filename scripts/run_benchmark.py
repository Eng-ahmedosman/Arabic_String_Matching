#!/usr/bin/env python3
"""Build and benchmark the existing Arabic_String_Matching C++ project."""
import argparse
import csv
import hashlib
import json
import os
import platform
import random
import re
import shutil
import statistics
import subprocess
from pathlib import Path

SEED = 20261201
FLAGS = ["-std=c++20", "-O3", "-DNDEBUG", "-Wall", "-Wextra", "-Wpedantic"]
CPP = r"""
#include "kmp.hpp"
#include "bmh.hpp"
#include "aho_corasick.hpp"
#include "utf8.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <iterator>
#include <limits>
#include <new>
#include <stdexcept>
#include <string>
#include <variant>
#include <vector>

#ifdef BENCH_MEMORY
// Separate executable: measure requested live C++ heap allocations only.
// Input and reference results are allocated before tracking begins.
namespace mem {
struct alignas(std::max_align_t) Header { std::size_t size; bool tracked; };
bool active = false;
std::size_t live = 0, peak = 0;
void* allocate(std::size_t n) {
    if(n == 0) n = 1;
    if(n > std::numeric_limits<std::size_t>::max()-sizeof(Header)) throw std::bad_alloc();
    auto* p = static_cast<Header*>(std::malloc(sizeof(Header)+n));
    if(!p) throw std::bad_alloc();
    p->size=n; p->tracked=active;
    if(active) { live+=n; peak=std::max(peak,live); }
    return p+1;
}
void release(void* ptr) noexcept {
    if(!ptr) return;
    auto* p=static_cast<Header*>(ptr)-1;
    if(p->tracked) live-=p->size;
    std::free(p);
}
void begin() {
    if(live != 0) throw std::runtime_error("tracked allocation was not released");
    peak=0; active=true;
}
}
void* operator new(std::size_t n) { return mem::allocate(n); }
void* operator new[](std::size_t n) { return mem::allocate(n); }
void operator delete(void* p) noexcept { mem::release(p); }
void operator delete[](void* p) noexcept { mem::release(p); }
void operator delete(void* p,std::size_t) noexcept { mem::release(p); }
void operator delete[](void* p,std::size_t) noexcept { mem::release(p); }
#endif

using Positions=std::vector<std::size_t>;
using Result=std::variant<Positions,std::vector<AhoMatch>>;
using Clock=std::chrono::steady_clock;
const std::array<const char*,4> names={"KMP","BMH","Aho-Corasick","std_find"};

template<typename S>
Positions reference(const S& text,const S& pattern) {
    Positions hits;
    auto it=text.begin();
    while(it!=text.end()) {
        auto p=std::search(it,text.end(),pattern.begin(),pattern.end());
        if(p==text.end()) break;
        hits.push_back(static_cast<std::size_t>(p-text.begin()));
        it=p+1;
    }
    return hits;
}
template<typename S>
Result search(int method,const S& text,const S& pattern,const std::vector<S>& patterns) {
    if(method==0) return kmp_search(text,pattern);
    if(method==1) return bmh_search(text,pattern);
    if(method==2) { AhoCorasick matcher(patterns); return matcher.search(text); }
    Positions hits;
    for(auto p=text.find(pattern);p!=S::npos;p=text.find(pattern,p+1)) hits.push_back(p);
    return hits;
}
void verify(const Result& result,const Positions& expected) {
    if(auto p=std::get_if<Positions>(&result)) {
        if(*p!=expected) throw std::runtime_error("incorrect match positions");
    } else {
        const auto& hits=std::get<std::vector<AhoMatch>>(result);
        if(hits.size()!=expected.size()) throw std::runtime_error("wrong Aho match count");
        for(std::size_t i=0;i<hits.size();++i)
            if(hits[i].pattern_id!=0 || hits[i].start!=expected[i])
                throw std::runtime_error("incorrect Aho match positions");
    }
}
std::string read_file(const std::string& path) {
    std::ifstream f(path,std::ios::binary);
    if(!f) throw std::runtime_error("cannot open "+path);
    return {std::istreambuf_iterator<char>(f),{}};
}
std::vector<std::string> split(const std::string& line) {
    std::vector<std::string> v;
    std::size_t start=0;
    while(true) {
        auto p=line.find('\t',start);
        v.push_back(line.substr(start,p==std::string::npos?p:p-start));
        if(p==std::string::npos) break;
        start=p+1;
    }
    return v;
}
template<typename S>
std::size_t measure(const S& t,const S& p,const std::vector<std::string>& fields,
                    const char* rep,std::size_t bytes,std::size_t points,
                    std::size_t pattern_points,int repeats,std::ostream& out) {
    const std::vector<S> patterns{p};
    const auto expected=reference(t,p);
    // Warm-up and full reference check, outside recorded measurements.
    for(int m=0;m<4;++m) verify(search(m,t,p,patterns),expected);
#ifdef BENCH_MEMORY
    repeats=1;
#endif
    for(int round=0;round<repeats;++round) for(int slot=0;slot<4;++slot) {
        int m=(round+slot)%4;
#ifdef BENCH_MEMORY
        mem::begin();
        auto result=search(m,t,p,patterns);
        mem::active=false;
        auto peak=mem::peak;
        verify(result,expected);
#else
        auto start=Clock::now();
        auto result=search(m,t,p,patterns);
        auto stop=Clock::now();
        const double ms=std::chrono::duration<double,std::milli>(stop-start).count();
        verify(result,expected);
#endif
        out<<fields[0]<<','<<fields[1]<<','<<fields[2]<<','<<fields[3]<<','
           <<rep<<','<<names[m]<<','<<round<<','<<bytes<<','<<points<<','
           <<t.size()<<','<<pattern_points<<','<<p.size()<<','<<expected.size()<<',';
#ifdef BENCH_MEMORY
        out<<','<<peak<<'\n';
#else
        out<<std::fixed<<std::setprecision(9)<<ms<<",\n";
#endif
    }
    return expected.size();
}
int main(int argc,char** argv) {
    try {
        if(argc!=4) throw std::runtime_error("usage: benchmark workload.tsv results.csv repeats");
        std::ifstream in(argv[1],std::ios::binary);
        std::ofstream out(argv[2],std::ios::binary);
        if(!in||!out) throw std::runtime_error("cannot open workload/results");
        int repeats=std::stoi(argv[3]);
        out<<"instance,language,group,pattern_case,representation,algorithm,repeat,"
              "input_utf8_bytes,input_code_points,input_symbols,pattern_code_points,"
              "pattern_symbols,matches,elapsed_ms,peak_requested_heap_bytes\n";
        std::string line;
        std::size_t done=0;
        while(std::getline(in,line)) {
            if(!line.empty()&&line.back()=='\r') line.pop_back();
            auto f=split(line);
            if(f.size()!=6||f[5].empty()) throw std::runtime_error("invalid workload row");
            auto text=read_file(f[4]);
            auto pattern=f[5];
            auto td=decode_utf8(text), pd=decode_utf8(pattern);
            std::u32string t32(td.begin(),td.end()), p32(pd.begin(),pd.end());
            auto count1=measure(text,pattern,f,"utf8_bytes",text.size(),td.size(),pd.size(),repeats,out);
            auto count2=measure(t32,p32,f,"code_points",text.size(),td.size(),pd.size(),repeats,out);
            if(count1!=count2) throw std::runtime_error("representation match count mismatch");
            if(++done%25==0) std::cout<<"Completed "<<done<<" workloads"<<std::endl;
        }
        if(!out) throw std::runtime_error("results write failed");
        std::cout<<"Completed "<<done<<" workloads; all results verified."<<std::endl;
        return 0;
    } catch(const std::exception& e) { std::cerr<<"ERROR: "<<e.what()<<'\n'; return 1; }
}
"""


def run(args, cwd):
    print("+", subprocess.list2cmdline([str(a) for a in args]), flush=True)
    subprocess.run([str(a) for a in args], cwd=cwd, check=True)


def stable_rng(name):
    return random.Random(int.from_bytes(hashlib.sha256((str(SEED)+name).encode()).digest()[:8],"big"))


def make_patterns(text, name):
    rng=stable_rng(name)
    words=re.findall(r"[^\W\d_]+",text,re.UNICODE)
    candidates={n:[w for w in words if len(w)>=n] for n in (4,8)}
    if not all(candidates.values()):
        return None
    patterns=[]
    for n in (4,8):
        word=rng.choice(candidates[n])
        start=rng.randrange(len(word)-n+1)
        patterns.append((f"present_{n}",word[start:start+n]))
    alphabet=sorted(set("".join(words)))
    if len(alphabet)<2:
        return None
    for _ in range(1000):
        p="".join(rng.choice(alphabet) for _ in range(8))
        if p not in text:
            return patterns+[("absent_8",p)]
    return None


def make_workload(root, result, documents, sizes):
    rows=[]
    scaling=result/"scaling_inputs"
    scaling.mkdir()
    for lang,folder in (("ar","arabic"),("en","english")):
        prepared=root/"datasets"/folder/"wikipedia"/"prepared"
        files=sorted((prepared/"articles").glob("*.txt"))
        if len(files)<documents:
            raise RuntimeError(f"Not enough prepared articles: {prepared}")
        rng=stable_rng(lang)
        rng.shuffle(files)
        accepted=0
        for f in files:
            text=f.read_text(encoding="utf-8")
            patterns=make_patterns(text,lang+f.stem)
            if not patterns:
                continue
            for label,pattern in patterns:
                rows.append([f"{lang}_{f.stem}",lang,"main",label,
                             f.relative_to(root).as_posix(),pattern])
            accepted+=1
            if accepted==documents:
                break
        if accepted!=documents:
            raise RuntimeError(f"Only {accepted} eligible {lang} documents")
        # Equal original code-point lengths across languages and representations.
        with (prepared/"corpus.txt").open(encoding="utf-8") as f:
            full=f.read(max(sizes))
        if len(full)<max(sizes):
            raise RuntimeError(f"Corpus too small: {lang}")
        p=make_patterns(full[:min(sizes)],lang+"_scaling")
        if not p:
            raise RuntimeError(f"Cannot choose scaling pattern: {lang}")
        pattern=p[1][1]
        for n in sizes:
            f=scaling/f"{lang}_{n}.txt"
            f.write_bytes(full[:n].encode("utf-8"))
            rows.append([f"{lang}_scale_{n}",lang,"scaling","present_8",
                         f.relative_to(root).as_posix(),pattern])
    workload=result/"workload.tsv"
    with workload.open("w",encoding="utf-8",newline="\n") as out:
        for row in rows:
            out.write("\t".join(row)+"\n")
    return workload,len(rows)


def summarize(result):
    keys=("instance","language","group","pattern_case","representation","algorithm")
    samples={}
    info={}
    memory={}
    with (result/"memory.csv").open(newline="",encoding="utf-8") as f:
        for row in csv.DictReader(f):
            k=tuple(row[key] for key in keys)
            if k in memory:
                raise RuntimeError("Duplicate memory result")
            memory[k]=row["peak_requested_heap_bytes"]
    with (result/"runtime.csv").open(newline="",encoding="utf-8") as f:
        for row in csv.DictReader(f):
            k=tuple(row[key] for key in keys)
            info[k]=row
            samples.setdefault(k,[]).append(float(row["elapsed_ms"]))
    if samples.keys()!=memory.keys():
        raise RuntimeError("Timing/memory workloads differ")
    extra=("input_utf8_bytes","input_code_points","input_symbols","pattern_code_points","pattern_symbols","matches")
    with (result/"summary.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.writer(f)
        writer.writerow([*keys,*extra,"repetitions","median_ms","iqr_ms","peak_requested_heap_bytes"])
        for k,values in samples.items():
            q=statistics.quantiles(values,n=4,method="inclusive")
            writer.writerow([*k,*(info[k][field] for field in extra),len(values),
                             f"{statistics.median(values):.9f}",f"{q[2]-q[0]:.9f}",memory[k]])
    print(f"Summary: {len(samples)} paired algorithm/representation records",flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root",type=Path,default=Path.cwd())
    ap.add_argument("--smoke",action="store_true",help="small test only; do not use as final evidence")
    args=ap.parse_args()
    root=args.root.resolve()
    if not (root/"CMakeLists.txt").is_file():
        ap.error("Run from the project root (CMakeLists.txt required).")
    gpp=shutil.which("g++")
    if not gpp:
        raise RuntimeError("g++ not found. Run in MSYS2 UCRT64.")
    if os.name != "nt":
        raise RuntimeError("Process-memory runs require Windows (MSYS2 UCRT64).")
    repeats=5 if args.smoke else 9
    documents=2 if args.smoke else 30
    sizes=[10000,50000] if args.smoke else [10000,50000,100000,250000,500000,1000000]

    result=root/"results"/("benchmark_smoke" if args.smoke else "benchmark_final")
    if result.exists():
        raise RuntimeError(f"{result} already exists. Move it before rerunning; no data overwritten.")
    result.mkdir(parents=True)
    build=root/"build"/"research_benchmark"
    build.mkdir(parents=True,exist_ok=True)
    source=build/"research_benchmark.cpp"
    source.write_text(CPP,encoding="utf-8")
    scripts=root/"scripts"
    scripts.mkdir(exist_ok=True)
    target=scripts/"run_benchmark.py"
    if not target.exists():
        shutil.copy2(Path(__file__).resolve(),target)
    workload,n=make_workload(root,result,documents,sizes)
    print(f"Workloads: {n} | repetitions: {repeats}",flush=True)
    version=subprocess.check_output([gpp,"--version"],text=True)
    metadata={"compiler":version,"flags":FLAGS,"os":platform.platform(),
              "machine":platform.machine(),"cpu":os.environ.get("PROCESSOR_IDENTIFIER",platform.processor()),
              "logical_cpus":os.cpu_count(),"python":platform.python_version(),
              "seed":SEED,"documents_per_language":documents,"scaling_code_points":sizes,
              "repetitions":repeats,"warmup_per_method":1,"smoke":args.smoke,
              "timing":"preprocessing + search + materialized output; excludes input I/O, decoding, verification and final output destruction",
              "memory":"fresh Windows process; peak working set and peak private commit",
              "sampling":"fixed pseudorandom article order; first eligible docs and 4/8 code-point present patterns + absent 8; nested prefixes only for scaling",
              "baseline":"std::string::find and std::u32string::find, depending on representation"}
    (result/"environment.json").write_text(json.dumps(metadata,indent=2)+"\n",encoding="utf-8")
    common=[gpp,*FLAGS,"-Iinclude"]
    for name in ("kmp_tests","bmh_tests","aho_tests","shared_correctness"):
        exe=build/(name+".exe")
        run([*common,f"tests/{name}.cpp","src/utf8.cpp","-o",exe],root)
        run([exe],root)
    exe=build/"benchmark.exe"
    run([*common,source,"src/utf8.cpp","-o",exe],root)
    run([exe,workload,result/"runtime.csv",repeats],root)
    from recover_benchmark import recover
    recover(root,result)
    print(f"BENCHMARK COMPLETE: {result}",flush=True)

if __name__=="__main__":
    try:
        main()
    except (OSError,RuntimeError,subprocess.CalledProcessError) as e:
        raise SystemExit(f"ERROR: {e}") from e
