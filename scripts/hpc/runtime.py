"""Isolated execution using an explicitly supplied, external customized Ember.

This package cannot build or certify the external SST/Ember installation.
"""
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time

PIAR_ALGORITHMS = {'UGAL_LE', 'PAR_PH', 'PIAR'}
PATH_KEYS = ('sst_executable', 'elements_libdir', 'ember_lib', 'booksim_lib')
LIST_KEYS = ('python_paths', 'ld_library_paths')

def load_runtime(path):
    """Read JSON; each selected family/algorithm must provide explicit paths."""
    with Path(path).open() as stream:
        runtime = json.load(stream)
    if not isinstance(runtime, dict):
        raise ValueError('runtime must be a JSON object')
    for section in ('families', 'algorithms'):
        if not isinstance(runtime.get(section, {}), dict):
            raise ValueError(section + ' must be an object')
    return runtime

def _selection(spec, runtime):
    family = 'piar' if spec['algorithm'] in PIAR_ALGORITHMS else 'main'
    selected = runtime.get('algorithms', {}).get(spec['algorithm'])
    source = 'algorithm:' + spec['algorithm']
    if selected is None:
        selected = runtime.get('families', {}).get(family)
        source = 'family:' + family
    if not isinstance(selected, dict):
        raise ValueError('missing explicit runtime for ' + source)
    config = dict(selected)
    # Algorithm entries are complete overrides, not implicit family merges.
    for key in PATH_KEYS + LIST_KEYS:
        if key not in config: raise ValueError(source + ' missing ' + key)
    for key in PATH_KEYS:
        if not isinstance(config[key], str) or not config[key]:
            raise ValueError(key + ' must be a nonempty absolute path')
    for key in LIST_KEYS:
        if not isinstance(config[key], list):
            raise ValueError(key + ' must be a list of absolute paths')
    for value in [config[k] for k in PATH_KEYS] + sum([config[k] for k in LIST_KEYS], []):
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ValueError('runtime paths must be explicit absolute paths')
        if '\x00' in value or os.pathsep in value:
            raise ValueError('invalid runtime path: ' + repr(value))
    return family, source, config

def _environment(case_dir, spec, config):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(('BOOKSIM_', 'RESEARCH_', 'SST_'))
           and k not in ('PYTHONPATH', 'PYTHONHOME', 'LD_LIBRARY_PATH', 'LD_PRELOAD')}
    libs = str(case_dir / 'libraries')
    env['SST_LIB_PATH'] = os.pathsep.join((libs, config['elements_libdir']))
    env['PYTHONPATH'] = os.pathsep.join(config['python_paths'])
    env['LD_LIBRARY_PATH'] = os.pathsep.join(
        [libs, config['elements_libdir']] + config['ld_library_paths'])
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['HOME'] = str(case_dir / 'runtime_home')
    env['TMPDIR'] = str(case_dir / 'tmp')
    env.update(RESEARCH_ALGORITHM=spec['algorithm'], RESEARCH_SCENARIO=spec['background'],
               RESEARCH_SMALL='false', BOOKSIM_MOTIF=spec['motif'],
               BOOKSIM_RANDOM=str(spec['placement'] == 'random').lower(),
               BOOKSIM_WAIT_FOR_FINI='false', BOOKSIM_SAMPLE_SEED='20260726',
               BOOKSIM_MAP_SEED='13579', BOOKSIM_JOB0_NODES='512',
               BOOKSIM_DIAR_TH='25')
    # The driver computes BOOKSIM_JOB0_NODESET from the fixed native512 mapping.
    # Do not inherit a nodeset, legacy cutoff, observer, or mapping handshake.
    return env


def _json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')

def _validate_spec(spec):
    allowed = {'algorithm': ('MIN', 'VAL', 'UGAL', 'UGAL_LE', 'DGB', 'PAR_PH',
                             'PIAR', 'OFAR', 'RLM', 'DIAR'),
               'motif': ('Allreduce', 'FFT3D', 'Stencil5d', 'Lulesh', 'LQCD', 'NASLU'),
               'placement': ('linear', 'random'), 'background': ('N', 'E')}
    for key, choices in allowed.items():
        if spec.get(key) not in choices: raise ValueError('invalid case ' + key)
    if not isinstance(spec.get('case_id'), str) or not spec['case_id']:
        raise ValueError('case_id must be a nonempty string')


def prepare_case(case_dir: Path, spec: dict, runtime: dict, dry_run: bool):
    """Materialize an isolated case; dry runs record unresolved external paths."""
    _validate_spec(spec)
    family, source, config = _selection(spec, runtime)
    case_dir = Path(case_dir).resolve()
    case_dir.mkdir(parents=True, exist_ok=True)
    if any(case_dir.iterdir()):
        raise FileExistsError('refusing to overwrite nonempty case: ' + str(case_dir))
    for name in ('libraries', 'runtime_home', 'tmp', 'ember_stats'):
        (case_dir / name).mkdir()
    for name, key in (('libbooksim2.so', 'booksim_lib'), ('libember.so', 'ember_lib')):
        (case_dir / 'libraries' / name).symlink_to(config[key])
    entry = Path(__file__).resolve().with_name('entry.py')
    env = _environment(case_dir, spec, config)
    command = [config['sst_executable'], '--lib-path=' + env['SST_LIB_PATH'],
               '--num_threads=1', str(entry)]
    info = dict(config, family=family, selection=source, dry_run=bool(dry_run),
                external_customized_ember_required=True, entry=str(entry))
    _json(case_dir / 'case.json', dict(spec, runtime=info))
    _json(case_dir / 'command.json', command)
    recorded_env = {k: v for k, v in env.items() if k.startswith(('BOOKSIM_', 'RESEARCH_', 'SST_'))
                    or k in ('HOME', 'TMPDIR', 'PATH', 'PYTHONPATH', 'LD_LIBRARY_PATH')}
    _json(case_dir / 'environment.json', recorded_env)
    (case_dir / 'stdout.log').touch()
    (case_dir / 'stderr.log').touch()
    if not dry_run:
        _prerequisites(config, entry)
    return dict(command=command, env=env, case_dir=case_dir)

def _prerequisites(config, entry):
    required = [entry] + [Path(config[k]) for k in ('sst_executable', 'ember_lib', 'booksim_lib')]
    missing = [str(p) for p in required if not p.is_file() or not os.access(p, os.R_OK)]
    directories = [config['elements_libdir']] + config['python_paths'] + config['ld_library_paths']
    missing += [p for p in directories if not Path(p).is_dir() or not os.access(p, os.R_OK | os.X_OK)]
    if missing:
        raise FileNotFoundError('External customized SST/Ember prerequisites unavailable: '
                                + ', '.join(missing))
    if not os.access(config['sst_executable'], os.X_OK):
        raise PermissionError('sst_executable is not executable: ' + config['sst_executable'])

def _kill_group(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    finally:
        process.wait()


def _wait(process, timeout, cancel):
    deadline = time.monotonic() + timeout
    while True:
        if cancel is not None and cancel.is_set():
            _kill_group(process)
            return None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(process.args, timeout)
        try:
            return process.wait(timeout=min(remaining, 0.1))
        except subprocess.TimeoutExpired:
            continue


def run_case(case_dir: Path, spec: dict, runtime: dict, timeout: float, dry_run: bool = False,
             cancel=None):
    """Return status/error/returncode; timeout kills and reaps the process group."""
    process = None
    result = dict(status='error', error=None, returncode=None)
    try:
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError('timeout must be a positive finite number')
        if cancel is not None and cancel.is_set():
            return dict(status='interrupted', error='campaign interrupted', returncode=None)
        prepared = prepare_case(case_dir, spec, runtime, dry_run)
        if dry_run:
            return dict(status='dry_run', error=None, returncode=None)
        if cancel is not None and cancel.is_set():
            return dict(status='interrupted', error='campaign interrupted', returncode=None)
        directory = prepared['case_dir']
        with (directory / 'stdout.log').open('ab') as out, (directory / 'stderr.log').open('ab') as err:
            process = subprocess.Popen(prepared['command'], cwd=directory, env=prepared['env'],
                                       stdout=out, stderr=err, stdin=subprocess.DEVNULL,
                                       start_new_session=True, shell=False)
            try:
                returncode = _wait(process, timeout, cancel)
                if returncode is None:
                    return dict(status='interrupted', error='campaign interrupted',
                                returncode=process.returncode)
            except subprocess.TimeoutExpired:
                _kill_group(process)
                return dict(status='timeout', error=f'wall timeout after {timeout:g}s',
                            returncode=process.returncode)
        result.update(status='success' if returncode == 0 else 'failed', returncode=returncode,
                      error=None if returncode == 0 else f'SST exited with code {returncode}')
    except Exception as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        if process is not None and process.poll() is None:
            _kill_group(process)
    return result
