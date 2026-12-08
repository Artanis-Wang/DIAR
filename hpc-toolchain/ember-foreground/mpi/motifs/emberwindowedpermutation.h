#ifndef EMBER_WINDOWED_PERMUTATION_H
#define EMBER_WINDOWED_PERMUTATION_H
#include "mpi/embermpigen.h"
#include "windowedpermutation.h"
#include <memory>
#include <set>
namespace SST { namespace Ember {
class EmberWindowedPermutation : public EmberMessagePassingGenerator {
public:
    SST_ELI_REGISTER_SUBCOMPONENT_DERIVED(EmberWindowedPermutation,"ember",
        "WindowedPermutationMotif",SST_ELI_ELEMENT_VERSION(1,0,0),
        "Rolling FIFO window of deterministic random permutations",SST::Ember::EmberGenerator)
    SST_ELI_DOCUMENT_PARAMS(
        {"arg.messagesize","Bytes per message","8192"},
        {"arg.messages_per_round","Messages in each direction","2"},
        {"arg.window_rounds","Maximum live rounds","8"},
        {"arg.permhold","Rounds per permutation","1"},
        {"arg.seed","Portable PRNG seed","1"},
        {"arg.iterations","Finite rounds, at most INT_MAX","1000000000"},
        {"arg.wait2start","Initial delay ns","100"},
        {"arg.scope","group_local or job_wide","group_local"},
        {"arg.groups","Physical group IDs in JOB rank order",""},
        {"arg.job_id","Unique output job label (defaults engine job)",""},
        {"arg.stats_prefix","Output path prefix","windowed_permutation"})
    EmberWindowedPermutation(ComponentId_t, Params&);
    bool generate(std::queue<EmberEvent*>&) override;
    void finish() override;
    void completed(const SST::Output*,uint64_t) override;
private:
    struct Slot { std::vector<MessageRequest> requests; std::vector<char> payload; };
    uint32_t bytes, messages; uint64_t iterations, hold, seed, delay;
    std::string scope, groupText, prefix, job;
    std::vector<int> groups, peers; std::set<int> sendPeers, recvPeers;
    std::unique_ptr<WindowedPermutation::Window> window;
    std::vector<Slot> slots;
    uint64_t epoch=UINT64_MAX, postedRounds=0, sent=0, received=0;
    uint64_t localBytes=0, crossBytes=0, completeMessages=0, idleRounds=0;
    bool started=false, initialized=false, idle=false, wrote=false;
    void initialize(); void post(Queue&,size_t,uint64_t); void writeStats();
};
}}
#endif
