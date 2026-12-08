#!/usr/bin/env python3
"""Run the paper's synthetic half-step points (optional).

The POINTS table below is the authoritative list of the paper's half-step
points; scripts/README.md points here. The uniform-grid runners reproduce the
paper's synthetic figures with only slight differences; running these points
is needed only for exact matching. Each point is a single-load run of fig6.py
or fig8.py. Use --list to print the table.
"""
import argparse
import concurrent.futures
import subprocess
import sys
from pathlib import Path

POINTS = [
    # figure, pattern, algorithm, load
    ('fig6', 'UR', 'PAR_PH', 0.9625), ('fig6', 'UR', 'UGAL_LE', 0.8625),
    ('fig6', 'UR', 'MIN', 0.9875), ('fig6', 'UR', 'OFAR', 0.9625),
    ('fig6', 'UR', 'RLM', 0.9875), ('fig6', 'UR', 'VAL', 0.5125),
    ('fig6', 'ADV', 'UGAL_LE', 0.3875), ('fig6', 'ADV', 'DGB', 0.4875),
    ('fig6', 'ADV', 'MIN', 0.0375), ('fig6', 'ADV', 'OFAR', 0.5125),
    ('fig6', 'PERM', 'PIAR', 0.6125), ('fig6', 'PERM', 'UGAL_LE', 0.4875),
    ('fig6', 'PERM', 'DGB', 0.5625), ('fig6', 'PERM', 'MIN', 0.2875),
    ('fig6', 'PERM', 'UGAL', 0.4625), ('fig6', 'PERM', 'VAL', 0.5125),
    ('fig6', 'UR_half', 'MIN', 0.5375), ('fig6', 'UR_half', 'RLM', 0.6375),
    ('fig6', 'UR_PERM', 'PAR_PH', 0.6375), ('fig6', 'UR_PERM', 'DGB', 0.6875),
    ('fig6', 'UR_PERM', 'MIN', 0.3875), ('fig6', 'UR_PERM', 'RLM', 0.6375),
    ('fig6', 'UR_PERM', 'VAL', 0.5125),
    ('fig6', 'UR_ADV', 'PAR_PH', 0.6125), ('fig6', 'UR_ADV', 'PIAR', 0.6375),
    ('fig6', 'UR_ADV', 'UGAL_LE', 0.5125), ('fig6', 'UR_ADV', 'MIN', 0.0625),
    ('fig6', 'UR_ADV', 'OFAR', 0.6125), ('fig6', 'UR_ADV', 'UGAL', 0.1875),
    ('fig8', 'UR', 'VAL', 0.5625), ('fig8', 'UR', 'OFAR', 0.9875),
    ('fig8', 'ADV', 'VAL', 0.5375), ('fig8', 'ADV', 'PIAR', 0.5375),
    ('fig8', 'ADV', 'DGB', 0.5125), ('fig8', 'ADV', 'DIAR', 0.5125),
    ('fig8', 'ADV', 'UGAL_LE', 0.3375), ('fig8', 'ADV', 'OFAR', 0.5375),
    ('fig8', 'ADV', 'RLM', 0.4625),
    ('fig8', 'UR_half', 'MIN', 0.5375), ('fig8', 'UR_half', 'VAL', 0.5125),
    ('fig8', 'UR_half', 'DGB', 0.9375), ('fig8', 'UR_half', 'DIAR', 0.9875),
    ('fig8', 'UR_half', 'OFAR', 0.5625), ('fig8', 'UR_half', 'RLM', 0.6375),
    ('fig8', 'PERM', 'MIN', 0.2625), ('fig8', 'PERM', 'PAR_PH', 0.4875),
    ('fig8', 'PERM', 'UGAL_LE', 0.4875), ('fig8', 'PERM', 'DGB', 0.5375),
    ('fig8', 'PERM', 'RLM', 0.5625),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build-dir', type=Path,
                    help='output of scripts/build.py --mode single')
    ap.add_argument('--output', type=Path,
                    help='new directory for the half-step runs')
    ap.add_argument('--figure', action='append', choices=['6', '8'],
                    help='restrict to Figure 6 or 8 (repeatable)')
    ap.add_argument('--patterns', help='comma-separated pattern filter')
    ap.add_argument('--algorithms', help='comma-separated algorithm filter')
    ap.add_argument('--timeout', type=int, default=86400,
                    help='per-point wall timeout seconds (default 86400)')
    ap.add_argument('--jobs', type=int, default=60,
                    help='concurrent point runs (default 60, max 60)')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--list', action='store_true',
                    help='print the half-step points and exit')
    a = ap.parse_args()
    if a.list:
        for figure, pattern, algorithm, load in POINTS:
            print(f'{figure:4s} {pattern:8s} {algorithm:6s} {load}')
        return
    if not a.build_dir or not a.output:
        ap.error('--build-dir and --output are required')
    if not 1 <= a.jobs <= 60:
        ap.error('--jobs must be between 1 and 60')
    here = Path(__file__).resolve().parent
    patterns = set((a.patterns or '').split(',')) - {''}
    algorithms = set((a.algorithms or '').split(',')) - {''}
    todo, skipped = [], 0
    for figure, pattern, algorithm, load in POINTS:
        if a.figure and figure[-1] not in a.figure:
            continue
        if patterns and pattern not in patterns:
            continue
        if algorithms and algorithm not in algorithms:
            continue
        out = a.output / figure / pattern / f'{algorithm}_{load}'
        if list(out.glob('*/curve.csv')):
            print('skip (already run):', out)
            skipped += 1
            continue
        cmd = [sys.executable, str(here / f'{figure}.py'),
               '--build-dir', str(a.build_dir), '--output', str(out),
               '--start', str(load), '--stop', str(load),
               '--algorithms', algorithm, '--patterns', pattern,
               '--jobs', '1', '--timeout', str(a.timeout)]
        todo.append((out, cmd))
    if a.dry_run:
        for out, cmd in todo:
            print(' '.join(cmd))
        print(f'dry run: {len(todo)} points, {skipped} skipped; no commands executed')
        return

    def run(out, cmd):
        out.mkdir(parents=True, exist_ok=True)
        return subprocess.run(cmd).returncode

    done = failed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
        futures = {pool.submit(run, out, cmd): (out, cmd) for out, cmd in todo}
        for fut in concurrent.futures.as_completed(futures):
            out, cmd = futures[fut]
            if fut.result() == 0:
                done += 1
                print('done:', out)
            else:
                failed += 1
                print('FAILED:', ' '.join(cmd))
    print(f'half-step points: {done} run, {skipped} skipped, {failed} failed')
    if failed:
        sys.exit(1)


if __name__ == '__main__':
    main()
