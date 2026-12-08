"""Static path-collision classification for Figure 5.

Counts per-flow collision types over random permutations, using the
reference implementation vendored in staticPerm.py. A fast equivalent
is validated against staticPerm.allPaths before any full generation.
Run with --full to regenerate collision_boundary_{epochs.jsonl,summary.json,counts.csv}.
"""
import csv, json, sys, time
from pathlib import Path
import staticPerm

HERE = Path(__file__).resolve().parent
SCALES = ((4, 0), (6, 5256), (8, 16512), (10, 40200))
EPOCHS = 100


def permutation(n, seed):
    staticPerm.random.seed(seed)
    bit = [i & -i for i in range(n + 1)]
    dest = [-1] * n
    for i in range(n):
        k, pos, step = staticPerm.random.randint(0, n - 1 - i) + 1, 0, 1 << (n.bit_length() - 1)
        while step:
            nxt = pos + step
            if nxt <= n and bit[nxt] < k: pos, k = nxt, k - bit[nxt]
            step >>= 1
        dest[pos] = i
        pos += 1
        while pos <= n: bit[pos] -= 1; pos += pos & -pos
    return dest


def classify(p, ports, seed):
    """Fast per-flow collision-type counts; same classification as staticPerm.allPaths."""
    n, width, boundary = len(ports) * p, 4 * p - 1, 3 * p - 1
    dest = permutation(n, seed)
    assert sorted(dest) == list(range(n))
    paths, occupancy = [], [0] * (len(ports) * width)
    for src, dst in enumerate(dest):
        router, target, path = src // p, dst // p, []
        while router != target:
            port = staticPerm.dragonfly_port(router, src, dst, 2 * p, p)
            channel = router * width + port
            path.append((port, channel)); occupancy[channel] += 1
            router = ports[router][port]
        assert len(path) <= 3
        paths.append(path)
    bins = [0] * 8
    for path in paths:
        kind = 0
        for hop, (port, channel) in enumerate(path):
            if occupancy[channel] <= 1: continue
            if port < boundary: kind += 4 if hop == 0 else 1
            else: kind += 2
        bins[kind] += 1
    assert sum(bins) == n
    return bins


def main():
    start = time.perf_counter()
    for seed in (0, 100000, 200000):
        ports = staticPerm.getPortToRouter(4)
        assert classify(4, ports, seed) == staticPerm.allPaths(4, ports, seed)
        print('VALIDATED', 4, seed, flush=True)
    print('VALIDATION_SECONDS', time.perf_counter() - start, flush=True)
    if '--full' not in sys.argv:
        return
    summaries = []
    with (HERE / 'collision_boundary_epochs.jsonl').open('w') as evidence:
        for p, initial in SCALES:
            t0 = time.perf_counter()
            ports = staticPerm.getPortToRouter(p)
            n = len(ports) * p
            total = [0] * 8
            for epoch in range(EPOCHS):
                seed = initial + epoch * 100000
                bins = classify(p, ports, seed)
                evidence.write(json.dumps(dict(p=p, epoch=epoch, seed=seed, counts=bins)) + '\n')
                for j, value in enumerate(bins): total[j] += value
            assert sum(total) == n * EPOCHS
            percent = [value / n for value in total]
            summaries.append(dict(p=p, n=n, initial_seed=initial, epochs=EPOCHS,
                                  seconds=time.perf_counter() - t0, counts=total, percent=percent))
            print('SUMMARY', json.dumps(summaries[-1]), flush=True)
    (HERE / 'collision_boundary_summary.json').write_text(json.dumps(summaries, indent=2) + '\n')
    with (HERE / 'collision_boundary_counts.csv').open('w') as output:
        writer = csv.writer(output)
        writer.writerow(['p', 'N', 'initial_seed', 'epochs', 'type', 'count', 'percent'])
        for s in summaries:
            for kind, (count, pct) in enumerate(zip(s['counts'], s['percent'])):
                writer.writerow([s['p'], s['n'], s['initial_seed'], EPOCHS, f'{kind:03b}', count, pct])
    print('TOTAL_SECONDS', time.perf_counter() - start, flush=True)


if __name__ == '__main__':
    main()
