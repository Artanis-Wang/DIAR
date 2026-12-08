"""Offline raw Fig.10/11 export; no SST launch and no cached timing metrics."""
import csv
import importlib.util
import re
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    '_hpc_raw_cutoff', Path(__file__).with_name('cutoff_validation.py'))
_v = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_v)
BUCKETS = [f'count{i}_job0' for i in range(4)]
PCTS = [f'pct{i}_job0' for i in range(4)]
FIELDS = ['background', 'algorithm', 'motif', 'placement', 'case_dir', 'source_mode', 'status',
          'errors', 'execution_time_us', 'completed_ranks', 'start_ns', 'stop_ns',
          'cutoff_ns', 'metric', *BUCKETS, 'total_job0', *PCTS]
METRIC = '(max_foreground_stop_ns-min_foreground_start_ns)/1000'


def _process_evidence(case, directory):
    """Cached result supplies process metadata ONLY, never scientific metrics."""
    if 'returncode' in case:
        return case['returncode'], case.get('status') == 'timeout'
    if 'exit_code' in case:
        return case['exit_code'], case.get('timed_out', False)
    metadata = _v.load_json(directory / 'result.json')
    _v.require('exit_code' in metadata, 'missing process exit_code in result.json')
    return metadata['exit_code'], metadata.get('timed_out', False)


def _route_counts(directory, algorithm):
    text = _v.safe_text(directory / 'stdout.log')
    pairs = re.findall(r'^diar_cnt=([0-3]) count\(job0\) = (\d+) ratio = [^\n]+', text, re.M)
    if not pairs and algorithm not in ('DIAR', 'DIAR-G', 'DIAR_G'):
        return {}
    _v.require(len(pairs) == 4 and {k for k, _ in pairs} == set('0123'),
               'expected four unique raw job0 routing buckets')
    counts = {f'count{k}_job0': int(value) for k, value in pairs}
    total = sum(counts.values())
    _v.require(total > 0, 'nonpositive raw job0 packet total')
    counts['total_job0'] = total
    counts.update({PCTS[i]: 100 * counts[BUCKETS[i]] / total for i in range(4)})
    return counts


def _export_case(case):
    row = dict.fromkeys(FIELDS, '')
    row.update({key: case.get(key, '') for key in FIELDS[:6]})
    row.update(status='failure', completed_ranks='')
    if case.get('status') not in (None, 'success', 'ok'):
        row.update(status=case['status'], errors=case.get('error') or '')
        return row
    try:
        directory = Path(case['case_dir'])
        motif, algorithm = case['motif'], case['algorithm']
        config = _v.load_json(directory / 'runtime_config.json')
        scenario = config['research_scenario']
        _v.require(('N' if scenario == 'A_noBG' else scenario) == case['background'], 'background mismatch')
        _v.require(config['motif_name'] == motif and config['job0_nodes'] == 512, 'scientific configuration mismatch')
        _v.require(config['random_placement'] == (case['placement'] == 'random'), 'placement mismatch')
        routes = dict(MIN='min', VAL='valn', UGAL='ugal', UGAL_LE='UGAL_LE',
                      PAR_PH='PAR_W2L_avg_offset', OFAR='ofar_6vc', RLM='rlm', DGB='dgb', PIAR='piar', DIAR='diar')
        _v.require(config['routing_function'] == routes[algorithm], 'routing mismatch')
        expected = dict(k=4, n=1, df_a=8, df_g=33, df_p=4, num_motif_nodes=1056, topology='dragonflynew', internal_speedup='4.0', routing_function=routes[algorithm], DIAR_TH='25', num_vcs=dict(MIN=2, PAR_PH=5, OFAR=6, RLM=3).get(algorithm, 4), vc_buf_size=40, global_vc_buf_size=264, packet_size='1', force_flitsize='0', local_latency=12, global_latency=102, booksim_clock='200Mhz', routing_delay=1, vc_alloc_delay=1, sw_alloc_delay=1, st_final_delay=1, st_prepare_delay=0, speculative=0, wait_for_tail_credit='0', alloc_iters='4', vc_allocator='islip', sw_allocator='islip', priority='none')
        for key, value in expected.items():
            _v.require(type(config['booksimParams'].get(key)) is type(value) and config['booksimParams'][key] == value, 'consumed BookSim mismatch: ' + key)
        _v.require(all(config['nicParams'].get(k) == v for k, v in dict(module='booksim2.booksimbridge', packetSize='1024B', link_bw='25GB/s', input_buf_size='15360B', output_buf_size='15360B').items()), 'consumed NIC mismatch')
        if algorithm == 'DIAR':
            _v.require(config['diar_th'] == 25, 'final DIAR requires T25 raw case')
        _v.require(case['placement'] in ('linear', 'random'), 'unknown placement')
        _v.require(bool(algorithm), 'missing algorithm')
        exit_code, timed_out = _process_evidence(case, directory)
        _v.check_normal_finish(directory, exit_code, timed_out)
        records = _v.check_scientific_stats(directory / 'ember_stats', motif, 512, 1)
        receipt = _v.check_measurement_stop(directory, motif, records)
        _v.require(case['background'] in ('N', 'E') and config['background_jobs'] == (2 if case['background'] == 'E' else 0) and config['bg_mode'] == ('mixed_perm_w8' if case['background'] == 'E' else 'null'), 'background configuration mismatch')
        jobs = _v.load_json(directory / 'job_memberships.json')
        _v.require([j['job_id'] for j in jobs] == ([0, 1, 2] if case['background'] == 'E' else [0]) and [len(j['nids']) for j in jobs] == ([512, 272, 272] if case['background'] == 'E' else [512]), 'runtime background membership/count mismatch')
        _v.require(len({n for j in jobs for n in j['nids']}) == sum(len(j['nids']) for j in jobs) and all(type(n) is int and 0 <= n < 1056 for j in jobs for n in j['nids']), 'invalid/overlapping runtime membership')
        _v.require(len(list(directory.glob('windowed_permutation*.json'))) == (544 if case['background'] == 'E' else 0), 'background snapshot coverage mismatch')
        for job in jobs[1:]:
            jid = job['job_id']; scope, limit = ('group_local', 8) if jid == 1 else ('job_wide', 1000000000); params = dict(messagesize='8192', messages_per_round='2', window_rounds='8', permhold='1', iterations=str(limit), wait2start='100', scope=scope, seed='1701' if jid == 1 else '2903', job_id=str(jid), stats_prefix='windowed_permutation', groups=','.join(str(n // 32) for n in job['nids']))
            _v.require(job['primary'] == 0 and job['cores'] == 1 and len(job['motifs']) == 3 and job['motifs'][0] == 'Init' and job['motifs'][2] == 'Fini' and job['motifs'][1].split()[0] == 'WindowedPermutation' and dict(w.split('=', 1) for w in job['motifs'][1].split()[1:]) == params and job['parsed_motifs'].get('motif1.name') == 'ember.WindowedPermutationMotif' and job['parsed_motifs'].get('motif1.primary') == 0 and all(job['parsed_motifs'].get('motif1.arg.' + k) == v for k, v in params.items()), 'E consumed background policy mismatch')
            for rank in range(272):
                bg = _v.load_json(directory / f'windowed_permutation.job{jid}.{scope}.rank{rank}.json')
                _v.require(bg['rank'] == rank and bg['scope'] == scope and bg['idle'] is False and all(bg[k] == int(params[k]) for k in ('seed', 'permhold', 'window_rounds', 'messagesize', 'messages_per_round')) and 0 <= bg['completed_rounds'] <= bg['posted_rounds'] <= min(bg['completed_rounds'] + 8, limit) and bg['posted_send_bytes'] > 0 and type(bg['snapshot_ns']) is int and bg['snapshot_ns'] >= 0 and bg['posted_send_bytes'] == bg['posted_send_messages'] * 8192 and bg['completed_send_bytes'] == bg['completed_send_messages'] * 8192 and bg['completed_send_messages'] == bg['completed_recv_messages'] == bg['completed_rounds'] * 2 and 0 <= bg['active_slots'] <= bg['max_active_slots'] <= 8 and ((bg['snapshot_ns'] <= receipt['cutoff_ns'] and (bg['snapshot_ns'] == receipt['cutoff_ns'] or (bg['completed_rounds'] == 8 and bg['active_slots'] == 0 and bg['posted_send_messages'] == bg['completed_send_messages'] == 16)) and bg['cross_group_send_bytes'] == 0) if jid == 1 else (bg['snapshot_ns'] == receipt['cutoff_ns'] and bg['completed_rounds'] < limit and bg['cross_group_send_bytes'] > 0)), 'E background cutoff evidence mismatch')
        counts = _route_counts(directory, algorithm)
        start = min(record['start_ns'] for record in records.values())
        stop = max(record['measurement_end_ns'] for record in records.values())
        row.update(counts)
        row.update(status='success', completed_ranks=len(records), start_ns=start,
                   stop_ns=stop, cutoff_ns=receipt['cutoff_ns'], metric=METRIC,
                   execution_time_us=(stop - start) / 1000)
    except (OSError, ValueError, KeyError, TypeError, IndexError,
            AttributeError, OverflowError, csv.Error) as exc:
        row['errors'] = str(exc)
    return row


def export_cases(cases, output):
    """Export mappings with case_dir/algorithm/motif/placement/scenario to CSV.

    Supply exit_code and optional timed_out for fresh runs; otherwise only those
    process fields are read from result.json. Scientific/counter data are raw.
    Returns one row per requested case, including explicit blank-time failures.
    """
    rows = [_export_case(case) for case in cases]
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return rows
