#pragma once
#include <map>
#include <string>
#include <stdexcept>
#include <cstdint>
namespace ForegroundStop {
struct Record { uint64_t start=0,end=0,completion_ns=0; unsigned phases=0; };
struct Tracker {
    int expected=0,job=-1; std::string motif; bool stopped=false;
    std::map<int,Record> completed;
    std::map<const void*,int> registered;
    void add(const void* owner,int j,int rank,int size,const std::string& name) {
        if(j!=0 || size<=0 || rank<0 || rank>=size) throw std::runtime_error("invalid foreground identity");
        if(expected && (expected!=size || job!=j || motif!=name)) throw std::runtime_error("foreground configuration changed");
        if(!owner || completed.count(rank)) throw std::runtime_error("duplicate/null registration");
        for(auto& p:registered) if(p.second==rank) throw std::runtime_error("duplicate registered rank");
        if(!registered.emplace(owner,rank).second) throw std::runtime_error("duplicate registration");
        expected=size; job=j; motif=name;
    }
    bool complete(const void* owner,int j,int rank,int size,const Record& r,unsigned phases) {
        if(!registered.count(owner) || j!=job || size!=expected || registered.at(owner)!=rank || r.end<r.start || r.phases!=phases) throw std::runtime_error("invalid/incomplete measurement");
        if(!completed.emplace(rank,r).second) throw std::runtime_error("duplicate completed rank");
        registered.erase(owner); // Retire address, retain completed rank identity.
        return completed.size()==size_t(expected) && registered.empty();
    }
    void requireComplete() const { if(completed.size()!=size_t(expected) || !expected) throw std::runtime_error("missing foreground rank"); }
};
// Exact logical name plus exact ELI name are validated independently.
// These free functions add no members or virtual slots to Ember classes.
// Each rank is enrolled once after MPI Init has populated communicator caches.
// Completion reads closed scientific CSV records, never Init/Fini/background.
// Generator pointers are identity tokens only; deleted generators are not read.
struct Options {
    std::string motif,eli,iterations="1",wait="true",count="1",compute="0";
    std::string lulesh[4]={"1","1","1","1"};
};
uint64_t decimal(const std::string&,uint64_t maximum=UINT64_MAX);
unsigned iterationCount(const Options&);
void validate(const Options&,int job,int index,int count,bool init,bool fini);
void configure(const void*,int,int,int,const Options&,uint64_t now);
bool isRegistered(const void*);
// Query is lazy: off and non-MPI generators never enter the MPI callback.
template<class Query> bool completedIfRegistered(const void* g,Query query) {
    return isRegistered(g) && query();
}
bool completed(const void*,int,int,int,uint64_t);
void engineCreated();
void engineDestroyed();
void verifyFinish();
void finishReceipt(uint64_t,uint64_t);
// Explicit false enables cutoff; true disables it. Other tokens are rejected.
// Missing per-motif option defaults to true at the library boundary.
// New cohort drivers explicitly send false for job0 scientific motif only.
// Early ranks retain Fini and the last rank is stopped before its transition.
// Receipt timestamps distinguish scientific measurement end and engine stop.
// No network-drain guarantee is made by this protocol.
}
