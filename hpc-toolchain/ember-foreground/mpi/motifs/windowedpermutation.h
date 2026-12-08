#ifndef EMBER_WINDOWED_PERMUTATION_HELPER_H
#define EMBER_WINDOWED_PERMUTATION_HELPER_H
#include <algorithm>
#include <cstdint>
#include <map>
#include <stdexcept>
#include <vector>
namespace WindowedPermutation {
struct RNG {
    uint64_t state;
    uint64_t next() { uint64_t z=(state+=UINT64_C(0x9e3779b97f4a7c15));
        z=(z^(z>>30))*UINT64_C(0xbf58476d1ce4e5b9);
        z=(z^(z>>27))*UINT64_C(0x94d049bb133111eb); return z^(z>>31); }
    uint64_t bounded(uint64_t n) { const uint64_t t=-n%n;
        for (;;) { const uint64_t r=next(); if (r>=t) return r%n; } }
};
inline std::vector<int> permutation(const std::vector<int>& groups, bool local,
        uint64_t seed, uint64_t epoch) {
    RNG mix{seed}; mix.state ^= epoch*UINT64_C(0xd1342543de82ef95);
    RNG rng{mix.next()}; std::map<int,std::vector<int>> buckets;
    for (size_t i=0;i<groups.size();++i) buckets[local?groups[i]:0].push_back(i);
    std::vector<int> out(groups.size(),-1);
    for (const auto& bucket:buckets) {
        const auto& ranks=bucket.second; if (ranks.size()<2) continue;
        std::vector<int> p; bool fixed;
        do { p=ranks; for(size_t n=p.size();n>1;--n) std::swap(p[n-1],p[rng.bounded(n)]);
            fixed=false; for(size_t i=0;i<p.size();++i) fixed|=p[i]==ranks[i];
        } while(fixed);
        for(size_t i=0;i<p.size();++i) out[ranks[i]]=p[i];
    } return out;
}
struct Window {
    uint64_t posted=0, completed=0, limit; size_t width, high=0;
    bool waiting=false;
    Window(uint64_t n,size_t w):limit(n),width(w) { if(!w) throw std::invalid_argument("zero window"); }
    size_t active() const { return posted-completed; }
    bool canPost() const { return posted<limit && active()<width && !waiting; }
    size_t post() { if(!canPost()) throw std::logic_error("unsafe reuse");
        size_t slot=posted++%width; high=std::max(high,active()); return slot; }
    size_t wait() { if(waiting || !active()) throw std::logic_error("invalid wait");
        waiting=true; return completed%width; }
    void retire() { if(!waiting) throw std::logic_error("premature reclaim");
        ++completed; waiting=false; }
};
}
#endif
