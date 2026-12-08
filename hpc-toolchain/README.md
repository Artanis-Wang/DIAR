# HPC Toolchain (SST 11.0.0, customized)

The HPC experiments (Figures 10-11) run BookSim as an SST network element
inside SST 11.0.0 with a customized Ember. This directory bundles every
customized source needed to build that stack.

Contents:

- `sst-core-src.tar.gz` — customized SST Core 11.0.0. **Required**: the
  bundled Elements tree (its Merlin) reads two fields added to
  `interfaces/simpleNetwork.h` (`num_hops`, `adp_routed`), so it will not
  build against the stock v11.0.0 core. (The paper's HPC runs replace the
  Merlin routers with the BookSim component; these two fields are a build
  dependency, not part of the paper's data path.)
- `sst-elements-src.tar.gz` — SST Elements 11.0.0 source matching the
  core above.
- `preflight.sh` — checks the host for compilers, MPI, autotools, Python
  headers and resources before building.
- `build-all.sh` — one-command build of the whole stack (see below).
- `build-booksim-element.py` — direct-compile script for the BookSim SST
  element (`../sst-main`, `../sst-piar`); used by `build-all.sh`, step 4.
- `ember-foreground/` — customized Ember sources providing scientific-rank
  timing, the foreground-completion stop (`foreground_stop.cc`) and the
  `WindowedPermutation` motif. Copied over sst-elements'
  `src/sst/elements/ember/` before building elements; the two new
  translation units must also be added to the build list (see below).

Build order (tested with GCC and OpenMPI 4.0.5; Python >= 3.6 for SST;
autoconf/automake/libtool for the `autogen.sh` step):

### One-command path

```sh
./preflight.sh                       # checks compilers, MPI, autotools, python3-dev, resources
./build-all.sh --prefix $HOME/diar-sst [--jobs N]
```

`build-all.sh` performs every step below under `--prefix` (the repository
is not modified) and writes `$PREFIX/hpc-runtime.json`. About 10 minutes
with 32 cores (roughly an hour on 4). SST 11.0.0 needs Python 3.6-3.10
(not 3.11+); on hosts whose default python3 is newer, pass
`--python-config` of a 3.10 install. Then:

```sh
python3 scripts/fig10.py --runtime $HOME/diar-sst/hpc-runtime.json --output <new-dir> --jobs <N> --timeout 86400
```

### Manual path (what the script does)

```sh
# 1. OpenMPI 4.0.5 (or use an existing install)
# 2. Customized SST core (extracts to sst-core/)
tar xf sst-core-src.tar.gz && cd sst-core
./configure --prefix=$SST_PREFIX --with-python=$(which python3-config)
make -j && make install
#    (--with-python must point at python3-config, not the python3 binary.)
# 3. Elements with the customized Ember (extracts to sst-elements/)
tar xf sst-elements-src.tar.gz && cd sst-elements
cp -r ../ember-foreground/* src/sst/elements/ember/
# Two translation units are NEW (absent from the stock build lists):
# append foreground_stop.cc and mpi/motifs/emberwindowedpermutation.cc
# to libember_la_SOURCES in src/sst/elements/ember/Makefile.am, then
# regenerate the build system before configuring:
./autogen.sh
./configure --prefix=$SST_PREFIX --with-sst-core=$SST_PREFIX \
            --with-python=$(which python3-config)
make -j && make install
# 4. BookSim SST elements (../sst-main and ../sst-piar ship only a
#    Makefile.am, no configure script). Use the bundled direct-compile
#    script; it reads the Makefile.am source list, adds the pre-generated
#    flex/bison parser (src/lex.yy.c, src/y.tab.c), the per-tree include
#    directories, and links with -shared -fPIC.
#    Paper HPC configuration = native four-cycle routers (no SINGLE_CYCLE):
python3 build-booksim-element.py ../sst-main DGB_ON $OUT/bs-main/libbooksim2.so \
        --sst-config $SST_PREFIX/bin/sst-config
python3 build-booksim-element.py ../sst-piar ""     $OUT/bs-piar/libbooksim2.so \
        --sst-config $SST_PREFIX/bin/sst-config
#    (Single-cycle variants, for the synthetic configuration only:
#     defines "SINGLE_CYCLE,DGB_ON" for main and "SINGLE_CYCLE" for piar.)
```

Then copy `scripts/hpc-runtime.example.json`, point its entries at
your installs, and follow `scripts/README.md` ("HPC: Figure 10").
A single machine needs only one core + one elements install: point both
`families.main` and `families.piar` at the same `sst_executable`,
`elements_libdir` and `ember_lib`, and only `booksim_lib` differs
(`bs-main` vs `bs-piar`).
Use `--timeout 86400` for full-matrix runs; mixed-background cases can
take up to several hours each and need about 10 GB of peak memory per
concurrent case (see "Resource requirements" in the top-level `README.md`).
