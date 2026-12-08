"""Read-only acceptance of v2 foreground cutoff; never infer network drain."""
import csv
import json
import os
import re
import stat
from pathlib import Path

MOTIFS = ('Allreduce', 'FFT3D', 'Stencil5d', 'Lulesh', 'LQCD', 'NASLU')

def require(ok, message):
    if not ok:
        raise ValueError(message)

def safe_text(path):
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid == os.geteuid(),
            'missing/unsafe regular artifact: ' + str(path))
    return path.read_text(encoding='utf-8')

def uint(value, label):
    require(type(value) is int and 0 <= value <= 2**64-1, 'invalid integer: ' + label)
    return value

def _pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON key: ' + key)
        result[key] = value
    return result

def load_json(path):
    return json.loads(safe_text(path), object_pairs_hook=_pairs)

def header(motif):
    require(motif in MOTIFS, 'unsupported exact motif')
    cols = ['rank', 'ite', 'start(ns)', 'stop(ns)', 'comm(ns)']
    if motif == 'Allreduce': cols += ['comm_start']
    if motif == 'Lulesh': cols += ['phase(bcast-reduce-nn3d-sweep3d)']
    if motif == 'FFT3D': cols += ['stamp' + str(i) for i in range(12)]
    if motif == 'LQCD':
        cols += ['parity1_start', 'parity1_end', 'parity1_start2', 'parity1_end2',
                 'parity2_start', 'parity2_end', 'parity2_start2', 'parity2_end2',
                 'allred1_start', 'allred1_end', 'allred2_start', 'allred2_end']
    return cols

def check_scientific_stats(directory, motif, expected_ranks=512, iterations=1, *, count=6250):
    require(type(expected_ranks) is int and expected_ranks > 0, 'rank count')
    require(type(iterations) is int and iterations > 0, 'iteration count')
    cols = header(motif)
    phases = 4 if motif == 'Lulesh' else 1
    files = sorted(Path(directory).glob('*.stats'))
    require(len(files) == expected_ranks, 'expected complete scientific file count')
    require(type(count) is int and (count == 6250 or (expected_ranks == 8 and count == 512)),
            'formal count6250; small8 additionally permits count512')
    prefix = 'ember' + motif + (f'_{iterations}_{count}_0' if motif == 'Allreduce' else '')
    records = {}
    for path in files:
        match = re.fullmatch(re.escape(prefix) + r'_rank(0|[1-9][0-9]*)_' +
                             str(expected_ranks) + r'\.stats', path.name)
        require(match is not None, 'scientific filename/parameters mismatch: ' + path.name)
        rank = int(match[1])
        require(rank < expected_ranks and rank not in records, 'duplicate/out of range rank')
        text = safe_text(path)
        require(text.endswith('\n'), 'truncated scientific file')
        rows = list(csv.reader(text.splitlines(), strict=True))
        require(rows and rows[0] == cols, 'scientific header mismatch')
        require(len(rows) == 1 + phases * iterations, 'incomplete scientific iterations/phases')
        previous, start = None, None
        for index, row in enumerate(rows[1:]):
            require(len(row) == len(cols), 'scientific column count')
            require(all(re.fullmatch(r'[0-9]+', n) for n in row), 'nondecimal scientific field')
            n = [uint(int(v), 'CSV') for v in row]
            require(n[0] == rank and n[1] == index // phases + 1, 'rank/iteration mismatch')
            require(n[2] <= n[3] and n[4] <= n[3] - n[2], 'scientific timing/comm range')
            require(previous is None or n[2] >= previous, 'nonmonotonic scientific timing')
            if motif == 'Lulesh':
                require(n[5] == index % 4, 'missing/reordered Lulesh phase')
            else:
                require(all(n[2] <= v <= n[3] for v in n[5:]), 'stamp outside measurement')
                require(n[5:] == sorted(n[5:]), 'nonmonotonic scientific stamps')
            if start is None: start = n[2]
            previous = n[3]
        records[rank] = dict(rank=rank, start_ns=start, measurement_end_ns=previous,
                             all_phases_count=phases * iterations)
    require(set(records) == set(range(expected_ranks)), 'missing scientific ranks')
    return records

def check_measurement_stop(directory, motif, records):
    receipt = load_json(Path(directory) / 'measurement_stop.json')
    count = len(records)
    exact = dict(protocol_version=2, job_id=0, motif=motif, expected=count,
                 completed=count, wait_for_fini=False, all_ranks_complete=True,
                 reason='foreground_measurement_complete', network_drained=None)
    for key, value in exact.items():
        require(key in receipt and type(receipt[key]) is type(value) and
                receipt[key] == value, 'receipt identity/semantics: ' + key)
    ids = receipt['rank_ids']
    require(type(ids) is list and all(type(n) is int for n in ids) and
            ids == list(range(count)), 'receipt rank identities')
    cutoff = uint(receipt['cutoff_ns'], 'cutoff_ns')
    require(uint(receipt['cutoff_cycle'], 'cutoff_cycle') >= cutoff, 'cutoff cycle before ns')
    rows = receipt['ranks']
    require(type(rows) is list and len(rows) == count, 'receipt per-rank count')
    completions, seen = [], set()
    for row in rows:
        rank = uint(row['rank'], 'rank')
        require(rank in records and rank not in seen, 'receipt duplicate/unknown rank')
        seen.add(rank)
        for key, value in records[rank].items():
            require(uint(row[key], key) == value, 'receipt versus CSV: ' + key)
        completion = uint(row['completion_ns'], 'completion_ns')
        require(row['measurement_end_ns'] <= completion <= cutoff, 'completion outside cutoff')
        completions.append(completion)
    require(max(completions) == cutoff, 'cutoff delayed after last rank completion')
    end = max(r['measurement_end_ns'] for r in records.values())
    phases = sum(r['all_phases_count'] for r in records.values())
    require(uint(receipt['measurement_end_ns'], 'measurement_end_ns') == end,
            'receipt aggregate measurement end')
    require(uint(receipt['all_phases_count'], 'all_phases_count') == phases,
            'receipt aggregate phase count')
    return receipt

def check_background_cutoff(directory, receipt):
    from validation import check_background, check_memberships
    directory = Path(directory)
    config = load_json(directory / 'runtime_config.json')
    placement = 'random' if config['random_placement'] else 'linear'
    jobs = check_memberships(directory, config, receipt['motif'], placement)
    return check_background(directory, jobs, receipt['cutoff_ns'])

def check_normal_finish(directory, exit_code, timed_out=False):
    require(type(exit_code) is int and exit_code == 0 and timed_out is False,
            'nonzero exit or timeout cannot be accepted')
    out = safe_text(Path(directory) / 'stdout.log')
    err = safe_text(Path(directory) / 'stderr.log')
    require(re.search(r'^Simulation is complete\b[^\n]*', out, re.M), 'normal SST completion missing')
    bad = r'(?i)(FATAL|segmentation fault|Traceback \(most recent call last\)|assertion[^\n]*failed|maximum simulation time|stop-at|time limit reached|simulation[^\n]*timed out)'
    require(not re.search(bad, out + '\n' + err), 'fatal/forced-stop evidence in logs')

def validate_cutoff(directory, motif, exit_code, timed_out=False, *,
                    expected_ranks=512, iterations=1, require_background=True):
    """Parser-compatible result. Formal acceptance uses all default keyword values.

    Reduced ranks/iterations are explicit fixture/research options, not campaign defaults.
    Call runtime routing/placement validation separately; do not substitute exit-only tests.
    """
    result = dict(status='failure', foreground_complete=False, completed_ranks=0,
                  execution_time_us=None, metric=None, errors=[], exit_code=exit_code,
                  timed_out=timed_out or exit_code in (124, -9), foreground_files=[],
                  foreground_complete_at_timeout=False)
    try:
        directory = Path(directory)
        require(require_background is True, 'dual-background campaign forbids noBG acceptance')
        check_normal_finish(directory, exit_code, timed_out)
        records = check_scientific_stats(directory / 'ember_stats', motif, expected_ranks, iterations)
        receipt = check_measurement_stop(directory, motif, records)
        background = check_background_cutoff(directory, receipt) if require_background else []
        starts = [r['start_ns'] for r in records.values()]
        result.update(status='success', foreground_complete=True, completed_ranks=len(records),
                      execution_time_us=(receipt['measurement_end_ns'] - min(starts)) / 1000,
                      metric='(max_foreground_stop_ns-min_foreground_start_ns)/1000',
                      measurement_stop=receipt, background=background,
                      foreground_files=sorted(p.name for p in (directory / 'ember_stats').glob('*.stats')))
    except (OSError, ValueError, KeyError, TypeError, IndexError, csv.Error) as exc:
        result['errors'].append(str(exc))
    return result
