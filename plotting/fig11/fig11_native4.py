"""Figure 11: native4 DIAR delivered job0 packet-tail counters only."""
import csv, sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
matplotlib.rcParams['pdf.fonttype'] = 42
from matplotlib import pyplot as plt
HERE = Path(__file__).resolve().parent
MOTIFS = ['Allreduce', 'FFT3D', 'Stencil5d', 'Lulesh', 'LQCD', 'NASLU']
LABELS = ['CF', 'FFT3D', 'S5D', 'Lulesh', 'LQCD', 'NASLU']
GROUPS = [('linear', 'null', 'Linear'), ('random', 'null', 'Random'),
          ('linear', 'E', 'Linear+Noise'), ('random', 'E', 'Random+Noise')]
# Input: optional scripts/fig10.py output directory (or its fig10_final.csv)
# containing the 24 DIAR cases; without an argument, the bundled counter
# table is plotted.
data, rows = {}, []
if len(sys.argv) > 1:
    SOURCE = Path(sys.argv[1])
    if SOURCE.is_dir(): SOURCE = SOURCE / 'fig10_final.csv'
    if not SOURCE.is_file():
        sys.exit(f'{SOURCE}: not found')
    found = {}
    with SOURCE.open() as stream:
        for r in csv.DictReader(stream):
            if r['algorithm'] == 'DIAR' and r['status'] == 'success':
                found[r['motif'], r['placement'], 'E' if r['background'] == 'E' else 'null'] = r
    for placement, bg, _ in GROUPS:
        for motif in MOTIFS:
            if (motif, placement, bg) not in found:
                sys.exit(f'{SOURCE}: no successful DIAR case for {motif}/{placement}/'
                         f'{"E" if bg == "E" else "N"}; Figure 11 needs all 24 DIAR cases.')
            counts = {k: int(found[motif, placement, bg][f'count{k}_job0']) for k in range(4)}
            total = sum(counts.values())
            assert total > 0
            pct = [100 * counts[k] / total for k in (1, 2, 3)]
            data[motif, placement, bg] = pct
            rows.append(dict(motif=motif, placement=placement, background=bg,
                **{f'count{k}_job0': counts[k] for k in range(4)}, total_job0=total,
                **{f'pct{k}_job0': pct[k-1] for k in (1, 2, 3)}, almost_minimal_pct=sum(pct)))
    with (HERE / 'fig11_native4.csv').open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
else:
    SOURCE = HERE / 'fig11_native4.csv'
    if not SOURCE.is_file():
        sys.exit('usage: fig11_native4.py [<fig10-results dir or fig10_final.csv>]')
    with SOURCE.open() as stream:
        for r in csv.DictReader(stream):
            bg = 'E' if r['background'] == 'E' else 'null'
            data[r['motif'], r['placement'], bg] = [float(r[f'pct{k}_job0']) for k in (1, 2, 3)]
            rows.append(r)
print('Source:', SOURCE)
xs, segments, ticks, centers = [], [[], [], []], [], []
x = 0.0
for placement, bg, label in GROUPS:
    start = x
    for motif, tick in zip(MOTIFS, LABELS):
        xs.append(x); ticks.append(tick)
        for segment, value in zip(segments, data[motif, placement, bg]): segment.append(value)
        x += 1
    centers.append(((start + x - 1) / 2, label)); x += 1.6
fig, ax = plt.subplots(figsize=(15, 8))
for side in ('bottom', 'left'): ax.spines[side].set_linewidth(5)
for side in ('top', 'right'): ax.spines[side].set_visible(False)
bottom = [0.0] * len(xs)
for values, color, label in zip(segments, ('mediumseagreen', 'royalblue', 'red'), ('"100"', '"001"', '"101"')):
    ax.bar(xs, values, .62, bottom=bottom, color=color, edgecolor='black', linewidth=1.2, label=label)
    bottom = [a + b for a, b in zip(bottom, values)]
ax.set_xticks(xs); ax.set_xticklabels(ticks, fontsize=22, rotation=90)
for cx, label in centers:
    ax.text(cx, -.27, label, transform=ax.get_xaxis_transform(), fontsize=27, ha='center')
ax.tick_params(axis='y', labelsize=30)
ax.set_ylabel('Almost-minimal packets (%)', fontsize=31)
ax.grid(axis='y', alpha=1); ax.set_axisbelow(True)
ax.set_xlim(-.9, xs[-1] + .9)
assert max(bottom) < 40, '40% axis would clip data'
ax.set_ylim(0, 40)
fig.legend(frameon=False, loc='upper center', bbox_to_anchor=(.5, 1.02), ncol=3, fontsize=30, columnspacing=1.6)
plt.subplots_adjust(left=.09, right=.98, top=.88, bottom=.21)
fig.savefig(HERE / 'figAMusage.pdf', dpi=500)
fig.savefig(HERE / 'figAMusage.png', dpi=150)
print('Validated 24 successful native4 cases; job0 only; max stacked percent:', max(bottom))
for row in rows: print(row['background'], row['placement'], row['motif'], round(float(row['almost_minimal_pct']), 3))
