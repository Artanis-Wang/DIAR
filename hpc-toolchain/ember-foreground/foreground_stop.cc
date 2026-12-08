#include "foreground_stop.h"
#include <sst/core/simulation.h>
#include <fstream>
#include <sstream>
#include <memory>
#include <algorithm>
#include <sys/stat.h>
#include <unistd.h>
#include <limits.h>
#include <vector>
namespace ForegroundStop {
struct Config {
    int job,rank,size; unsigned iterations,phases; std::string motif,path;
    uint64_t begin; dev_t device; ino_t inode;
};
static thread_local std::unique_ptr<Tracker> tracker;
static thread_local std::map<const void*,Config> configs;
static thread_local unsigned engines=0;
void engineCreated() { ++engines; }
void engineDestroyed() {
    if(!engines) throw std::runtime_error("unbalanced engine lifecycle");
    if(!--engines) {tracker.reset();configs.clear();}
}
bool isRegistered(const void* g) { return configs.count(g)!=0; }
uint64_t decimal(const std::string& s,uint64_t maximum) {
    uint64_t value=0;
    if(s.empty()) throw std::runtime_error("empty decimal");
    if(s.size()>1 && s[0]=='0') throw std::runtime_error("noncanonical decimal: "+s);
    for(char c:s) {
        if(c<'0' || c>'9' || uint64_t(c-'0')>maximum || value>(maximum-(c-'0'))/10)
            throw std::runtime_error("invalid/out-of-range decimal: "+s);
        value=value*10+(c-'0');
    }
    return value;
}
void verifyFinish() { if(tracker) { tracker->requireComplete(); if(!tracker->stopped) throw std::runtime_error("foreground did not trigger cutoff"); } }
unsigned iterationCount(const Options& o) {
    // Several motifs use signed loop counters; reserve the terminal increment.
    auto n=decimal(o.iterations,std::min<uint64_t>(INT_MAX-1,UINT32_MAX/(o.motif=="Lulesh"?4u:1u)));
    if(!n) throw std::runtime_error("positive iterations required");
    return unsigned(n);
}
void validate(const Options& o,int job,int index,int count,bool init,bool fini) {
    if(o.wait!="false" && o.wait!="true") throw std::runtime_error("wait_for_fini must be literal true or false");
    if(o.wait=="true") return;
    const std::map<std::string,std::string> allowed={{"Allreduce","ember.AllreduceMotif"},{"FFT3D","ember.FFT3DMotif"},{"Stencil5d","ember.StencilNdMotif"},{"Lulesh","ember.LuleshMotif"},{"LQCD","ember.LQCDMotif"},{"NASLU","ember.NASLUMotif"}};
    if(!allowed.count(o.motif) || allowed.at(o.motif)!=o.eli) throw std::runtime_error("unsupported foreground motif");
    if(job!=0 || index!=1 || count!=3 || !init || !fini) throw std::runtime_error("cutoff requires job0 Init/scientific/Fini");
    iterationCount(o);
    if(o.motif=="Lulesh") for(const auto& flag:o.lulesh)
        if(decimal(flag,INT_MAX)==0) throw std::runtime_error("cutoff requires all four Lulesh operations");
    if(o.motif=="Allreduce") { decimal(o.count,INT_MAX); decimal(o.compute,INT_MAX); }
    auto dims=SST::Simulation::getSimulation()->getNumRanks();
    if(dims.rank!=1 || dims.thread!=1) throw std::runtime_error("requires single SST process/thread");
}
static std::string header(const std::string& motif) {
    std::string h="rank,ite,start(ns),stop(ns),comm(ns)";
    if(motif=="Allreduce") h+=",comm_start";
    if(motif=="Lulesh") h+=",phase(bcast-reduce-nn3d-sweep3d)";
    if(motif=="FFT3D") for(int i=0;i<12;++i) h+=",stamp"+std::to_string(i);
    if(motif=="LQCD") h+=",parity1_start,parity1_end,parity1_start2,parity1_end2,parity2_start,parity2_end,parity2_start2,parity2_end2,allred1_start,allred1_end,allred2_start,allred2_end";
    return h;
}
static std::vector<std::string> fields(const std::string& line) {
    std::vector<std::string> v; size_t begin=0,end;
    do { end=line.find(',',begin); v.push_back(line.substr(begin,end-begin)); begin=end+1; }
    while(end!=std::string::npos);
    return v;
}
static struct stat ownedFile(const std::string& path) {
    struct stat st;
    if(lstat(path.c_str(),&st) || !S_ISREG(st.st_mode) || st.st_uid!=geteuid() || st.st_nlink!=1)
        throw std::runtime_error("missing/unsafe scientific file: "+path);
    return st;
}
void configure(const void* g,int job,int rank,int size,const Options& o,uint64_t now) {
    validate(o,job,1,3,true,true);
    if(o.wait=="true") return;
    unsigned iterations=iterationCount(o);
    std::string path="ember_stats/ember"+o.motif;
    if(o.motif=="Allreduce") path+="_"+std::to_string(iterations)+"_"+std::to_string(decimal(o.count,INT_MAX))+"_"+std::to_string(decimal(o.compute,INT_MAX));
    path+="_rank"+std::to_string(rank)+"_"+std::to_string(size)+".stats";
    auto st=ownedFile(path);
    // Constructors must have freshly truncated this exact rank/parameter file.
    std::ifstream initial(path); std::string first,extra;
    if(!std::getline(initial,first) || first!=header(o.motif) || std::getline(initial,extra) || !initial.eof())
        throw std::runtime_error("scientific file not freshly initialized: "+path);
    if(!tracker) tracker.reset(new Tracker);
    tracker->add(g,job,rank,size,o.motif);
    configs.emplace(g,Config{job,rank,size,iterations,o.motif=="Lulesh"?4u:1u,o.motif,path,now,st.st_dev,st.st_ino});
}
static Record readStats(const Config& c,uint64_t now) {
    auto st=ownedFile(c.path);
    if(st.st_dev!=c.device || st.st_ino!=c.inode) throw std::runtime_error("scientific file replaced");
    std::ifstream in(c.path); std::string line;
    if(!std::getline(in,line) || line!=header(c.motif)) throw std::runtime_error("invalid scientific header");
    const auto columns=fields(line).size();
    Record r; r.start=UINT64_MAX; r.completion_ns=now;
    while(std::getline(in,line)) {
        auto v=fields(line); std::vector<uint64_t> n;
        if(in.eof() || v.size()!=columns) throw std::runtime_error("truncated/invalid scientific row");
        for(const auto& s:v) n.push_back(decimal(s));
        if(n[0]!=uint64_t(c.rank) || n[1]!=r.phases/c.phases+1 || r.phases>=c.phases*c.iterations)
            throw std::runtime_error("invalid scientific identity/iteration");
        if(c.phases==4 && n[5]!=r.phases%4) throw std::runtime_error("incomplete Lulesh stages");
        auto start=n[2],end=n[3];
        if(start<c.begin || (r.phases && start<r.end) || end<start || end>now || n[4]>end-start)
            throw std::runtime_error("invalid/nonmonotonic scientific timestamps");
        if(c.phases!=4) for(size_t i=5;i<n.size();++i)
            if(n[i]<start || n[i]>end || (i>5 && n[i]<n[i-1])) throw std::runtime_error("invalid scientific stamp");
        r.start=std::min(r.start,start);r.end=end;++r.phases;
    }
    if(!in.eof() || in.bad()) throw std::runtime_error("scientific file read error");
    if(r.phases!=c.phases*c.iterations) throw std::runtime_error("incomplete scientific iterations/phases");
    return r;
}
bool completed(const void* g,int job,int rank,int size,uint64_t now) {
    auto it=configs.find(g); if(it==configs.end()) return false;
    const auto& c=it->second; auto r=readStats(c,now);
    bool last=tracker->complete(g,job,rank,size,r,c.phases*c.iterations);
    configs.erase(it); return last;
}
void finishReceipt(uint64_t cycle,uint64_t ns) {
    if(!tracker || tracker->stopped) throw std::runtime_error("invalid stop request");
    auto& t=*tracker; t.requireComplete(); uint64_t total=0,end=0;
    std::ofstream out("measurement_stop.json");
    out<<"{\"protocol_version\":2,\"job_id\":0,\"motif\":\""<<t.motif<<"\",\"expected\":"<<t.expected;
    out<<",\"completed\":"<<t.completed.size()<<",\"wait_for_fini\":false,\"cutoff_cycle\":"<<cycle<<",\"cutoff_ns\":"<<ns;
    out<<",\"rank_ids\":[";bool first=true;
    for(auto& r:t.completed) {if(!first)out<<",";first=false;out<<r.first;total+=r.second.phases;end=std::max(end,r.second.end);}
    out<<"],\"all_phases_count\":"<<total<<",\"measurement_end_ns\":"<<end<<",\"all_ranks_complete\":true";
    out<<",\"reason\":\"foreground_measurement_complete\",\"network_drained\":null,\"ranks\":["; first=true;
    for(auto& p:t.completed) {if(!first)out<<",";first=false;const auto& r=p.second;
        out<<"{\"rank\":"<<p.first<<",\"start_ns\":"<<r.start<<",\"measurement_end_ns\":"<<r.end<<",\"completion_ns\":"<<r.completion_ns<<",\"all_phases_count\":"<<r.phases<<"}";}
    out<<"]}\n";out.close(); if(!out)throw std::runtime_error("cannot persist receipt");t.stopped=true;
}
}
