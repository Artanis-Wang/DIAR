# DIAR

Open-source package for the paper's evaluation: two BookSim 2.0
simulator trees (DGB and PIAR lineages, with DIAR, OFAR and RLM added),
per-figure run scripts with CSV export, the customized SST 11.0.0
toolchain sources for the HPC experiments, and the plotting pipelines
for the paper's main figures (Figs. 1 and 5-11).

For a suggested reproduction order, see `scripts/README.md`.

## Layout

- `booksim-main/`, `booksim-piar/` - standalone BookSim 2.0 trees
  (synthetic experiments).
- `sst-main/`, `sst-piar/` - BookSim SST element sources (HPC
  experiments).
- `hpc-toolchain/` - customized SST 11.0.0 core/elements/Ember sources
  and build steps; see `hpc-toolchain/README.md`.
- `scripts/` - build and per-figure runners with CSV export; see
  `scripts/README.md` for all commands.
- `plotting/fig{1,5,...,11}/` - one plotting pipeline per paper figure.
  Synthetic-figure scripts (figs. 6-9) take a runner output directory as
  input (e.g. `python3 plotting/fig6/plot_fig6_combined.py ../fig6-results`).
  The HPC figures take a `scripts/fig10.py` output directory in the same
  way (`plotting/fig10/plot_fig10_native4.py`,
  `plotting/fig11/fig11_native4.py`).
- `PORTING_NOTES.md` - upstream provenance (DGB, PIAR, FOGSim).

## Synthetic experiments (BookSim, no SST needed)

Build both BookSim trees with `python3 scripts/build.py` (C/C++
compiler, GNU make, flex and bison; Python >= 3.9 with
matplotlib/numpy/pypdfium2/pypdf/pillow for plotting). Per-figure run commands and the
CSV layout are documented in `scripts/README.md`.
Figure 5 is a pure static analysis
(`plotting/fig5/collision_boundary_audit.py --full`, then
`plotting/fig5/plot_fig5.py`), and Figure 1 is a
self-contained analytic cost model; neither requires a simulator.

## HPC experiments (SST integration)

Do **not** install the stock SST 11.0.0 release: the HPC stack needs the
customized SST core, elements and Ember whose sources are bundled in
`hpc-toolchain/` (the stock core lacks fields the bundled Merlin reads).
Build that stack and the two BookSim SST elements following
`hpc-toolchain/README.md`, then follow `scripts/README.md`
("HPC: Figure 10").

### Resource requirements

Figure 10 plots the bundled 240-case result table; rerunning all 240 SST
cases is expensive:

- No-background cases (120) are light: roughly a few minutes to ten
  minutes and up to about 2 GB of memory each.
- Mixed-background cases (120) are heavy: budget about 10 GB of peak
  memory per case, and expect a single case to run from several minutes
  up to several hours.
- The runner does not limit memory. Choose `--jobs` no larger than the
  number of CPU cores and such that (number of concurrent cases) x 10 GB
  fits in RAM; otherwise cases may be killed by the OOM killer. For
  example, use `--jobs 20` on a 256 GB server and about `--jobs 2` on a
  32 GB machine.
- Always pass `--timeout 86400`; the default per-case limit of 3600 s
  is too short for mixed-background cases.
- A full 240-case re-run takes roughly one to two days on a server of
  that class (256 GB, tens of cores) and can take several days on a
  personal workstation or laptop.

The tables behind Figures 10 and 11 are bundled in `plotting/fig10/` and
`plotting/fig11/`; both figures can be replotted without rerunning the
experiments (see `scripts/README.md`).

To check an installation quickly, run only the no-background half with
`--backgrounds N`.

## Acknowledgements

This repository builds on three open-source code bases: DGB, PIAR and
FOGSim (see `PORTING_NOTES.md`). We thank their authors for sharing their
implementations with the community; this saved us a great deal of
engineering work and encouraged us to release our own code in turn.

If this repository is useful to you, please cite the DGB (ISCA '22),
PIAR (CLUSTER '25), OFAR (ICPP '12) and RLM (ICPP '13) papers together
with ours.

## Licensing

BookSim 2.0 carries the Stanford license (kept in each tree). The
OFAR/RLM implementations were repaired/adapted from the open-source
FOGSim simulator (GPL-2.0-or-later); upstream notices are preserved and
the adapted components remain under their original licenses. See
`PORTING_NOTES.md` for upstream provenance (DGB, PIAR, FOGSim).
