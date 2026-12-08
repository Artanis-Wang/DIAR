#!/usr/bin/env python3
"""Build the BookSim SST element (libbooksim2.so) from ../sst-main or ../sst-piar
without autotools.

    python3 build-booksim-element.py <tree> <defines> <out.so> [--sst-config PATH] [--jobs N]

  <tree>      path to sst-main or sst-piar
  <defines>   comma-separated preprocessor symbols, or "" for none:
                main,  native4 (paper HPC):  DGB_ON
                piar,  native4 (paper HPC):  ""
                main,  single-cycle:         SINGLE_CYCLE,DGB_ON
                piar,  single-cycle:         SINGLE_CYCLE
  <out.so>    output shared object

Source list: every .cpp/.cc named in <tree>/Makefile.am plus src/lex.yy.c and
src/y.tab.c (the pre-generated flex/bison parser used by config_utils.cpp).
Compiler flags come from `sst-config --ELEMENT_CXXFLAGS`; the link step uses
`-shared -fPIC` (sst-config's ELEMENT_LDFLAGS are macOS-specific).
"""
import argparse, os, re, shlex, subprocess, sys
from concurrent.futures import ThreadPoolExecutor


def run(cmd):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode:
        sys.stderr.write(' '.join(shlex.quote(c) for c in cmd) + '\n' + r.stdout)
        raise SystemExit(r.returncode)
    return r.stdout


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('tree'); p.add_argument('defines'); p.add_argument('out')
    p.add_argument('--sst-config', default='sst-config', help='sst-config of the customized SST core')
    p.add_argument('--jobs', type=int, default=os.cpu_count() or 4)
    p.add_argument('--cxx', default=os.environ.get('CXX', 'g++'))
    a = p.parse_args()

    tree = os.path.abspath(a.tree)
    am = open(os.path.join(tree, 'Makefile.am')).read()
    body = am[am.index('libbooksim2_la_SOURCES'):]
    srcs = [s for s in re.findall(r'[\w./-]+\.(?:cpp|cc)', body) if not s.endswith(('.hpp', '.h'))]
    srcs = list(dict.fromkeys(srcs))
    for extra in ('src/lex.yy.c', 'src/y.tab.c'):
        if os.path.exists(os.path.join(tree, extra)) and extra not in srcs:
            srcs.append(extra)
    missing = [s for s in srcs if not os.path.exists(os.path.join(tree, s))]
    if missing:
        raise SystemExit(f'sources listed in Makefile.am but absent: {missing}')

    cxxflags = shlex.split(run([a.sst_config, '--ELEMENT_CXXFLAGS']).strip())
    prefix = run([a.sst_config, '--prefix']).strip()
    incs = ['-I' + os.path.join(prefix, 'include', 'sst', 'core'),   # sst_config.h
            '-I' + tree, '-I' + os.path.join(tree, 'src')]
    for sub in ('allocators', 'arbiters', 'learning', 'networks', 'power', 'routers'):
        d = os.path.join(tree, 'src', sub)
        if os.path.isdir(d):
            incs.append('-I' + d)
    defs = ['-D' + d.strip() for d in a.defines.split(',') if d.strip()]

    build = os.path.abspath(a.out) + '.objs'
    os.makedirs(build, exist_ok=True)

    def compile_one(src):
        obj = os.path.join(build, src.replace('/', '__') + '.o')
        cmd = [a.cxx] + cxxflags + ['-fPIC', '-DPIC', '-O2', '-g'] + incs + defs + ['-c', os.path.join(tree, src), '-o', obj]
        if src.endswith('.c'):
            cmd.insert(1, '-x'); cmd.insert(2, 'c++')
        run(cmd)
        return obj

    with ThreadPoolExecutor(a.jobs) as ex:
        objs = list(ex.map(compile_one, srcs))
    run([a.cxx, '-shared', '-fPIC', '-Wl,-soname,libbooksim2.so', '-o', os.path.abspath(a.out)] + objs)
    print(f'built {a.out}: {len(objs)} objects, defines={defs or "none"}')


if __name__ == '__main__':
    main()
