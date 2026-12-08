import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUFFIXES = {'.cpp', '.hpp', '.h', '.c', '.l', '.y', '.inc'}
GENERATED = {'lex.yy.c', 'y.tab.c', 'y.tab.h'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(output, mode, backend, jobs):
    source = ROOT / ('booksim-' + backend) / 'src'
    target = output / mode / backend / 'src'
    target.mkdir(parents=True)
    hashes = {}
    for path in sorted(source.rglob('*')):
        if not path.is_file() or path.name in GENERATED:
            continue
        if path.suffix not in SUFFIXES and path.name != 'Makefile':
            continue
        relative = path.relative_to(source)
        copied = target / relative
        copied.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, copied)
        hashes[str(relative)] = digest(copied)
    defines = ['BOOKSIM_STANDALONE', 'DGB_ON'] if backend == 'main' else []
    if mode == 'single':
        defines.append('SINGLE_CYCLE')
    command = ['make', '-j' + str(jobs), 'DEFINE=' + ' '.join('-D ' + d for d in defines)]
    record = {'mode': mode, 'backend': backend, 'source': str(source),
              'source_sha256': hashes, 'command': command, 'status': 'building'}
    manifest = target.parent / 'build.json'
    manifest.write_text(json.dumps(record, indent=2) + '\n')
    with (target.parent / 'build.log').open('w') as log:
        result = subprocess.run(command, cwd=target, stdout=log, stderr=subprocess.STDOUT)
    record['returncode'] = result.returncode
    record['status'] = 'complete' if result.returncode == 0 else 'failed'
    if result.returncode == 0:
        record['binary_sha256'] = digest(target / 'booksim')
    manifest.write_text(json.dumps(record, indent=2) + '\n')
    result.check_returncode()
    print(target / 'booksim', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--mode', choices=['single', 'native4', 'all'], default='all')
    parser.add_argument('--jobs', type=int, choices=range(1, 17), default=8)
    args = parser.parse_args()
    output = args.output.resolve()
    if output == ROOT or ROOT in output.parents:
        parser.error('--output must be outside the release tree')
    if output.exists():
        parser.error('--output must be a new build root')
    output.mkdir(parents=True)
    modes = ['single', 'native4'] if args.mode == 'all' else [args.mode]
    for mode in modes:
        for backend in ['main', 'piar']:
            build(output, mode, backend, args.jobs)


if __name__ == '__main__':
    main()
