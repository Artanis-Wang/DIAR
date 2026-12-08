import argparse
import csv
import importlib.util
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal, InvalidOperation

FIELDS = ['id', 'algorithm', 'pattern', 'k', 'packet_size', 'backend',
          'build_mode', 'load', 'latency', 'accepted', 'inter_router_hops',
          'wall', 'status', 'exit', 'error', 'native_csv', 'stdout', 'config']
CORE = {'latency': 'Packet latency average',
        'accepted': 'Accepted flit rate average', 'hops': 'Hops average'}
ERRORS = re.compile(r'parse error|syntax error|unknown (?:field|option)|'
                    r'unrecognized|invalid (?:routing|traffic|configuration)|'
                    r'assertion .*failed|segmentation fault|simulation unstable|'
                    r'(^|\s)error\s*:', re.I)


def write_csv(path, rows, extra=()):
    names = list(dict.fromkeys(FIELDS + list(extra) + [k for r in rows for k in r]))
    temp = path.with_suffix('.tmp')
    with temp.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=names)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def native_name(config, backend):
    route = str(config['routing_function'])
    if backend == 'main' and route == 'diar':
        route += '_' + str(config['DIAR_TH'])
    if config['traffic'] == 'mixed':
        route = f"{config['mixedType']}_{int(float(config['cutRate']) * 100)}%_" + route
    traffic = str(config['traffic']).translate(str.maketrans({'(': '_', ',': '_', ')': ''}))
    name = f"{config['topology']}_{traffic}_{route}.csv"
    if '/' in name or '\\' in name:
        raise ValueError('unsafe native CSV filename')
    return name


def read_native(path):
    with path.open(newline='') as stream:
        reader = csv.DictReader(stream)
        names = reader.fieldnames or []
        if len(set(names)) != len(names) or not names:
            raise ValueError('missing or duplicate native CSV header')
        row, second = next(reader, None), next(reader, None)
    if row is None or second is not None or None in row or None in row.values():
        raise ValueError('expected exactly one complete native CSV row')
    return row


def read_final(path):
    values, overall, ended, class_zero = {}, False, False, False
    errors = []
    with path.open(errors='replace') as stream:
        for line in stream:
            if ERRORS.search(line) and len(errors) < 5:
                errors.append(line.strip()[:240])
            if '====== Overall Traffic Statistics ======' in line:
                values, overall, ended = {}, True, False
            if overall and '====== Traffic class ' in line:
                class_zero = '====== Traffic class 0 ======' in line
            if overall and line.startswith('Total run time '):
                checked_number(line.split()[3], 'total run time')
                ended = True
            if overall and class_zero:
                match = re.match(r'\s*(.+?)\s+=\s*([^\s%]+)%?\s+\([1-9]\d* samples\)', line)
                if match:
                    values[match[1].strip()] = match[2]
    if errors or not overall or not ended:
        raise ValueError('; '.join(errors) or 'missing final statistics/end marker')
    return values


def checked_number(value, label):
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError(f'invalid {label}: {value}')
    return number


def validate(native, final, load, backend):
    actual = checked_number(native['Config inject rate'], 'native load')
    if not math.isclose(actual, float(load), rel_tol=2e-5, abs_tol=1e-8):
        raise ValueError('native CSV load mismatch')
    numbers = {}
    for key, name in CORE.items():
        number = checked_number(native[name], name)
        other = checked_number(final[name], name)
        if not math.isclose(number, other, rel_tol=2e-5, abs_tol=1e-8):
            raise ValueError(f'CSV/stdout mismatch: {name}')
        numbers[key] = number
    ratios = {f'diar_cnt={index} ratio' for index in range(4)}
    for name in ratios:
        if name not in native or name not in final:
            raise ValueError(f'missing path statistic: {name}')
        if checked_number(native[name], name) > 100:
            raise ValueError(f'path percentage above 100: {name}')
    if not math.isclose(sum(float(native[name]) for name in ratios), 100.0, abs_tol=0.02):
        raise ValueError('path percentages do not sum to 100')
    for name in set(native) & set(final) - {'minimum', 'maximum', 'P99'}:
        left, right = float(native[name]), float(final[name])
        count_name = name.replace(' latency average', ' count')
        if (name in ('MIN packet latency average', 'NON packet latency average')
                and math.isnan(left) and math.isnan(right)
                and native.get(count_name) == '0' and final.get(count_name) == '0'):
            continue
        if not math.isfinite(left) or not math.isfinite(right):
            raise ValueError(f'nonfinite statistic: {name}')
        if not math.isclose(left, right, rel_tol=2e-5, abs_tol=1e-8):
            raise ValueError(f'CSV/stdout mismatch: {name}')
    hops = numbers.pop('hops') - (1 if backend == 'main' else 0)
    if hops < 0:
        raise ValueError('negative inter-router hops')
    return dict(numbers, inter_router_hops=hops)


class Processes:
    def __init__(self):
        self.lock = threading.Lock()
        self.cancelled = threading.Event()
        self.active = set()

    @staticmethod
    def send(proc, sig):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            pass

    def stop(self, proc):
        self.send(proc, signal.SIGTERM)
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        self.send(proc, signal.SIGKILL)
        proc.wait()

    def cancel(self):
        self.cancelled.set()
        with self.lock:
            for proc in self.active:
                self.send(proc, signal.SIGTERM)

    def execute(self, command, cwd, log, timeout):
        started = time.monotonic()
        with log.open('wb') as stream:
            with self.lock:
                if self.cancelled.is_set():
                    return '', 0, 'cancelled'
                proc = subprocess.Popen(command, cwd=cwd, stdout=stream,
                                        stderr=subprocess.STDOUT, start_new_session=True)
                self.active.add(proc)
            status = 'ok'
            try:
                while proc.poll() is None:
                    elapsed = time.monotonic() - started
                    if self.cancelled.is_set() or elapsed >= timeout:
                        status = 'cancelled' if self.cancelled.is_set() else 'timeout'
                        self.stop(proc)
                        break
                    time.sleep(0.05)
                if self.cancelled.is_set():
                    status = 'cancelled'
            finally:
                self.send(proc, signal.SIGKILL)
                proc.wait()
                with self.lock:
                    self.active.discard(proc)
        return proc.returncode, time.monotonic() - started, status


def point_run(profile, load, folder, args, processes):
    folder.mkdir()
    work = folder / 'work'
    (work / 'run').mkdir(parents=True)
    (folder / 'run').symlink_to('work/run', target_is_directory=True)
    (folder / 'results' / 'native').mkdir(parents=True)
    (folder / 'booksim' / 'results' / 'native').mkdir(parents=True)
    (work / 'results').symlink_to('../results', target_is_directory=True)
    config = dict(profile['config'], k=profile['k'],
                  packet_size=profile['packet_size'], injection_rate=str(load),
                  injection_rate_uses_flits=1, outputFileDir='native')
    config_path, log = folder / 'config.cfg', folder / 'stdout.log'
    with config_path.open('w') as stream:
        for key, value in config.items():
            if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', str(key)):
                raise ValueError(f'invalid config key: {key}')
            if any(char in str(value) for char in '\n\r;'):
                raise ValueError(f'invalid config value: {key}')
            stream.write(f'{key} = {value};\n')
    row = {key: profile[key] for key in ('id', 'algorithm', 'k', 'packet_size',
                                       'backend', 'build_mode')}
    rel = lambda path: str(path.relative_to(args.output))
    row.update(pattern=profile['traffic'], load=str(load), config=rel(config_path),
               stdout=rel(log), status='dry_run', wall='', exit='')
    if args.dry_run:
        log.touch()
        return row
    binary = args.build_dir / profile['build_mode'] / profile['backend'] / 'src' / 'booksim'
    code, wall, status = processes.execute([str(binary), str(config_path)],
                                          folder / 'run', log, args.timeout)
    row.update(exit=code, wall=wall, status=status)
    root = folder / ('results' if profile['backend'] == 'main' else 'booksim/results')
    expected = root / 'native' / native_name(config, profile['backend'])
    if expected.is_file():
        shutil.copyfile(expected, folder / 'native.csv')
        row['native_csv'] = rel(folder / 'native.csv')
    if status != 'ok':
        return row
    try:
        if code not in (0, 255):
            raise ValueError(f'simulator exit {code}')
        final = read_final(log)
        native = read_native(expected)
        row.update(native)
        row.update(validate(native, final, load, profile['backend']))
        if row['latency'] > 400:
            row['status'] = 'latency_threshold'
    except (OSError, ValueError, KeyError) as exc:
        row.update(status='invalid', error=str(exc))
    return row


def curve_run(profile, loads, args, processes):
    folder = args.output / profile['id']
    folder.mkdir()
    rows = []
    for index, load in enumerate(loads):
        if processes.cancelled.is_set():
            break
        try:
            row = point_run(profile, load, folder / f'{index:04d}_{load}', args, processes)
        except Exception as exc:
            row = dict(id=profile['id'], algorithm=profile['algorithm'],
                       pattern=profile['traffic'], k=profile['k'], load=str(load),
                       status='error', error=str(exc))
        rows.append(row)
        write_csv(folder / 'curve.csv', rows)
        if row['status'] not in ('ok', 'dry_run'):
            break
    summary = dict(rows[-1]) if rows else dict(id=profile['id'], status='cancelled')
    if summary['status'] == 'ok':
        summary['status'] = 'scan_cap'
    if processes.cancelled.is_set():
        summary['status'] = 'cancelled'
    summary['point_count'] = len(rows)
    return rows, summary


def parse_args(figure, argv):
    parser = argparse.ArgumentParser(description=f'Figure {figure}: thread-orchestrated curve scans; no plotting')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--step', default='0.05')
    parser.add_argument('--start')
    parser.add_argument('--stop', default='1')
    parser.add_argument('--jobs', type=int, default=60)
    parser.add_argument('--timeout', type=float, default=86400)
    parser.add_argument('--algorithms')
    parser.add_argument('--patterns')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)
    if figure not in (6, 8, 9):
        parser.error('only figures 6, 8, 9 run simulations; figure 7 uses figure 6 CSV')
    if not 1 <= args.jobs <= 60:
        parser.error('--jobs must be between 1 and 60')
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error('--timeout must be finite and positive')
    try:
        step, start, stop = map(Decimal, (args.step, args.start or args.step, args.stop))
        if not all(x.is_finite() for x in (step, start, stop)):
            raise ValueError('loads must be finite')
        if not 0 < step <= 1 or not 0 < start <= stop <= 1:
            raise ValueError('require 0 < step <= 1 and 0 < start <= stop <= 1')
    except (InvalidOperation, ValueError) as exc:
        parser.error(str(exc))
    args.output, args.build_dir = args.output.resolve(), args.build_dir.resolve()
    package = Path(__file__).resolve().parents[1]
    if args.build_dir == package or package in args.build_dir.parents:
        parser.error('--build-dir must be outside the package')
    if args.output == package or package in args.output.parents:
        parser.error('--output must be outside the package')
    if args.output.exists() and (not args.output.is_dir() or any(args.output.iterdir())):
        parser.error('--output must be a new or empty directory')
    loads = []
    value = start
    while value <= stop:
        loads.append(value)
        value += step
    if loads[-1] != stop:
        loads.append(stop)
    return parser, args, loads


def load_profiles(figure):
    spec = importlib.util.spec_from_file_location('synthetic_profiles', Path(__file__).with_name('profiles.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.curves(figure)


def select_profiles(profiles, args):
    for flag, field in (('algorithms', 'algorithm'), ('patterns', 'traffic')):
        value = getattr(args, flag)
        if value is None:
            continue
        wanted = {part.strip().lower() for part in value.split(',') if part.strip()}
        available = {str(profile[field]).lower() for profile in profiles}
        if not wanted or wanted - available:
            raise ValueError(f'unknown or empty --{flag}: {value}')
        profiles = [p for p in profiles if str(p[field]).lower() in wanted]
    identifiers = set()
    for profile in profiles:
        ident = profile['id']
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', ident) or ident in identifiers:
            raise ValueError(f'unsafe or duplicate curve id: {ident}')
        identifiers.add(ident)
        if profile['backend'] not in ('main', 'piar'):
            raise ValueError('backend must be main or piar')
        if profile['build_mode'] not in ('single', 'native4'):
            raise ValueError('build_mode must be single or native4')
        binary = args.build_dir / profile['build_mode'] / profile['backend'] / 'src/booksim'
        if not args.dry_run and (not binary.is_file() or not os.access(binary, os.X_OK)):
            raise ValueError(f'missing executable: {binary}')
    if not profiles:
        raise ValueError('no curves selected')
    return profiles


def run(figure, argv=None):
    parser, args, loads = parse_args(int(figure), argv)
    try:
        profiles = select_profiles(load_profiles(int(figure)), args)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    args.output.mkdir(parents=True, exist_ok=True)
    processes = Processes()
    executor = ThreadPoolExecutor(max_workers=args.jobs)
    points, summaries, interrupted = [], [], False
    futures = []
    try:
        for profile in profiles:
            futures.append(executor.submit(curve_run, profile, loads, args, processes))
        for future in as_completed(futures):
            rows, summary = future.result()
            points.extend(rows)
            summaries.append(summary)
            write_csv(args.output / 'points.csv', points)
            write_csv(args.output / 'curves.csv', summaries, ['point_count'])
    except KeyboardInterrupt:
        interrupted = True
        processes.cancel()
    finally:
        if interrupted:
            previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
        executor.shutdown(wait=True)
        if interrupted:
            signal.signal(signal.SIGINT, previous)
    points, summaries = [], []
    for future in futures:
        rows, summary = future.result()
        points.extend(rows)
        summaries.append(summary)
    points.sort(key=lambda row: (row['id'], Decimal(row['load'])))
    summaries.sort(key=lambda row: row['id'])
    write_csv(args.output / 'points.csv', points)
    write_csv(args.output / 'curves.csv', summaries, ['point_count'])
    print(f"{len(summaries)} curves, {len(points)} points: {args.output}")
    if interrupted:
        return 130
    return int(any(row['status'] not in ('scan_cap', 'latency_threshold', 'dry_run')
                   for row in summaries))


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2 or sys.argv[1] not in ('6', '8', '9'):
        raise SystemExit('usage: synthetic.py {6,8,9} --output DIR --build-dir DIR [options]')
    raise SystemExit(run(int(sys.argv[1]), sys.argv[2:]))
