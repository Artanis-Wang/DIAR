"""HPC512 placement & background-ring construction.

Pure module (no SST dependency) so it can be unit-tested offline and
imported by emberLoad_hpc512.py at run time.

Design:
- One FIXED sample S of |S|=512 physical nodes out of 1056, shared by
  ALL experiment cells (sample_seed fixed).
- linear placement: logical rank i -> i-th smallest nid in S.
- random placement: logical rank i -> shuffle(sorted(S), map_seed)[i].
  Same node set, only the logical->physical mapping differs.
- Background: leftover nodes (1056 - 512 = 544), bucketed per dragonfly
  group (group = nid // 32 for 33 groups x 8 routers x 4 hosts); each
  group with >= 2 leftover nodes forms one intra-group ring job.
"""

import random

NUM_NODES = 1056
NODES_PER_GROUP = 32   # 8 routers/group x 4 hosts/router (dragonflynew)

DEFAULT_SAMPLE_SEED = 20260726
DEFAULT_MAP_SEED = 13579


def sample_job0_nodes(num_nodes=NUM_NODES, job0_nodes=512,
                      sample_seed=DEFAULT_SAMPLE_SEED):
    """Fixed-seed sample of physical nodes for job0. Returns sorted list."""
    rng = random.Random(sample_seed)
    s = sorted(rng.sample(range(num_nodes), job0_nodes))
    return s


def map_ranks(s, placement="linear", map_seed=DEFAULT_MAP_SEED):
    """Return job0 nid list in RANK ORDER (index i == logical rank i).

    linear: rank i -> i-th smallest nid of S
    random: rank i -> fixed-seed shuffle of sorted(S)
    """
    nids = sorted(s)
    if placement == "linear":
        return nids
    if placement == "random":
        rng = random.Random(map_seed)
        shuffled = list(nids)
        rng.shuffle(shuffled)
        return shuffled
    raise ValueError("placement must be 'linear' or 'random', got %r" % placement)


def group_rings(s, num_nodes=NUM_NODES, nodes_per_group=NODES_PER_GROUP):
    """Bucket leftover (non-job0) nodes by dragonfly group.

    Returns (rings, skipped):
      rings:   {group_id: sorted [nids]} for groups with >= 2 leftover nodes
      skipped: {group_id: [nids]} for degenerate groups (< 2 nodes, no ring)
    """
    in_s = set(s)
    buckets = {}
    for n in range(num_nodes):
        if n not in in_s:
            buckets.setdefault(n // nodes_per_group, []).append(n)
    rings = {}
    skipped = {}
    for g, v in sorted(buckets.items()):
        if len(v) >= 2:
            rings[g] = sorted(v)
        else:
            skipped[g] = sorted(v)
    return rings, skipped


def summary(s, rings, skipped):
    ring_nodes = sum(len(v) for v in rings.values())
    skip_nodes = sum(len(v) for v in skipped.values())
    lines = [
        "HPC512 placement: |S|=%d  bg_ring_nodes=%d (in %d groups)  "
        "bg_silent_nodes=%d (in %d degenerate groups)" % (
            len(s), ring_nodes, len(rings), skip_nodes, len(skipped)),
        "ring sizes: min=%d max=%d" % (
            min(len(v) for v in rings.values()),
            max(len(v) for v in rings.values())) if rings else "no rings",
    ]
    return "\n".join(lines)
