#include <sst_config.h>
#include "emberwindowedpermutation.h"
#include <climits>
#include <fstream>
#include <sstream>
using namespace SST::Ember;
EmberWindowedPermutation::EmberWindowedPermutation(ComponentId_t id, Params& p)
    : EmberMessagePassingGenerator(id,p,"WindowedPermutation") {
    bytes=p.find<uint32_t>("arg.messagesize",8192);
    messages=p.find<uint32_t>("arg.messages_per_round",2);
    iterations=p.find<uint64_t>("arg.iterations",1000000000);
    hold=p.find<uint64_t>("arg.permhold",1); seed=p.find<uint64_t>("arg.seed",1);
    delay=p.find<uint64_t>("arg.wait2start",100);
    scope=p.find<std::string>("arg.scope","group_local");
    groupText=p.find<std::string>("arg.groups","");
    prefix=p.find<std::string>("arg.stats_prefix","windowed_permutation");
    job=p.find<std::string>("arg.job_id",std::to_string(getJobId()));
    uint32_t width=p.find<uint32_t>("arg.window_rounds",8);
    if(!bytes || !messages || messages>INT_MAX/2 || !hold || !width || iterations>INT_MAX ||
       (scope!="group_local" && scope!="job_wide") ||
       uint64_t(width)>SIZE_MAX/(uint64_t(bytes)*messages*2))
        fatal(CALL_INFO,-1,"Invalid WindowedPermutation parameters\n");
    window.reset(new WindowedPermutation::Window(iterations,width));
    memSetBacked();
}
void EmberWindowedPermutation::initialize() {
    std::istringstream input(groupText); std::string token;
    while(std::getline(input,token,',')) {
        size_t used=0; int value=-1;
        try { value=std::stoi(token,&used); } catch(...) { used=0; }
        if(!used || used!=token.size() || value<0) fatal(CALL_INFO,-1,"Invalid groups\n");
        groups.push_back(value);
    }
    if(groups.size()!=size_t(size()) || groupText.empty() || groupText.back()==',')
        fatal(CALL_INFO,-1,"groups length must equal MPI job size\n");
    peers=WindowedPermutation::permutation(groups,scope=="group_local",seed,0);
    idle=peers.at(rank())<0; initialized=true;
    if(idle) return;
    slots.resize(window->width);
    for(auto& s:slots) { s.requests.resize(2*messages); s.payload.resize(size_t(bytes)*2*messages); }
}
void EmberWindowedPermutation::post(Queue& q,size_t index,uint64_t round) {
    if(epoch!=round/hold) { epoch=round/hold;
        peers=WindowedPermutation::permutation(groups,scope=="group_local",seed,epoch); }
    int dst=peers[rank()], src=-1;
    for(size_t i=0;i<peers.size();++i) if(peers[i]==rank()) src=i;
    if(src<0 || dst<0) fatal(CALL_INFO,-1,"Permutation inverse missing\n");
    Slot& s=slots[index]; const uint32_t tag=uint32_t(round+1);
    for(uint32_t m=0;m<messages;++m) {
        enQ_irecv(q,Hermes::MemAddr(0x1000+(index*2*messages+m)*uint64_t(bytes),s.payload.data()+size_t(m)*bytes),bytes,CHAR,
            src,tag,GroupWorld,&s.requests[m]);
        enQ_compute(q,[this,src]() -> uint64_t { ++received; recvPeers.insert(src); return 0; });
    }
    for(uint32_t m=0;m<messages;++m) {
        enQ_isend(q,Hermes::MemAddr(0x1000+(index*2*messages+messages+m)*uint64_t(bytes),s.payload.data()+size_t(messages+m)*bytes),bytes,CHAR,
            dst,tag,GroupWorld,&s.requests[messages+m]);
        enQ_compute(q,[this,dst]() -> uint64_t { ++sent; sendPeers.insert(dst);
            (groups[dst]==groups[rank()]?localBytes:crossBytes)+=bytes; return 0; });
    }
    enQ_compute(q,[this]() -> uint64_t { ++postedRounds; return 0; });
}
bool EmberWindowedPermutation::generate(Queue& q) {
    if(!started) { started=true; enQ_compute(q,delay); return false; }
    if(!initialized) initialize();
    if(idle) { if(idleRounds<iterations) { ++idleRounds; enQ_compute(q,1); return false; } return true; }
    if(window->waiting) { window->retire(); completeMessages+=messages; }
    while(window->canPost()) { uint64_t round=window->posted; size_t slot=window->post(); post(q,slot,round); }
    if(window->active()) { size_t slot=window->wait(); enQ_waitall(q,2*messages,slots[slot].requests.data()); return false; }
    return true;
}
void EmberWindowedPermutation::writeStats() {
    if(wrote) return; wrote=true;
    std::ofstream out(prefix+".job"+job+"."+scope+".rank"+std::to_string(rank())+".json");
    if(!out) fatal(CALL_INFO,-1,"Cannot write WindowedPermutation stats\n");
    out<<"{\n\"rank\":"<<rank()<<",\"scope\":\""<<scope<<"\",\n"
       <<"\"snapshot_ns\":"<<getCurrentSimTimeNano()<<",\n"
       <<"\"posted_rounds\":"<<postedRounds<<",\"completed_rounds\":"<<window->completed<<",\n"
       <<"\"posted_send_messages\":"<<sent<<",\"posted_recv_messages\":"<<received<<",\n"
       <<"\"completed_send_messages\":"<<completeMessages<<",\"completed_recv_messages\":"<<completeMessages<<",\n"
       <<"\"posted_send_bytes\":"<<sent*bytes<<",\"posted_recv_bytes\":"<<received*bytes<<",\n"
       <<"\"completed_send_bytes\":"<<completeMessages*bytes<<",\"completed_recv_bytes\":"<<completeMessages*bytes<<",\n"
       <<"\"local_send_bytes\":"<<localBytes<<",\"cross_group_send_bytes\":"<<crossBytes<<",\n"
       <<"\"max_active_slots\":"<<window->high<<",\"active_slots\":"<<window->active()<<",\n";
    out<<"\"payload_capacity_bytes\":"<<(idle?0:uint64_t(window->width)*2*messages*bytes)<<",\n"
       <<"\"seed\":"<<seed<<",\"permhold\":"<<hold<<",\"window_rounds\":"<<window->width<<",\n"
       <<"\"messagesize\":"<<bytes<<",\"messages_per_round\":"<<messages<<",\n"
       <<"\"send_peers\":[";
    bool comma=false; for(int p:sendPeers) { if(comma) out<<','; out<<p; comma=true; }
    out<<"],\"recv_peers\":["; comma=false;
    for(int p:recvPeers) { if(comma) out<<','; out<<p; comma=true; }
    out<<"],\"idle\":"<<(idle?"true":"false")<<"}\n";
    out.flush(); if(!out) fatal(CALL_INFO,-1,"Failed writing motif stats\n");
}
void EmberWindowedPermutation::finish() { writeStats(); }
void EmberWindowedPermutation::completed(const SST::Output* output,uint64_t time) {
    writeStats(); EmberMessagePassingGenerator::completed(output,time);
}
