#include "local_misrouting.hpp"
#include "config_utils.hpp"
#include "router.hpp"
#include "flit.hpp"
#include "random_utils.hpp"
#include <cstdlib>
#include <iostream>
namespace local_misrouting {
namespace {
Topology topology;
int threshold=90, min_occupancy=0, per_vc=1;
void Require(bool ok, const char *message) {
  if (!ok) { std::cerr << "local_misrouting: " << message << std::endl; std::exit(1); }
}
} // anonymous namespace
void Configure(const Configuration &c) {
  std::string name=c.GetStr("routing_function");
  if (name != "ofar_6vc" && name != "rlm") return;
  Require(c.GetInt("num_vcs") == (name == "rlm" ? 3 : 6), "num_vcs must be exactly 3 (rlm) or 6 (ofar_6vc)");
  Require(c.GetStr("router") == "iq" && c.GetStr("buffer_policy") == "private", "only IQ router/private buffers supported");
  Require(c.GetInt("routing_delay") > 0 && !c.GetInt("noq"), "positive routing_delay and noq=0 required (no lookahead)");
  Require(!c.GetInt("use_read_write") && c.GetInt("classes") == 1, "only single-class non-request/reply traffic supported");
  Require(c.GetInt("buf_size") <= 0 && c.GetInt("vc_buf_size") > 0, "use positive per-VC buffers, not buf_size");
  Require(c.GetInt("global_vc_buf_size") != 0, "global_vc_buf_size must be positive or inherit (-1)");
  threshold=c.GetInt("local_misroute_threshold_percent");
  min_occupancy=c.GetInt("local_misroute_min_percent");
  per_vc=c.GetInt("local_misroute_per_vc");
  Require(threshold >= 0 && threshold <= 100, "threshold percent must be 0..100");
  Require(min_occupancy >= 0 && min_occupancy <= 100, "min occupancy percent must be 0..100");
  Require(per_vc == 0 || per_vc == 1, "per_vc must be 0 or 1");
  int a=c.GetInt("df_a"), p=a/2, groups=c.GetInt("df_g");
  Require(p > 0 && a == 2*p && groups == a*p+1,
          "PIAR requires canonical df_a=2*p, df_g=df_a*p+1");
  Require(c.GetStr("df_arrangement") == "absolute_arrangement" && !c.GetInt("link_failures"),
          "PIAR requires absolute_arrangement without failed links");
  topology={p,a,groups};
}
// PIAR global ports follow unordered adjacency order, not canonical numbering.
static Hop PhysicalHop(const Router *r, Hop h) {
  if (h.next < 0) return h;
  for (int port=topology.p; port<r->NumOutputs(); ++port) {
    const Router *sink=r->GetOutputChannel(port)->GetSink();
    if (sink && sink->GetID() == h.next) { h.port=port; return h; }
  }
  Require(false, "canonical next router is absent from PIAR wiring");
  return h;
}
static double Occupancy(const Router *r, const Hop &h, bool rlm) {
  int first=per_vc ? h.vc : 0;
  int end=per_vc ? h.vc+1 : (h.global ? 2 : (rlm ? 3 : 6));
  int used=0, capacity=0;
  for (int vc=first; vc<end; ++vc) {
    used+=r->GetUsedCreditForVC(h.port,vc);
    capacity+=r->LocalMisrouteCapacity(h.port,vc);
  }
  Require(capacity > 0, "output query returned zero effective capacity");
  return 100.0*used/capacity;
}
static void Route(const Router *r, const Flit *f, int input, OutputSet *out, bool inject, bool rlm) {
  out->Clear();
  if (inject) { out->AddRange(-1,0,rlm ? 2 : 5); return; }
  assert(r && f->head);
  State &s=f->lm;
  if (input < topology.p) {
    s=State();
    f->minimal=1; // Existing PIAR MIN/NON packet state.
    if (topology.Group(f->src/topology.p) == topology.Group(f->dest/topology.p)) s.stage=2;
  }
  int rid=r->GetID();
  Hop chosen=PhysicalHop(r,Minimal(topology,rid,f->dest,s,rlm));
  if (chosen.next < 0) { out->AddRange(chosen.port,0,0); return; }
  double qmin=Occupancy(r,chosen,rlm);
  bool blocked=!r->LocalMisrouteAvailable(chosen.port,chosen.vc);
  if (s.mandatory_global || (blocked && qmin >= min_occupancy)) {
    std::vector<Hop> legal=Alternatives(topology,rid,f->src,f->dest,s,rlm), ready;
    for (Hop &h : legal) h=PhysicalHop(r,h);
    for (const Hop &h : legal)
      if (r->LocalMisrouteAvailable(h.port,h.vc) &&
          (s.mandatory_global || Occupancy(r,h,rlm) <= qmin*threshold/100.0))
        ready.push_back(h);
    if (!ready.empty()) chosen=ready[RandomInt(ready.size()-1)];
    else if (s.mandatory_global) {
      Require(!legal.empty(), "mandatory GLOBAL has no legal port");
      chosen=legal[RandomInt(legal.size()-1)];
    }
  }
  if (chosen.detour) f->minimal=0;
  Advance(topology,rid,f->src,f->dest,chosen,s);
  out->AddRange(chosen.port,chosen.vc,chosen.vc);
}
void RouteOfar(const Router *r, const Flit *f, int input, OutputSet *out, bool inject) {
  Route(r,f,input,out,inject,false);
}
void RouteRlm(const Router *r, const Flit *f, int input, OutputSet *out, bool inject) {
  Route(r,f,input,out,inject,true);
}
} // namespace local_misrouting
