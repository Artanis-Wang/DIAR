"""CLI orchestration; an export is never represented as a new execution."""
import argparse
import itertools
import json
import sys
import signal
from contextlib import contextmanager
from threading import Event
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from .runtime import load_runtime, run_case

ALGORITHMS = ('MIN', 'VAL', 'UGAL', 'UGAL_LE', 'PAR_PH', 'OFAR', 'RLM', 'DGB', 'PIAR', 'DIAR')
MOTIFS = ('Allreduce', 'FFT3D', 'Stencil5d', 'Lulesh', 'LQCD', 'NASLU')
PLACEMENTS, BACKGROUNDS = ('linear', 'random'), ('N', 'E')

def selection(value, allowed):
    values = value.split(',') if value else list(allowed)
    if not values or any(v not in allowed for v in values):
        raise ValueError('choose comma-separated values from: ' + ','.join(allowed))
    return list(dict.fromkeys(values))

def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runtime', type=Path, help='external SST runtime JSON; required for execution/dry-run')
    p.add_argument('--output', type=Path, required=True, help='NEW directory outside this package')
    p.add_argument('--jobs', type=int, default=1, help='concurrent SST processes, 1..60')
    p.add_argument('--timeout', type=float, default=3600, help='per-case wall timeout seconds')
    for name in ('algorithms', 'motifs', 'placements', 'backgrounds'):
        p.add_argument('--' + name, help='comma-separated filter')
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--export-only', nargs='+', type=Path, metavar='CASE_OR_ROOT',
                   help='read existing raw cases, never execute SST; ambiguous duplicates fail')
    p.add_argument('--case-map', type=Path, help='optional JSON list of explicit case specs + case_dir for export')
    return p

def matrix(args):
    selected = [selection(getattr(args, k), v) for k, v in zip(
        ('algorithms', 'motifs', 'placements', 'backgrounds'),
        (ALGORITHMS, MOTIFS, PLACEMENTS, BACKGROUNDS))]
    result = []
    for algorithm, motif, placement, background in itertools.product(*selected):
        spec = dict(algorithm=algorithm, motif=motif, placement=placement, background=background)
        spec['case_id'] = '__'.join((background, algorithm, motif, placement))
        result.append(spec)
    return result

def identify(directory):
    manifest = directory / 'case.json'
    if manifest.is_file():
        data = json.loads(manifest.read_text())
        return {k: data[k] for k in ('algorithm', 'motif', 'placement', 'background')}
    parts = directory.name.split('__')
    if len(parts) == 3:
        parts.insert(0, 'N')  # Legacy no-background campaign naming.
    if len(parts) != 4:
        return None
    bg, algo, motif, placement = parts
    if bg not in BACKGROUNDS or algo not in ALGORITHMS or motif not in MOTIFS or placement not in PLACEMENTS:
        return None
    return dict(background=bg, algorithm=algo, motif=motif, placement=placement)

def spec_key(spec):
    return tuple(spec[k] for k in ('background', 'algorithm', 'motif', 'placement'))

def locate_exports(roots, case_map):
    found = {}
    if case_map:
        entries = json.loads(case_map.read_text())
        for item in entries:
            path = Path(item['case_dir']).expanduser().resolve()
            found.setdefault(spec_key(item), set()).add(path)
        return found
    for root in roots:
        root = root.expanduser().resolve()
        if not root.is_dir():
            raise ValueError('export source is not a directory: ' + str(root))
        candidates = {root}
        candidates.update(p.parent for p in root.rglob('measurement_stop.json'))
        candidates.update(p.parent for p in root.rglob('case.json'))
        for directory in candidates:
            spec = identify(directory)
            if spec:
                found.setdefault(spec_key(spec), set()).add(directory)
    return found

def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, default=str) + '\n')

@contextmanager
def interrupt_guard(cancel):
    previous = signal.signal(signal.SIGINT, lambda *_: cancel.set())
    try:
        yield
    except BaseException:
        cancel.set()
        raise
    finally:
        signal.signal(signal.SIGINT, previous)


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    try:
        import math
        if not 1 <= args.jobs <= 60 or not math.isfinite(args.timeout) or args.timeout <= 0:
            raise ValueError('--jobs must be 1..60 and --timeout positive and finite')
        if args.dry_run and args.export_only:
            raise ValueError('--dry-run and --export-only are mutually exclusive')
        if args.case_map and not args.export_only:
            raise ValueError('--case-map requires --export-only')
        specs = matrix(args)
        output = args.output.expanduser().resolve()
        package = Path(__file__).resolve().parents[2]
        if output == package or package in output.parents:
            raise ValueError('--output must be outside the release package')
        if output.exists():
            raise ValueError('--output must be a new directory (no overwrite/resume)')
        if not args.export_only and not args.runtime:
            raise ValueError('--runtime is required for a new execution or dry-run')
        runtime = load_runtime(args.runtime) if not args.export_only else None
        sources = locate_exports(args.export_only, args.case_map) if args.export_only else {}
    except (ValueError, OSError, KeyError, TypeError) as exc:
        p.error(str(exc))
    output.mkdir(parents=True)
    mode = 'export_only' if args.export_only else ('dry_run' if args.dry_run else 'new_run')
    write_json(output / 'campaign.json', dict(mode=mode, cases=specs, jobs=args.jobs,
               timeout_seconds=args.timeout, source_roots=args.export_only, case_map=args.case_map))
    cancel = Event()
    if args.export_only:
        for spec in specs:
            matches = sources.get(spec_key(spec), set())
            spec['source_mode'] = mode
            spec['case_dir'] = str(next(iter(matches))) if len(matches) == 1 else ''
            if len(matches) != 1:
                spec['status'] = 'ambiguous_source' if matches else 'missing_source'
                spec['error'] = 'use --case-map to select exactly one raw case' if matches else 'raw case not found'
    else:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool, interrupt_guard(cancel):
            futures = {}
            for spec in specs:
                spec['case_dir'] = str(output / 'cases' / spec['case_id'])
                spec['source_mode'] = mode
                futures[pool.submit(run_case, Path(spec['case_dir']), spec, runtime,
                                    args.timeout, args.dry_run, cancel)] = spec
            for future in as_completed(futures):
                spec = futures[future]
                try:
                    spec.update(future.result())
                except Exception as exc:
                    spec.update(status='runner_error', error=str(exc))
                case_dir = Path(spec['case_dir'])
                case_dir.mkdir(parents=True, exist_ok=True)
                write_json(case_dir / 'result.json', dict(spec, exit_code=spec.get('returncode'),
                           timed_out=spec.get('status') == 'timeout'))
    from .export import export_cases
    rows = export_cases(specs, output / 'fig10_final.csv')
    write_json(output / 'case_manifest.json', specs)
    successful = sum(row.get('status') in ('success', 'dry_run') for row in rows)
    print(f'{mode}: {len(rows)} CSV rows, {successful} successful/dry-run; {output}')
    if cancel.is_set():
        print('campaign interrupted; unfinished cases were not accepted', file=sys.stderr)
        return 130
    return 0 if successful == len(rows) else 1
