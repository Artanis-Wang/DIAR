#!/usr/bin/env python3
"""Figure 7: DIAR almost-minimal usage under PERM.

Input: the fig6_k4_PERM_p1_DIAR curve directory produced by
`scripts/fig6.py` (pass the fig6 results root or the curve directory;
or set FIG7_RESULTS). For each completed sub-threshold point the final
overall `diar_cnt=k ratio` block from the simulator stdout is used
(warmup counts reset; not an intermediate sample).
"""
import csv, os, re, sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
matplotlib.rcParams['pdf.fonttype'] = 42
from matplotlib import pyplot as plt

ROOT = Path(__file__).resolve().parent
if len(sys.argv) > 1:
    base = Path(sys.argv[1])
elif os.environ.get('FIG7_RESULTS'):
    base = Path(os.environ['FIG7_RESULTS'])
else:
    sys.exit('usage: plot.py <fig6-results dir or fig6_k4_PERM_p1_DIAR dir>')
if (base / 'fig6_k4_PERM_p1_DIAR').is_dir():
    base = base / 'fig6_k4_PERM_p1_DIAR'

RX = re.compile(r'diar_cnt=(\d) ratio\s*=\s*([0-9.eE+-]+)%')
rows = []
for d in sorted(base.iterdir()):
    if not d.is_dir():
        continue
    load = float(d.name.split('_', 1)[1])
    if load > 0.65:
        continue  # saturated points beyond the paper's x-range
    hits = RX.findall((d / 'stdout.log').read_text())
    assert len(hits) >= 4, f'no diar_cnt block in {d}'
    final = {int(k): float(v) for k, v in hits[-4:]}
    assert abs(sum(final.values()) - 100) < .01, (d, final)
    rows.append(dict(offered_load=load, pct0=final[0], pct1=final[1],
                     pct2=final[2], pct3=final[3],
                     am_total=final[1] + final[2] + final[3]))
rows.sort(key=lambda r: r['offered_load'])
assert len(rows) == 26, f'expected 26 sub-threshold points, got {len(rows)}'

fields = ['offered_load', 'pct0', 'pct1', 'pct2', 'pct3', 'am_total']
with (ROOT / 'usage.csv').open('w') as f:
    w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
    w.writeheader()
    w.writerows(rows)

fig, ax = plt.subplots(figsize=(15, 5.8))
x = [r['offered_load'] for r in rows]
bottom = [0.0] * len(rows)
for k, color, label in [(1, 'mediumseagreen', '"100"'),
                        (2, 'royalblue', '"001"'), (3, 'red', '"101"')]:
    y = [r[f'pct{k}'] for r in rows]
    ax.bar(x, y, .019, bottom=bottom, color=color, edgecolor='black',
           linewidth=1.2, label=label)
    bottom = [a + b for a, b in zip(bottom, y)]
for s in ('bottom', 'left'):
    ax.spines[s].set_linewidth(5)
for s in ('top', 'right'):
    ax.spines[s].set_visible(False)
ax.set_xlim(0, .68); ax.set_ylim(0, 25)
ax.set_yticks([0, 5, 10, 15, 20, 25])
ax.set_xticks([.1, .2, .3, .4, .5, .6, .65])
ax.tick_params(axis='both', labelsize=27)
ax.set_xlabel('Load (flits/cycle/node)', fontsize=29)
ax.set_ylabel('Almost-minimal\npackets (%)', fontsize=29)
ax.grid(axis='y', alpha=1); ax.set_axisbelow(True)
fig.legend(frameon=False, loc='upper center', bbox_to_anchor=(.5, 1.01),
           ncol=3, fontsize=30, columnspacing=1.6)
plt.subplots_adjust(left=.13, right=.98, top=.83, bottom=.24)
fig.savefig(ROOT / 'figAMusagePERM.pdf', dpi=500)
fig.savefig(ROOT / 'figAMusagePERM.png', dpi=150)
print('peak', max(rows, key=lambda r: r['am_total']))
print('last', rows[-1])
