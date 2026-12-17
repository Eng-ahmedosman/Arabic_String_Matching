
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
#define NOMINMAX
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
