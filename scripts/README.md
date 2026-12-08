# Reproduction scripts

Run these commands from the DIAR repository root. Python 3 uses only its standard library.
Builds need a C/C++ compiler, GNU make, flex and bison. Build and result directories must be outside this repository.

## Suggested reproduction order

1. Figures 1 and 5 (minutes): analytic cost model and static analysis; no
   simulator.
2. Figure 6: `python3 scripts/fig6.py --build-dir ../diar-build
   --output ../fig6-results --step 0.025 --jobs 60`. Its PERM runs also
   supply the data for Figure 7.
3. Figures 8 and 9: `scripts/fig8.py` and `scripts/fig9.py` with `--jobs 20`.
   The first two Figure-8 panels are fast; the 5,256-node panels dominate.
4. Optional half-step refinement (for Figures 6 and 8 that match the paper
   exactly): after Figures 6 and 8, run `python3 scripts/run_half_steps.py
   --build-dir ../diar-build --output ../half-steps --figure 6 --figure 8`
   (the helper contains the full list; `--list` prints it; `--jobs`
   defaults to 60). The uniform-grid figures differ only slightly, and all
   conclusions hold.
5. Figure 10: `python3 scripts/fig10.py --runtime ../hpc-runtime.json
   --output ../fig10-results --timeout 86400` with `--jobs` chosen from RAM:
   about 10 GB per concurrent mixed-background case (about 20 on a 256 GB
   server; up to 60 only on a much larger machine). Its DIAR runs also
   supply the data for Figure 11.

## Synthetic experiments

```sh
python3 scripts/build.py --output ../diar-build --mode all --jobs 8
python3 scripts/fig6.py --build-dir ../diar-build --output ../fig6-results --step 0.025 --jobs 60
python3 scripts/fig8.py --build-dir ../diar-build --output ../fig8-results --step 0.025 --jobs 20
python3 scripts/fig9.py --build-dir ../diar-build --output ../fig9-results --step 0.025 --jobs 20
```

Figure 6 has 60 curves (10 algorithms × 6 patterns); Figure 8 has 40; Figure 9 has 20.
Each worker runs one curve, launching one simulator at a time. `--jobs` is capped at 60.
`--timeout` is the per-point wall-clock limit in seconds (default 86400 for
the synthetic runners; the HPC runner defaults to 3600, see below).
Use `--algorithms DIAR,RLM` or `--patterns PERM` to select curves.
A new or empty output directory is required; existing measurements are never silently reused.

The first measured average packet latency above 400 cycles is retained and ends the curve.
The runners sweep the uniform 0.025 grid. The paper's campaigns additionally
measured half-step (0.0125) midpoints on some curves (some baselines in
Figures 6 and 8, and DIAR in Figure 8). A uniform-grid rerun reproduces the
figures with only slight differences, and all conclusions hold. To match the
paper exactly, run the optional helper
`python3 scripts/run_half_steps.py --build-dir <build> --output <dir> [--figure 6|8]`;
it contains the full list of points, runs them as single-load measurements,
and skips points already present. `--list` prints the list.
`scan_cap` means the requested maximum load was reached without crossing that threshold; it is not an exact saturation measurement.
Timeouts, missing statistics and parse errors are reported separately and cause a nonzero runner exit.
PIAR, PAR_PH and UGAL-LE retain the upstream mappings using 3, 4 and 3 global VC IDs respectively;
these are sets of usable IDs, not the number of global hops per packet.

Results are CSV: each curve has `curve.csv`; the run root has `points.csv` and `curves.csv`.
Each point also retains `native.csv`, the exact configuration and raw stdout for verification.
Native columns are preserved, including `diar_cnt=0..3 ratio` (percentages) for Figure 7 from DIAR's Figure 6 runs.
The normalized `inter_router_hops` subtracts one from main-backend raw hops, but not from PIAR-backend raw hops.
Figure 9 uses a separate native-four-cycle build: the IQ-router pipeline runs its
native four stages instead of the single-cycle configuration used for Figures 6/8.
With internal speedup 4, these four stages advance in internal (speedup-accelerated)
cycles; to model the router's four-cycle delay at network-cycle granularity, the
link latencies are raised by two cycles, from 10/100 to 12/102 (local/global).
Figure 9 buffers are 40/264; Figures 6/8 use the single-cycle build, speedup 2,
buffers 32/256 and link delays 10/100.
DIAR uses T25; OFAR/RLM use 90/45, with the final RLM FOG-strict port selection.

## HPC: Figure 10 (also supplies Figure 11 statistics)

The HPC runs use the same native-four-cycle configuration (link delays 12/102).
**Do not install the stock SST 11.0.0 release.** The customized SST sources are
bundled in `hpc-toolchain/` at the repository root: a customized sst-core 11.0.0
(required — the stock core lacks the simpleNetwork fields the bundled Merlin
reads), the matching sst-elements, and the customized Ember tree providing
scientific-rank timing, the foreground-completion stop and the
WindowedPermutation motif. Build that stack and the two BookSim element
libraries (`sst-main`, `sst-piar`, native four-cycle variant) following
`hpc-toolchain/README.md`. The sources derive from the upstream
[SST Core](https://github.com/sstsimulator/sst-core/releases/tag/v11.0.0_Final) and
[SST Elements](https://github.com/sstsimulator/sst-elements/releases/tag/v11.0.0_Final) 11.0.0 releases.
`scripts/build.py` builds standalone BookSim only; it does not build these SST libraries.
`hpc-toolchain/build-all.sh` writes a ready-to-use `hpc-runtime.json` into its install prefix; for a manual install, copy `scripts/hpc-runtime.example.json` outside the repository and fill in the actual runtime/library paths.
Different runtime entries can select main, PIAR and DIAR-T25 libraries without renaming algorithms;
DIAR's T=25 is injected by the runner via `BOOKSIM_DIAR_TH`, so a separate DIAR entry is optional.
Note: the shipped `sst-*/src` Makefile.am carries `-D SINGLE_CYCLE`; the paper's HPC/native4 element builds remove this flag (`hpc-toolchain/build-booksim-element.py` sets the defines explicitly, so no manual edit is needed).

```sh
python3 scripts/fig10.py --runtime ../hpc-runtime.json --output ../fig10-results --jobs 20 --timeout 86400
```

The bundled result tables replot both HPC figures without rerunning:
`plotting/fig10/fig10_execution_times.csv` holds the 240 execution times
and `plotting/fig11/fig11_native4.csv` the 24 DIAR job0 counter cases.

```sh
python3 plotting/fig10/plot_fig10_native4.py
python3 plotting/fig11/fig11_native4.py
```

Mixed-background cases can run for up to several hours each and exceed the
HPC runner's default 3600 s per-case wall limit; pass `--timeout 86400` (or
higher) for full-matrix runs. Budget about 10 GB of peak memory per concurrent
mixed-background case when choosing `--jobs` (`--jobs 20` assumes a 256 GB
server); see "Resource requirements" in the top-level `README.md`.

The full matrix has 240 cases: 10 algorithms × 6 motifs × 2 placements × N/E.
`fig10_final.csv` contains validated scientific execution time and DIAR job0 path counts for Figure 11.
Execution time is `(max scientific stop - min scientific start) / 1000` in microseconds, not SST total time.
The four path counts measure packets delivered before foreground completion, not a drained network.
Missing counters for other backends remain empty. Failed cases have explicit status and no fabricated timing.
Raw rank `.stats`, logs and completion receipts remain alongside CSV for diagnosis; they are not publication artifacts.

Both HPC plotters read `fig10_final.csv` from the runner output directory:

```sh
python3 plotting/fig10/plot_fig10_native4.py ../fig10-results
python3 plotting/fig11/fig11_native4.py ../fig10-results
```

Figure 10 needs all 240 cases and Figure 11 the 24 DIAR cases; both stop with a message if cases are missing.
