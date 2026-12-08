# DIAR Randperm almost-minimal usage

`diar` routing; 1056 endpoints, seed=perm_seed=0, T=25.
Scan: configured injection .025 to .650, step .025. Latency-mode, release-built binary.
Counted categories: diar_cnt1 source-only (100), cnt2 destination-only (001), cnt3 both (101).
Denominator: all recorded packets fully retired in traffic class0, including global-nonminimal packets.
Warmup counts are reset. Ratios are final overall percentages, not intermediate sample output.
No renormalization over detour packets; no same-group exclusion; cnt0 is NOT synonymous with MIN.
No claim that usage fractions measure the fraction of all congestion events or prove benefit per detour.

Regenerate: run the Figure-6 sweep (or just its DIAR/PERM curve:
`python3 scripts/fig6.py ... --algorithms DIAR --patterns PERM --step 0.025`),
then `python3 plot.py <fig6-results dir>`. The script parses the final
`diar_cnt=k ratio` block from each sub-threshold point's stdout and
writes `usage.csv` plus the PNG/PDF in this directory.
