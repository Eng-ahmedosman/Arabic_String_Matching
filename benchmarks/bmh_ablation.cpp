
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
