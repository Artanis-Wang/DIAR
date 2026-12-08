// HPC512 background motif.
// Concurrent shift ring: per iteration each rank posts `batch` irecvs from
// (rank-1)%size and `batch` isends to (rank+1)%size, then waitalls.
// All ranks transmit simultaneously (unlike the serialized token-passing
// ember.RingMotif), creating sustained intra-job link pressure.
// Run it as a non-primary job: it never finishes on its own (huge
// iterations) and gets cut off when the simulation's primary job ends.

#include <sst_config.h>
#include "embershiftring.h"

using namespace SST::Ember;

#define TAG 0x5261     // 'shift ring'
#define DATA_TYPE CHAR

EmberRingShiftGenerator::EmberRingShiftGenerator(SST::ComponentId_t id, Params& params) :
    EmberMessagePassingGenerator(id, params, "RingShift"),
    m_loopIndex(0),
    m_sendBuf(NULL),
    m_recvBuf(NULL)
{
    m_messageSize = (uint32_t) params.find("arg.messagesize", 8192);
    m_iterations  = (uint32_t) params.find("arg.iterations", 1);
    m_batch       = (uint32_t) params.find("arg.batch", 8);
    m_wait2start  = (uint64_t) params.find("arg.wait2start", 1);
    if ( m_batch < 1 ) m_batch = 1;
}

inline long mod_rs( long a, long b )
{
    return ((a % b) + b) % b;
}

bool EmberRingShiftGenerator::generate( std::queue<EmberEvent*>& evQ )
{
    // degenerate ring (should be filtered by the driver, but stay safe)
    if ( size() < 2 ) {
        return true;
    }

    if ( m_loopIndex == m_iterations ) {
        return true;
    }

    if ( 0 == m_loopIndex ) {
        if ( 0 == rank() ) {
            output("RingShift: size=%d msg=%" PRIu32 "B batch=%" PRIu32
                   " iterations=%" PRIu32 "\n",
                   size(), m_messageSize, m_batch, m_iterations);
        }
        m_sendBuf = memAlloc( m_messageSize );
        m_recvBuf = memAlloc( m_messageSize );
        m_reqs.resize( 2 * m_batch );
        enQ_compute( evQ, m_wait2start );
    }

    int to   = mod_rs( rank() + 1, size() );
    int from = mod_rs( (signed int) rank() - 1, size() );

    for ( uint32_t b = 0; b < m_batch; b++ ) {
        enQ_irecv( evQ, m_recvBuf, m_messageSize, DATA_TYPE, from, TAG,
                   GroupWorld, &m_reqs[2*b] );
        enQ_isend( evQ, m_sendBuf, m_messageSize, DATA_TYPE, to, TAG,
                   GroupWorld, &m_reqs[2*b+1] );
    }
    enQ_waitall( evQ, 2 * m_batch, &m_reqs[0], NULL );

    ++m_loopIndex;
    return false;
}
