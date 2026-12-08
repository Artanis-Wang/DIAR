"""Fixed seeded complement split for E: local finite 128 KiB, wide persistent.

Formal: 1056 physical nodes, job0=512, local=272, wide=272.
Small: RESEARCH_SMALL=true selects 72/8 with 32+32 background.

Background-noise configuration (mixed-background runs, paper Figs. 10(c)-(d)
and 11): the 544 non-foreground nodes are split equally into two jobs.
The local job performs 8 pairwise all-to-all rounds (16 KiB with one
randomly chosen peer per round, 128 KiB per rank in total) and then idles;
the wide (global) job runs continuously until the foreground completes
(bg_local_iters=8, bg_wide_iters=10^9 in the runtime configs). Both
background jobs are identical across all evaluated algorithms.
"""
import json
import random

PRESETS = {"mixed_perm_w8": 8}


def split_background(foreground, num_nodes=1056, per_job=272,
                     split_seed=20260727, nodes_per_group=32):
    """Balanced seeded complement halves; local job avoids singleton groups."""
    fg = set(foreground)
    if (len(fg) != len(foreground) or not fg or min(fg) < 0
            or max(fg) >= num_nodes or nodes_per_group < 1
            or per_job < 2 or 2 * per_job > num_nodes - len(fg)):
        raise ValueError("invalid foreground/topology/background size")
    rng = random.Random(split_seed)
    buckets = {}
    for nid in range(num_nodes):
        if nid not in fg:
            buckets.setdefault(nid // nodes_per_group, []).append(nid)
    odd = [g for g, ns in buckets.items() if len(ns) % 2]
    rng.shuffle(odd)
    extra = set(odd[:len(odd) // 2])
    local, wide = {}, []
    for group, nids in sorted(buckets.items()):
        rng.shuffle(nids)
        cut = len(nids) // 2 + (group in extra)
        local[group] = nids[:cut]
        wide.extend(nids[cut:])
    if per_job == sum(map(len, local.values())):
        job1 = [n for ns in local.values() for n in ns]
    else:
        # Exact subset sum: each chosen physical bucket contributes >=2 ranks.
        choices = {0: []}
        order = list(local)
        rng.shuffle(order)
        for group in order:
            previous = list(choices.items())
            for total, selected in previous:
                for count in range(2, min(len(local[group]), per_job-total)+1):
                    choices.setdefault(total + count, selected + local[group][:count])
        if per_job not in choices:
            raise ValueError("background size cannot avoid singleton local buckets")
        job1 = choices[per_job]
    counts = {}
    for nid in job1:
        g = nid // nodes_per_group
        counts[g] = counts.get(g, 0) + 1
    if 1 in counts.values():
        raise ValueError("singleton local bucket: change sample/split or smoke size")
    rng.shuffle(wide)
    return sorted(job1), sorted(wide[:per_job])


def _positive(env, key, default):
    value = int(env.get(key, default))
    if value <= 0:
        raise ValueError(key + " must be positive")
    return value


def mixed_jobs(job0_nids, job0_motifs, mode, env, bg_iters,
               sample_seed, map_seed, num_nodes=1056,
               nodes_per_group=32, num_groups=33):
    """Return active background entries without altering the common split."""
    if mode not in PRESETS:
        raise ValueError("unknown mixed permutation preset")
    if min(num_nodes, nodes_per_group, num_groups) <= 0 or num_nodes != nodes_per_group * num_groups:
        raise ValueError("inconsistent physical topology geometry")
    from research_config import configuration
    config = configuration(env)
    scenario = config['research_scenario']
    if bg_iters != config['bg_iters']:
        raise ValueError('background iterations conflict with scenario')
    if (num_nodes, nodes_per_group, num_groups, len(job0_nids)) != (
            config['num_nodes'], config['nodes_per_group'], config['num_groups'],
            config['job0_nodes']):
        raise ValueError('background topology/foreground size conflicts with scenario')
    if (sample_seed, map_seed) != (config['sample_seed'], config['map_seed']):
        raise ValueError('foreground seeds conflict with scenario')
    per_job = (num_nodes - len(job0_nids)) // 2
    split_seed = 20260727
    job1, job2 = split_background(job0_nids, num_nodes, per_job, split_seed, nodes_per_group)
    params = dict(messagesize=8192, messages_per_round=2, window_rounds=8,
                  permhold=1, iterations=config['bg_iters'], wait2start=100)
    seeds = [1701, 2903]
    if seeds[0] == seeds[1] or any(s < 0 or s > 0xffffffff for s in seeds):
        raise ValueError("background seeds must be distinct unsigned 32-bit integers")
    stats = 'windowed_permutation'
    if not stats or any(c.isspace() for c in stats):
        raise ValueError("stats prefix must be nonempty without whitespace")
    jobs = [{"job_id": 0, "nids": job0_nids,
             "groups": [n // nodes_per_group for n in job0_nids], "primary": 1,
             "motifs": job0_motifs,
             "params": dict(token.split("=", 1) for token in job0_motifs[1].split()[1:]
                            if "=" in token),
             "seeds": {"sample": sample_seed, "map": map_seed}}]
    work = []
    for jid, nids, scope, seed in [(1, job1, "group_local", seeds[0]),
                                   (2, job2, "job_wide", seeds[1])]:
        params['iterations'] = config['bg_local_iters'] if jid == 1 else config['bg_wide_iters']
        groups = [n // nodes_per_group for n in nids]
        args = dict(params, scope=scope, seed=seed, job_id=jid,
                    stats_prefix=stats, groups=','.join(map(str, groups)))
        motif = "WindowedPermutation " + " ".join(f"{k}={v}" for k, v in args.items())
        motifs = ["Init", motif, "Fini"]
        work.append((jid, ','.join(map(str, nids)), 1, {"primary": 0}, motifs))
        jobs.append({"job_id": jid, "nids": nids, "groups": groups,
                     "primary": 0, "motifs": motifs, "params": args,
                     "seeds": {"permutation": seed}})
    used = {n for job in jobs for n in job['nids']}
    manifest = {"scenario": scenario, "schema_version": 1, "mode": mode, "num_nodes": num_nodes,
                "nodes_per_group": nodes_per_group, "num_groups": num_groups,
                "background_nodes_per_job": per_job,
                "split_seed": split_seed, "jobs": jobs,
                "silent_nids": sorted(set(range(num_nodes)) - used)}
    path = 'mixed_permutation_placement.json'
    with open(path, "w") as stream:
        json.dump(manifest, stream, indent=2, sort_keys=True)
        stream.write("\n")
    return work
