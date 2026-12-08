#ifndef BOOKSIM_LOCAL_MISROUTING_POLICY_HPP
#define BOOKSIM_LOCAL_MISROUTING_POLICY_HPP
#include <cassert>
#include <vector>
namespace local_misrouting {
struct State {
  int stage = 0, local_hops = 0, previous = -1;
  bool mandatory_global = false, detoured = false;
  // Independent ablations: no changes to stage, eligibility, or CGA.
  bool fog_vc = false, fog_strict = false;
  int last_vc = 0;
  bool last_global = false;
};
inline int FogNextVC(const State &s, bool out_global, bool rlm) {
  const bool types[8] = {false,false,true,false,false,true,false,false};
  const int ofar[8] = {0,1,0,2,3,1,4,5};
  const int restricted[8] = {0,0,0,1,1,1,2,2};
  const int *vcs = rlm ? restricted : ofar;
  int index = -1;
  if (s.previous >= 0) {
    for (int i=0; i<8; ++i)
      if (types[i] == s.last_global && vcs[i] == s.last_vc) { index=i; break; }
    assert(index >= 0); // Deliberately FIRST matching duplicate RLM local VC.
  }
  for (int i=index+1; i<8; ++i) if (types[i] == out_global) return vcs[i];
  assert(false && "FOG sequence exhausted");
  return -1;
}
inline bool FogStrictRoute(int s, int i, int d) {
  const auto parity=[](int x, int y) { return (x%2) == (y%2); };
  bool result=false;
  if (s > i) result=!parity(i,s);
  if (i > d) result=parity(i,d);
  if ((s < i) && (i < d)) result=parity(d,s) ? true : parity(i,s);
  return result;
}
inline int LinkClass(int from, int to) {
  assert(from != to);
  const bool odd = ((from ^ to) & 1) != 0;
  return odd ? (from > to ? 0 : 2) : (from < to ? 1 : 3);
}
inline bool StrictRoute(int a, int b, int c) {
  return a != b && b != c && LinkClass(a,b) <= LinkClass(b,c);
}
struct Hop { int next, port, vc; bool global, detour; };
struct Topology {
  int p, a, groups;
  int Group(int r) const { return r / a; }
  int Exit(int group, int dest) const {
    return group*a + (dest < group ? dest : dest-1)/p;
  }
  int LocalPort(int r, int next) const {
    return p + next%a - (next > r ? 1 : 0);
  }
  int GlobalGroup(int r, int port) const {
    int group = (r%a)*p + port-(p+a-1);
    return group >= Group(r) ? group+1 : group;
  }
  int GlobalNext(int r, int port) const {
    return Exit(GlobalGroup(r,port), Group(r));
  }
} ;
inline int LocalVC(const State &s, bool rlm) {
  assert(s.stage >= 0 && s.stage <= 2 && s.local_hops < 2);
  if (s.fog_vc) return FogNextVC(s,false,rlm);
  return rlm ? s.stage : 2*s.stage+s.local_hops;
}
inline Hop Minimal(const Topology &t, int r, int dest, const State &s, bool rlm) {
  int dg=t.Group(dest/t.p), group=t.Group(r);
  if (dest/t.p == r) return {-1,dest%t.p,0,false,false};
  if (s.mandatory_global) {
    int port=t.p+t.a-1;
    return {t.GlobalNext(r,port),port,0,true,true};
  }
  int target = group == dg ? dest/t.p : t.Exit(group,dg);
  if (target != r) return {target,t.LocalPort(r,target),LocalVC(s,rlm),false,false};
  int port=t.p+t.a-1+(dg < group ? dg : dg-1)%t.p;
  assert(s.stage < 2);
  return {t.GlobalNext(r,port),port,s.fog_vc ? FogNextVC(s,true,rlm) : s.stage,true,false};
}
inline std::vector<Hop> Alternatives(const Topology &t, int r, int src,
    int dest, const State &s, bool rlm) {
  std::vector<Hop> result;
  int group=t.Group(r), dg=t.Group(dest/t.p), sg=t.Group(src/t.p);
  Hop min=Minimal(t,r,dest,s,rlm);
  if (min.next < 0) return result;
  bool source=group == sg && group != dg;
  if (source && (s.mandatory_global || s.local_hops == 0)) {
    for (int port=t.p+t.a-1; port<t.p+t.a-1+t.p; ++port) {
      if (!s.mandatory_global && port == min.port) continue;
      result.push_back({t.GlobalNext(r,port),port,0,true,true});
    }
    return result;
  }
  bool mm=source && s.local_hops == 1 && min.global;
  bool local=!source && s.local_hops == 0 && !min.global;
  if (s.detoured || (!mm && !local)) return result;
  for (int next=group*t.a; next<(group+1)*t.a; ++next) {
    if (next == r || next == min.next) continue;
    bool legal=mm ? StrictRoute(s.previous,r,next) : StrictRoute(r,next,min.next);
    if (s.fog_strict && rlm)
      legal=mm ? FogStrictRoute(s.previous%t.a,r%t.a,next%t.a)
               : FogStrictRoute(r%t.a,next%t.a,min.next%t.a);
    if (rlm && !legal) continue;
    int vc=LocalVC(s,rlm);
    if (s.fog_vc && rlm) vc=mm ? s.last_vc : s.last_vc+1;
    result.push_back({next,t.LocalPort(r,next),vc,false,true});
  }
  return result;
}
inline void Advance(const Topology &t, int r, int src, int dest, const Hop &h, State &s) {
  if (h.next < 0) return;
  if (h.global) {
    assert(s.stage < 2);
    s.stage=t.Group(h.next) == t.Group(dest/t.p) ? 2 : 1;
    s.local_hops=0; s.detoured=false; s.mandatory_global=false;
  } else {
    assert(s.local_hops < 2);
    ++s.local_hops; s.detoured=s.detoured || h.detour;
    if (h.detour && t.Group(r) == t.Group(src/t.p) && t.Group(r) != t.Group(dest/t.p))
      s.mandatory_global=true;
  }
  s.previous=r;
  s.last_vc=h.vc; s.last_global=h.global;
}
} // namespace local_misrouting
#endif
