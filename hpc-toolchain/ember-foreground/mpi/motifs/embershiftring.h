// HPC512 background motif:
// Concurrent shift ring — every rank isends to (rank+1)%size and irecvs
// from (rank-1)%size each iteration, `batch` pairs in flight, waitall-paced.
// Intended to run as a NON-PRIMARY background job (motifN.primary=0) so the
// simulation ends the moment the primary (observed) job completes.

#ifndef _H_EMBER_SHIFT_RING
#define _H_EMBER_SHIFT_RING

#include "mpi/embermpigen.h"

namespace SST {
namespace Ember {

class EmberRingShiftGenerator : public EmberMessagePassingGenerator {

public:
    SST_ELI_REGISTER_SUBCOMPONENT_DERIVED(
        EmberRingShiftGenerator,
        "ember",
        "RingShiftMotif",
        SST_ELI_ELEMENT_VERSION(1,0,0),
        "Concurrent shift ring background: all ranks send to next / recv from prev simultaneously",
        SST::Ember::EmberRingShiftGenerator
    )

    SST_ELI_DOCUMENT_PARAMS(
        {   "arg.messagesize",  "Message size in bytes (keep <= eager threshold)",  "8192"},
        {   "arg.iterations",   "Iterations (set huge for persistent background)",   "1"},
        {   "arg.batch",        "Concurrent isend/irecv pairs per iteration",        "8"},
        {   "arg.wait2start",   "Nanoseconds of compute before first send",          "1"},
    )

    SST_ELI_DOCUMENT_STATISTICS(
        { "time-Init", "Time spent in Init event",          "ns",  0},
        { "time-Finalize", "Time spent in Finalize event",  "ns", 0},
        { "time-Rank", "Time spent in Rank event",          "ns", 0},
        { "time-Size", "Time spent in Size event",          "ns", 0},
        { "time-Send", "Time spent in Recv event",          "ns", 0},
        { "time-Recv", "Time spent in Recv event",          "ns", 0},
        { "time-Irecv", "Time spent in Irecv event",        "ns", 0},
        { "time-Isend", "Time spent in Isend event",        "ns", 0},
        { "time-Wait", "Time spent in Wait event",          "ns", 0},
        { "time-Waitall", "Time spent in Waitall event",    "ns", 0},
        { "time-Waitany", "Time spent in Waitany event",    "ns", 0},
        { "time-Compute", "Time spent in Compute event",    "ns", 0},
        { "time-Barrier", "Time spent in Barrier event",    "ns", 0},
        { "time-Alltoallv", "Time spent in Alltoallv event", "ns", 0},
        { "time-Alltoall", "Time spent in Alltoall event",  "ns", 0},
        { "time-Allreduce", "Time spent in Allreduce event", "ns", 0},
        { "time-Reduce", "Time spent in Reduce event",      "ns", 0},
        { "time-Bcast", "Time spent in Bcast event",        "ns", 0},
        { "time-Gettime", "Time spent in Gettime event",    "ns", 0},
        { "time-Commsplit", "Time spent in Commsplit event", "ns", 0},
        { "time-Commcreate", "Time spent in Commcreate event", "ns", 0},
    )

public:
    EmberRingShiftGenerator(SST::ComponentId_t id, Params& params);
    bool generate( std::queue<EmberEvent*>& evQ);

private:
    std::vector<MessageRequest> m_reqs;
    uint32_t m_messageSize;
    uint32_t m_iterations;
    uint32_t m_batch;
    uint64_t m_wait2start;
    uint32_t m_loopIndex;
    void*    m_sendBuf;
    void*    m_recvBuf;
};

}
}

#endif
