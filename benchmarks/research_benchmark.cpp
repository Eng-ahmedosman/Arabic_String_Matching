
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
