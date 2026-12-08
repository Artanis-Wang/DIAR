#!/usr/bin/env python3
# E ablation; research_config is authoritative for network and backgrounds.
# nobg_config retains the unchanged shared six-motif foreground arguments.
# Formal FFT: 128^3 / npRow32; small FFT: 16^3 / npRow4.

import sys, os, random, copy
import sst
from loadInfo import *
from loadFileParse import *
from EmberEP import *

# hpc512_placement.py sits next to this file (works from any rundir copy
# as long as both files are copied together, or dir is on PYTHONPATH)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hpc512_placement import sample_job0_nodes, map_ranks, group_rings, summary as _placement_summary

# ===================================================================
#  EXPERIMENT CONFIGURATION — edit this section
# ===================================================================

# --- BookSim network ---  // 195.3125MHz
booksim_clock    = "200Mhz"    # = link_bw / flit_size = 25GB/s / 128B → 1周期=1 flit
topology         = "dragonflynew"   # dragonflynew|mesh|torus|fattree|fly|cmesh|flatfly|qtree|tree4
topo_k           = 4                # hosts/router for dragonflynew
hosts_per_router = 4
routers_per_group = 8
num_groups       = 33
nodes_per_group  = hosts_per_router * routers_per_group
topo_n           = 1                # n param (dimensions)
routing_function = "valn"           # Dragonfly: min|ugal_ideal|valn|par_inflight_avg|ugal_inflight_avg|diar
                                    # Mesh: dor
num_vcs          = 4                # Virtual channels
vc_buf_size      = 32               # VC buffer size (flits)
global_vc_buf    = 256              # Global VC buffer
wait_tail_credit = 0                # Wait for tail credit
internal_speedup = 2.0              # Crossbar speedup
alloc_iters      = 4                # Allocator iterations
vc_allocator     = "islip"          # VC allocator: islip|separable_input_first|pim|loa|maxsize|selalloc|wavefront
sw_allocator     = "islip"          # Switch allocator
credit_delay     = 0                # Credit delay
routing_delay    = 1                # Routing delay
vc_alloc_delay   = 1                # VC alloc delay
sw_alloc_delay   = 1                # Switch alloc delay
diar_th          = 30                # DIAR threshold (5-60)

# --- Traffic ---
num_nodes        = 1056             # Physical topology never shrinks for smoke
job0_nodes       = 512             # Fixed sample S; env may select small smoke
from research_config import configuration
_research = configuration(os.environ)
globals().update(_research)
assert topo_k == hosts_per_router and topo_n == 1
assert routers_per_group == 2 * topo_k
assert num_groups == routers_per_group * topo_k + 1
assert num_nodes == nodes_per_group * num_groups
job1_nodes       = 0                # (unused in HPC512; background = per-group rings)
random_placement = False            # False: linear map on S / True: shuffled map on S

# --- HPC512 placement & background knobs ---
sample_seed  = int(os.environ.get("BOOKSIM_SAMPLE_SEED", "20260726"))  # fixes S
map_seed     = int(os.environ.get("BOOKSIM_MAP_SEED",    "13579"))     # fixes random mapping
bg_mode      = os.environ.get("BOOKSIM_BG", "null").lower()            # null | ring | ur
bg_msgsize   = int(os.environ.get("BOOKSIM_BG_MSGSIZE", "8192"))   # bytes, keep <= 12000 (eager)
bg_batch     = int(os.environ.get("BOOKSIM_BG_BATCH",   "8"))      # ring: concurrent pairs per iter
bg_iters     = int(os.environ.get("BOOKSIM_BG_ITERS",   "1000000000"))  # ring: effectively infinite
# ur mode: finite burst, total volume per bg rank (author decision: 200KB)
bg_ur_total_kb = int(os.environ.get("BOOKSIM_BG_UR_TOTAL_KB", "200"))
# gur mode (author-approved): per-GROUP intra-group UR, persistent.
# One Random-motif job per group over that group's leftover nodes -> uniform
# pressure on all 56 intra-group local link pairs, ZERO global bandwidth use.
# Targets the paper's local-congestion (100/001/101) scenarios for DIAR.
assert bg_mode in ("null", "ring", "ur", "gur", "mixed_perm_w1", "mixed_perm_w8"), (
    f"BOOKSIM_BG must be null|ring|ur|gur|mixed_perm_w1|mixed_perm_w8, got {bg_mode}")

# --- Override from environment (for batch benchmarking) ---
if os.environ.get("BOOKSIM_ROUTING"):
    routing_function = os.environ["BOOKSIM_ROUTING"]
if os.environ.get("BOOKSIM_RANDOM"):
    random_placement = os.environ["BOOKSIM_RANDOM"].lower() in ("1", "true", "yes")
# (motif/traffic env override moved after defaults below)

# ===================================================================
#  Motif auto-configuration — edit motif_name + job0_nodes, args are auto-generated
#  Pattern: dragonfly-motif.sh conventions
#  traffic "small" ~4-30KB/rank, "full" ~200KB/rank
#  All params verified against Ember source (ember/mpi/motifs/*.h/cc)
# ===================================================================

# All six study motifs use the same formal foreground parameters as noBG.
# Mid traffic is the formal default; selecting a motif does not launch a run.
motif_name       = "Allreduce"      # Allreduce(Cosmoflow)|FFT3D|StencilNd|Stencil5d|Halo3D|Lulesh|LQCD|Random|Null
# (HPC512: background is controlled by BOOKSIM_BG=null|ring, not bg_motif_name)

# --- Override motif/node/traffic from environment (must be after defaults) ---
if os.environ.get("BOOKSIM_MOTIF"):
    motif_name = os.environ["BOOKSIM_MOTIF"]
if os.environ.get("BOOKSIM_JOB0_NODES"):
    job0_nodes = int(os.environ["BOOKSIM_JOB0_NODES"])
if os.environ.get("BOOKSIM_DIAR_TH"):
    diar_th = int(os.environ["BOOKSIM_DIAR_TH"])
if os.environ.get("BOOKSIM_NUM_VCS"):
    num_vcs = int(os.environ["BOOKSIM_NUM_VCS"])  # e.g. PAR_W2L_avg_offset needs 5
assert 0 < job0_nodes <= num_nodes, "job0 must fit the physical topology"
_traffic = os.environ.get("BOOKSIM_TRAFFIC", "mid")  # Matches the six-motif noBG foreground
assert _traffic in ("small", "mid", "full"), f"BOOKSIM_TRAFFIC must be small|mid|full, got {_traffic}"

# Fixed foreground, seeds and background policy supersede legacy overrides.
globals().update(_research)
_traffic = 'mid'

# --- Helper: factor node count into 2D/3D PE grids ---
def _factor_2d(n):
    for i in range(int(n**0.5), 0, -1):
        if n % i == 0:
            return (n//i, i)
    return (n, 1)

def _factor_3d(n):
    best, best_var = None, float('inf')
    for i in range(1, n+1):
        if n % i: continue
        ni = n // i
        for j in range(1, ni+1):
            if ni % j: continue
            k = ni // j
            if i*j*k != n: continue
            m = (i+j+k)/3.0
            v = (i*i+j*j+k*k)/3.0 - m*m
            if v < best_var:
                best_var, best = v, (i, j, k)
    return best

def _factor_5d(n):
    """Decompose n into 5 dimension factors, distributing prime factors evenly."""
    factors = []
    x = n
    d = 2
    while x > 1 and d*d <= x:
        while x % d == 0:
            factors.append(d)
            x //= d
        d += 1 if d == 2 else 2
    if x > 1:
        factors.append(x)
    result = [1, 1, 1, 1, 1]
    for i, f in enumerate(sorted(factors, reverse=True)):
        result[i % 5] *= f
    return result

def _gridsize_from_nodes(n):
    """Decompose n into dimension factors, preferring 3D if balanced."""
    s3d = _factor_3d(n)
    if s3d:
        return [s3d[0], s3d[1], s3d[2]]
    factors = []
    x = n
    d = 2
    while x > 1 and d*d <= x:
        while x % d == 0:
            factors.append(d)
            x //= d
        d += 1 if d == 2 else 2
    if x > 1:
        factors.append(x)
    return factors

# --- Auto-generate motif_args from motif_name + job0_nodes ---
_w2s  = "wait2start=100"
_s2d  = _factor_2d(job0_nodes)
_s3d  = _factor_3d(job0_nodes)

_m = motif_name.lower()
if _m == "allreduce":
    # Cosmoflow: count x 8B per msg, binary tree ~2 sends/rank
    _count = {"small": 512, "mid": 6250, "full": 12500}[_traffic]
    motif_args = _research['motif_args']

elif _m == "fft3d":
    # 160^3 at 512 ranks targets near-constant per-rank volume.
    # Ember's divisibility asserts are disabled; do not claim enforcement.
    _npRow = max(_s2d)
    _n = 32 if _traffic == "small" else 160
    motif_args = f"nx={_n} ny={_n} nz={_n} npRow={_npRow} iterations=1 {_w2s}"

elif _m == "stencilnd":
    # assert(product(gridsize)==size()), doreduce defaults 1 -> set 0
    # traffic = 2 x dim x fields_per_cell x 8B; target ~4KB send
    _gs = _gridsize_from_nodes(job0_nodes)
    _ndim = len(_gs)
    _fpc  = max(1, 4096 // (2 * _ndim * 8))  # fields_per_cell for ~4KB
    _gs_str = "[" + ",".join(str(d) for d in _gs) + "]"
    motif_args = f"gridsize={_gs_str} fields_per_cell={_fpc} datatype_width=8 computetime=0 doreduce=0 iterations=1 {_w2s}"

elif _m == "stencil5d":
    # 5D stencil: 2×5=10 sends/recvs per rank per iter (interior nodes)
    # each msg = fields_per_cell × 8B; fpc controls traffic volume
    _gs5 = _factor_5d(job0_nodes)
    _gs_str = "[" + ",".join(str(d) for d in _gs5) + "]"
    # Formal 4^5 grid: 1550 fields x 8B/message (12,400B).
    _fpc = {"small": 205, "mid": 1550, "full": 2560}[_traffic]
    _fpc = int(os.environ.get("BOOKSIM_S5D_FPC", _fpc))
    motif_args = f"gridsize={_gs_str} fields_per_cell={_fpc} datatype_width=8 computetime=0 doreduce=0 iterations=1 {_w2s}"

elif _m == "halo3d":
    # 3D halo: pex=pey=pez=0 (auto→9×9×9=729), local nx=ny=nz=s
    # Traffic = 6 × fpc × 8 × s² per interior rank
    if _traffic == "small":
        _nx, _fpc_h = 10, 1    # ~4.7KB/rank
    else:
        _nx, _fpc_h = 64, 1    # ~192KB/rank
    motif_args = f"nx={_nx} ny={_nx} nz={_nx} pex=0 pey=0 pez=0 fields_per_cell={_fpc_h} datatype_width=8 doreduce=0 computetime=0 copytime=0 iterations=1 {_w2s}"

elif _m == "lulesh":
    # assert(pex*pey*pez==size() AND pep*peq==size())
    # nn3d26: 74814*msgscale B/neighbor, sweep3d: 745736*msgscale/kba B/neighbor
    if _s3d is None:
        raise ValueError(f"Lulesh requires 3D PE grid: job0_nodes={job0_nodes} has no 3-factor decomposition")
    _s2d_b = _factor_2d(job0_nodes)
    _ms = {"small": 0.002, "mid": 0.021, "full": 0.042}[_traffic]   # ~6KB / ~101KB / ~202KB
    motif_args = f"pex={_s3d[0]} pey={_s3d[1]} pez={_s3d[2]} pep={_s2d_b[0]} peq={_s2d_b[1]} kba=1 msgscale={_ms} dobcast=1 doreduce=1 do3dnn26=1 do3dsweep=1 iterations=1 compute=0 {_w2s}"

elif _m == "naslu":
    # assert(pex*pey==size()), assert(nz % nzblock == 0)
    # traffic = 4 x nz x (nx+ny) bytes (CHAR type); target ~4KB small / ~200KB full
    if _traffic == "small":
        _nz = 8; _nzb = 4; _nx = _ny = 8   # ~4KB
    elif _traffic == "mid":
        _nz = 32; _nzb = 8; _nx = _ny = 400  # 4x32x800=102.4KB
    else:
        _nz = 32; _nzb = 8; _nx = _ny = 800  # 4x32x1600=204.8KB
    motif_args = f"nx={_nx} ny={_ny} nz={_nz} nzblock={_nzb} pex={_s2d[0]} pey={_s2d[1]} computetime=1 iterations=1 {_w2s}"

elif _m == "lqcd":
    # 4D lattice; sizeof_su3vector=48B; traffic = 288 * sum(surface_volumes)
    # 729 nodes = 9*9*9*1 processor grid
    if _traffic == "small":
        _lx, _ly, _lz, _lt = 18, 18, 18, 9   # ~33KB/rank
    elif _traffic == "mid":
        _lx, _ly, _lz, _lt = 48, 48, 48, 8   # ~85KB/rank (48%8==0 for 2^9 grids)
    else:
        _lx, _ly, _lz, _lt = 72, 72, 72, 8   # ~192KB/rank
    motif_args = f"nx={_lx} ny={_ly} nz={_lz} nt={_lt} computetime=1 iterations=1 {_w2s}"

elif _m == "random":
    # messagesize in DOUBLE; traffic = messagesize x 8B x subiterations
    motif_args = f"messagesize=512 iterations=1 subiterations=1 compute=0 waitunblock=1 report_step=1000 {_w2s}"

elif _m == "null" or _m == "":
    motif_args = ""

else:
    raise ValueError(f"Unknown motif: {motif_name}. Supported: Allreduce(Cosmoflow)|FFT3D|StencilNd|Stencil5d|Halo3D|Lulesh|NASLU|LQCD|Random|Null")

# --- HPC512 background modes (all bg jobs are primary=0 -> never delay sim end) ---
# null: leftover nodes get the default Null endpoint (silent).
# ring: each group's leftover nodes form one intra-group concurrent-shift ring
#       (persistent, ember.RingShiftMotif) -- code retained per author request.
# ur:   ONE global job over all leftover nodes running ember.RandomMotif
#       (per-iteration random permutation = global UR), FINITE burst totalling
#       bg_ur_total_kb per rank, paced by waitall each iteration.
bg_motif_args = (f"messagesize={bg_msgsize} iterations={bg_iters} "
                 f"batch={bg_batch} {_w2s}")
_bg_ur_msg_doubles = max(1, bg_msgsize // 8)              # Random msgsize is in DOUBLEs
_bg_ur_iters = max(1, (bg_ur_total_kb * 512) // (_bg_ur_msg_doubles * 8))
bg_ur_args = (f"messagesize={_bg_ur_msg_doubles} iterations={_bg_ur_iters} "
              f"subiterations=1 compute=0 waitunblock=1 report_step=1000000 {_w2s}")
# gur: persistent intra-group UR — huge iterations (cut off by primary-exit at
# job0 completion), subiterations = concurrency knob (bg_batch).
# permhold: keep the SAME permutation for N rounds -> persistent non-uniform
# hotspot (author's design; replaces the 1MB-message variant that
# OOM'd: memory ~ in-flight bytes, so hold the perm instead of growing msgs).
bg_permhold = int(os.environ.get("BOOKSIM_BG_PERMHOLD", "32"))
bg_gur_args = (f"messagesize={_bg_ur_msg_doubles} iterations={bg_iters} "
               f"subiterations={bg_batch} permhold={bg_permhold} "
               f"compute=0 waitunblock=1 report_step=100000000 {_w2s}")


# --- SST NIC / Link ---
link_bw          = "25GB/s"
packet_size      = "128B"
flit_size        = "128B"           # BookSim 1 flit = 128B
# Reapply the scenario after legacy NIC defaults; byte link rate never changes.
globals().update(_research)

# --- Simulation control ---
stop_at          = "200us"          # Simulation stop time
heartbeat_period = "6ms"            # Heartbeat interval

# ===================================================================
#  END OF CONFIGURATION — code below auto-generates the experiment
# ===================================================================

def auto_generate_load():
    """Fixed foreground sample/mapping and scenario-selected background halves."""
    placement = "random" if random_placement else "linear"
    print("=" * 60)
    print("  BookSim2 + Ember Experiment Driver  [HPC512]")
    print("=" * 60)
    print(f"  topology       = {topology} (k={topo_k}, n={topo_n})")
    print(f"  routing        = {routing_function} (diar_th={diar_th})")
    print(f"  booksim_clock  = {booksim_clock}")
    print(f"  VCs            = {num_vcs} (buf={vc_buf_size})")
    print(f"  nodes          = {num_nodes} (sim ends when job0 completes)")
    print(f"  placement      = {placement} (sample_seed={sample_seed}, map_seed={map_seed})")
    _bg_desc = ""
    if bg_mode == "ring":
        _bg_desc = f" (RingShift {bg_msgsize}B x batch={bg_batch}, persistent, primary=0)"
    elif bg_mode == "ur":
        _bg_desc = (f" (global UR burst: {bg_msgsize}B x {_bg_ur_iters} iters "
                    f"= {bg_ur_total_kb}KB/rank, primary=0)")
    print(f"  background     = {bg_mode}{_bg_desc}")
    print(f"  scenario       = {research_scenario}; active backgrounds={background_jobs}; local_rounds={bg_local_iters}; wide_rounds={bg_wide_iters}")
    print(f"  Job 0: {motif_name} {motif_args} ({job0_nodes} nodes)")
    print("=" * 60)

    # --- Job 0: fixed sample S, rank order = list order ---
    S = sample_job0_nodes(num_nodes, job0_nodes, sample_seed)
    job0_nids = map_ranks(S, placement, map_seed)

    # diar_cnt job0-only bucket: dump job0 physical node set for booksim
    # (TrafficManager reads $BOOKSIM_JOB0_NODESET; same process, set before
    #  SST constructs components)
    _ns_path = os.path.abspath("job0_nodeset.txt")
    with open(_ns_path, "w") as _nf:
        _nf.write("\n".join(str(n) for n in sorted(job0_nids)) + "\n")
    os.environ["BOOKSIM_JOB0_NODESET"] = _ns_path
    print(f"  diar_cnt job0 nodeset -> {_ns_path} ({len(job0_nids)} nodes)")

    workList = []
    from foreground_policy import scientific_command
    j0_motifs = ['Init', scientific_command(motif_name, motif_args, os.environ), 'Fini']
    workList.append((0, ','.join(str(n) for n in job0_nids), 1, {'primary': 1}, j0_motifs))

    # --- Background jobs ---
    if bg_mode == "ring":
        # one intra-group ring job per group (persistent shift ring)
        rings, skipped = group_rings(S, num_nodes, nodes_per_group)
        print(_placement_summary(S, rings, skipped))
        for g, nids in rings.items():
            bg_motifs = ['Init', f'RingShift {bg_motif_args}'.strip(), 'Fini']
            # params {'primary': 0} -> all motifs of this job get motifN.primary=0
            workList.append((1 + g, ','.join(str(n) for n in nids), 1,
                             {'primary': 0}, bg_motifs))
    elif bg_mode == "ur":
        # one global UR job over ALL leftover nodes, finite 200KB/rank burst
        in_s = set(S)
        leftover = [n for n in range(num_nodes) if n not in in_s]
        bg_motifs = ['Init', f'Random {bg_ur_args}'.strip(), 'Fini']
        workList.append((1, ','.join(str(n) for n in leftover), 1,
                         {'primary': 0}, bg_motifs))
        print(f"  (bg=ur: {len(leftover)} leftover nodes, one global Random job)")
    elif bg_mode == "gur":
        # per-group intra-group UR: one persistent Random job per group's
        # leftover nodes -> local-link-only congestion, zero global bandwidth
        groups, skipped = group_rings(S, num_nodes, nodes_per_group)  # same >=2-node bucketing
        print(_placement_summary(S, groups, skipped))
        for g, nids in groups.items():
            bg_motifs = ['Init', f'Random {bg_gur_args}'.strip(), 'Fini']
            workList.append((1 + g, ','.join(str(n) for n in nids), 1,
                             {'primary': 0}, bg_motifs))
        print(f"  (bg=gur: {len(groups)} intra-group UR jobs, persistent, primary=0)")
    elif bg_mode in ("mixed_perm_w1", "mixed_perm_w8"):
        from mixed_permutation import mixed_jobs
        workList.extend(mixed_jobs(job0_nids, j0_motifs, bg_mode, os.environ,
                                   bg_iters, sample_seed, map_seed, num_nodes,
                                   nodes_per_group=nodes_per_group, num_groups=num_groups))
    else:
        print(f"  (bg=null: {num_nodes - len(S)} leftover nodes stay silent)")

    expected_ids = {'N': [0], 'E': [0, 1, 2]}
    if [job[0] for job in workList] != expected_ids[research_scenario]:
        raise ValueError('active workload IDs conflict with E scenario')
    return workList

def parse_motif_string(motif_str):
    """Parse a motif string like 'Allreduce count=100 iter=1' into EmberEP dict."""
    motifs = {}
    motif_count = len(motif_str)
    motifs['motif_count'] = motif_count
    for i, m in enumerate(motif_str):
        cmd = m.strip().split()
        if not cmd:
            continue
        name = cmd[0]
        # Stencil5d uses StencilNdMotif (handles arbitrary dims via gridsize)
        if name.lower() == "stencil5d":
            name = "StencilNd"
        key = f'motif{i}.name'
        if name.startswith('<'):
            motifs[key] = name
        else:
            motifs[key] = f'ember.{name}Motif'
        for arg in cmd[1:]:
            if '=' in arg:
                k, v = arg.split('=', 1)
                motifs[f'motif{i}.arg.{k}'] = v
        motifs[f'motif{i}.printStats'] = 0
        motifs[f'motif{i}.spyplotmode'] = 0
    return motifs

# ===================================================================
# Build the experiment
# ===================================================================

workList = auto_generate_load()

# NIC params (BookSimBridge replaces merlin.linkcontrol)
nicParams = {
    "module":                "booksim2.booksimbridge",
    "packetSize":            packet_size,
    "link_bw":               link_bw,
    "input_buf_size":        "15360B",
    "output_buf_size":       "15360B",
    "io_level":              2,      # Per-packet CSV logging (2 = full)
    "io_thld":               10000000,  # Buffer 10MB before flush to disk
    "useSimpleMemoryModel":  0,
    "detailedCompute.name":  "thornhill.SingleThread",
    "simpleMemoryModel.verboseLevel": 0,
}

# Ember + Hermes params
emberParams = {
    "os.module":          "firefly.hades",
    "os.name":            "hermesParams",
    "api.0.module":       "firefly.hadesMP",
    "api.1.module":       "firefly.hadesSHMEM",
    "api.2.module":       "firefly.hadesMisc",
    "verbose":            0,
    "verboseMask":        1,
    "rankmapper":         "ember.LinearMap",
    # Hermes params (accessed via driverParams in EmberEP)
    "hermesParams.detailedCompute.name":           "thornhill.SingleThread",
    "hermesParams.memoryHeapLink.name":            "thornhill.MemoryHeapLink",
    "hermesParams.nicModule":                      "firefly.VirtNic",
    "hermesParams.functionSM.defaultEnterLatency":  30000,
    "hermesParams.functionSM.defaultReturnLatency": 30000,
    "hermesParams.ctrlMsg.shortMsgLength":          12000,
    "hermesParams.ctrlMsg.matchDelay_ns":           15,
    "hermesParams.ctrlMsg.txSetupMod":              "firefly.LatencyMod",
    "hermesParams.ctrlMsg.rxSetupMod":              "firefly.LatencyMod",
    "hermesParams.ctrlMsg.txMemcpyMod":             "firefly.LatencyMod",
    "hermesParams.ctrlMsg.rxMemcpyMod":             "firefly.LatencyMod",
    "hermesParams.ctrlMsg.sendAckDelay_ns":         0,
    "hermesParams.ctrlMsg.regRegionBaseDelay_ns":   300,
    "hermesParams.loadMap.0.start":                 0,
    "hermesParams.loadMap.0.len":                   2,
}

# SST Merlin compat params (needed by EmberEP)
sst.merlin._params = {
    "link_lat_host":   "10ns",
    "link_lat_local":  "30ns",
    "link_lat_global": "300ns",
    "io_level":         2,           # Per-packet CSV logging
    "io_thld":          10000000,    # Buffer 10MB before flush
    "flit_size":        flit_size,
    "num_vns":          1,
}

# ===================================================================
# Create endpoints
# ===================================================================
nicsPerNode = 1
loadInfo = LoadInfo(num_nodes, nicsPerNode, nicParams, emberParams)
statNodeList = []

print(f"\n[Building {num_nodes} endpoints with BookSimBridge...]")

for jobid, nidlist, numCores, params, motifs_raw in workList:
    if len(motifs_raw) == 1 and motifs_raw[0].strip() == 'Null':
        print(f"  Job {jobid}: Null background ({len(nidlist.split(','))} nodes)")
        continue

    motifs = parse_motif_string(motifs_raw)
    # Explicit primary identity on Init, scientific/background motif, and Fini.
    # Only job0 keeps simulation alive; background jobs never delay its exit.
    for _i in range(len(motifs_raw)):
        motifs[f'motif{_i}.primary'] = params.get('primary', 1)
    job_n = len(nidlist.split(','))
    ep = EmberEP(jobid, copy.deepcopy(emberParams), nicParams, motifs,
                 nicsPerNode, 1, 1, statNodeList,
                 loadInfo.globalToLocalNidMap, job_n, [], None)
    ep.prepParams()
    loadInfo.setEndpoint(nidlist, ep)
    _tag = " [bg, primary=0]" if params.get('primary', 1) == 0 else ""
    print(f"  Job {jobid}: {motifs_raw[1]} ({job_n} nodes){_tag}")

# ===================================================================
# Build topology and connect to BookSim2
# ===================================================================
from booksimPlatform import BookSimTopology

topo = BookSimTopology()
topo.booksim_clock    = booksim_clock
topo.routing_function = routing_function
topo.num_vcs          = num_vcs
topo.vc_buf_size      = vc_buf_size
topo.global_vc_buf    = global_vc_buf
topo.wait_tail_credit = wait_tail_credit
topo.topo_k           = topo_k
topo.topo_n           = topo_n
topo.topology_name    = topology
topo.internal_speedup = internal_speedup
topo.alloc_iters      = alloc_iters
topo.vc_allocator     = vc_allocator
topo.sw_allocator     = sw_allocator
topo.credit_delay     = credit_delay
topo.routing_delay    = routing_delay
topo.vc_alloc_delay   = vc_alloc_delay
topo.sw_alloc_delay   = sw_alloc_delay
topo.link_bw          = link_bw
topo.packet_size      = packet_size
topo.flit_size        = flit_size
topo.num_motif_nodes  = num_nodes
topo.hosts_per_router = hosts_per_router
topo.routers_per_group = routers_per_group
topo.num_groups       = num_groups
topo.intergroup_links = 1
topo.df_a, topo.df_g, topo.df_p = routers_per_group, num_groups, hosts_per_router
topo.diar_th          = diar_th
for key in ('force_flitsize', 'st_final_delay', 'st_prepare_delay',
            'speculative', 'local_latency', 'global_latency'):
    if key in _research:
        setattr(topo, key, _research[key])

topo.prepParams()
topo.setEndPointFunc(loadInfo.setNode)
topo.build()

# ===================================================================
# Statistics — output to experiment directory
# ===================================================================
_exp_dir = f"booksim_{motif_name}_{job0_nodes}nodes"
os.makedirs(_exp_dir, exist_ok=True)
sst.setStatisticLoadLevel(9)
sst.setStatisticOutput("sst.statOutputCSV", {
    "filepath": f"{_exp_dir}/stats.csv",
    "separator": ", "
})
sst.enableAllStatisticsForAllComponents()

print("\n[Experiment ready. Simulation ends when job0 completes (primary-component exit).]")
print(f"[Output directory: {_exp_dir}/]")
print("=" * 60)
