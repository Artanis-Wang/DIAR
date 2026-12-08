# Porting notes

Standalone and SST source trees are maintained separately. We also retain
separate BookSim branches derived from the DGB and PIAR implementations to
preserve their respective routing, VC-allocation, and congestion-feedback
mechanisms, while aligning the common topology, timing, per-VC buffer, and
workload parameters.

## Upstream sources

- [DGB](https://github.com/hanskasan/booksim2/tree/sst-macro): base for `booksim-main` and `sst-main`.
- [PIAR](https://github.com/zhwang1224/PIAR_CLUSTER-2025): base for `booksim-piar` and `sst-piar`, including UGAL-LE and PAR_PH.
- [FOGSim](https://github.com/fuentesp/fogsim): release snapshot `5b61295565d2aceedf311005e2d468dd35bdb0ad`, repaired with reference to the 2014 initial implementation (`b934297`) before BookSim adaptation. The inspected release hit OFAR escape/ring and RLM candidate-pointer assertions in tested configurations; we did not use it as an unmodified working baseline.

## Reproduction

Overall, our ports of DGB and PIAR broadly reproduce the performance
reported in their papers in our aligned setup; in some settings they
perform even better - for example, our DGB port achieves a higher
saturation throughput under the UR_half traffic pattern than the original
paper reports. OFAR and RLM are repaired BookSim adaptations rather than
event-equivalent native FOGSim runs (see "Main changes").

## Main changes

- **DGB:** retain the upstream routing function; select piggybacked feedback and learning/exploration rates of 0.1. Repair packet head/tail linkage and, in native-pipeline BookSim, learning-feedback ownership for multi-flit packets. 
- **PIAR:** retain the inspected native PIAR/PAR/UGAL-LE routing and VC-allocation functions. Size VC history storage by configured VC count; adapt native BookSim windows to link latency and collect multi-flit hop statistics from the head.
- **Shared baselines:** the DGB and PIAR repositories both implement MIN, VAL, UGAL and PAR_PH. For PAR_PH we use the five-VC version from the PIAR repository rather than the four-VC version from the DGB repository, since PAR's longest path needs five VCs (Sec. III of the paper); for the other shared baselines we use the DGB version.
- **OFAR/RLM:** adapt routing to BookSim's queues, credits and VCs. OFAR uses six VCs without an escape subnetwork; RLM uses three VCs and the FOGSim strict predicate in the standalone formal profile. Thresholds are OFAR90/RLM45. These are adaptations, not event-equivalent native FOGSim runs.
- **Experiments:** add DIAR, traffic patterns, timing profiles and CSV export.

- Preserve upstream notices; FOGSim code is GPL-2.0-or-later.
