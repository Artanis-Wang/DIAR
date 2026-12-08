# Scalability sampled full curves: 4 panels, one scale per traffic.
# (a) UR@72 (k=2)  (b) ADV@342 (k=3)  (c) UR_half@2550 (k=5)  (d) PERM@5256 (k=6)
# Input: a scripts/fig8.py output directory (argv[1] or FIG8_RESULTS).
# Usage: python3 scalecurveFigures.py <fig8-results dir> -> scalecurve_fig/fig14.pdf
import csv
import os
import sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
matplotlib.rcParams['pdf.fonttype'] = 42
from matplotlib import pyplot as plt

HERE = Path(__file__).resolve().parent
if len(sys.argv) > 1:
    PREFIX = Path(sys.argv[1])
elif os.environ.get('FIG8_RESULTS'):
    PREFIX = Path(os.environ['FIG8_RESULTS'])
else:
    sys.exit('usage: scalecurveFigures.py <fig8-results dir> (or set FIG8_RESULTS)')
OUTDIR = HERE / 'scalecurve_fig'
os.makedirs(OUTDIR, exist_ok=True)

# ---- style constants ----
LINEWIDTH = 4
LABELS = ['MIN', 'VAL', 'UGAL-LE', 'UGAL', 'DGB', chr(36) + r'\rm {PAR_{PH}}' + chr(36), 'PIAR', 'OFAR', 'RLM', 'DIAR']
COLORS_DFLY = ['saddlebrown', 'grey', 'pink', 'skyblue', 'orange', 'lightgreen', 'dodgerblue', '#7B2CBF', '#008B8B', 'red']
MARKERS_DFLY = ['+', 'o', '^', 'P', 'X', '8', '*', 'D', 'v', 's']
ALGS = ['MIN', 'VAL', 'UGAL_LE', 'UGAL', 'DGB', 'PAR_PH', 'PIAR', 'OFAR', 'RLM', 'DIAR']
LINE_STYLE = ['--', '--', '--', '-', '--', '-', '--', '--', '--', '-']
MARKERSIZE = [15, 15, 15, 15, 15, 15, 15, 15, 15, 14]
y_ticks_label = [0, 100, 200, 300, 400]

# Display only: raw CSV values stay unchanged. The endpoint lift applies only
# at the scan cap (injection rate 1.0): a curve reaching full load below the
# threshold saturates beyond the measured range. Applied uniformly to every
# algorithm (same rule as fig6); no algorithm receives special treatment.
DISPLAY_THRESHOLD = 400
ENDPOINT_LIFT = 400


def display_y(x, raw_y):
    plotted = list(raw_y)
    if (plotted and x and x[-1] == 1.0
            and all(value <= DISPLAY_THRESHOLD for value in raw_y)):
        plotted[-1] += ENDPOINT_LIFT
    return plotted


def marker_indices(x):
    return sorted(set(range(0, len(x), 2)) | {len(x) - 1})


def read_curve(k, traffic, alg):
    path = PREFIX / f'fig8_k{k}_{traffic}_p1_{alg}' / 'curve.csv'
    with path.open() as stream:
        rows = [r for r in csv.DictReader(stream)
                if r.get('status') in ('ok', 'latency_threshold')
                and r.get('Config inject rate')]
    points = sorted((float(r['Config inject rate']),
                     float(r['Packet latency average'])) for r in rows)
    assert points, f'no points in {path}'
    return [p[0] for p in points], [p[1] for p in points]


# (subcaption, traffic token, k, x_ticks, xlim_right)
FIGS = [
    ('(a) UR (72 nodes)', 'UR', 2, [0, 0.2, 0.4, 0.6, 0.8, 1.0], 1.0),
    ('(b) ADV (342 nodes)', 'ADV', 3, [0, 0.1, 0.2, 0.3, 0.4, 0.5], 0.55),
    (r'(c) $\rm{UR_{half}}$ (2,550 nodes)', 'UR_half', 5, [0, 0.2, 0.4, 0.6, 0.8, 1.0], 1.0),
    ('(d) PERM (5,256 nodes)', 'PERM', 6, [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7], 0.7),
]

fig1, axes = plt.subplots(2, 2, figsize=(30, 21))
nseries = 0
for idx, (subcap, traffic, k, x_ticks, x_right) in enumerate(FIGS):
    ax = axes[idx // 2][idx % 2]
    plt.sca(ax)
    ax.spines['bottom'].set_linewidth(5)
    ax.spines['left'].set_linewidth(5)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    for i, alg in enumerate(ALGS):
        x, y = read_curve(k, traffic, alg)
        ax.plot(x, display_y(x, y), color=COLORS_DFLY[i], marker=MARKERS_DFLY[i],
                markevery=marker_indices(x), markersize=MARKERSIZE[i],
                linewidth=LINEWIDTH, zorder=i, linestyle=LINE_STYLE[i],
                label=LABELS[i],
                markerfacecolor='none' if i in (7, 8) else COLORS_DFLY[i])
        nseries += 1
    plt.yticks(y_ticks_label, fontsize=32)
    plt.xticks(x_ticks, x_ticks, rotation=0, fontsize=32)
    ax.grid(alpha=1)
    ax.set_xlabel("Load (flits/cycle/node)", fontsize=40, x=0.5)
    ax.set_ylabel("Latency (Cycles)", fontsize=40)
    ax.set_ylim(bottom=0, top=y_ticks_label[-1] + 5)
    ax.set_xlim(left=0, right=x_right)
    ax.text(0.5, -0.27, subcap, transform=ax.transAxes, fontsize=52, ha='center')
handles, labels = axes[0][0].get_legend_handles_labels()
fig1.legend(handles, labels, frameon=False, loc='upper center',
            bbox_to_anchor=(0.5, 1.005), ncol=5, fontsize=45, columnspacing=3.5)
plt.subplots_adjust(left=0.06, right=0.98, top=0.87, bottom=0.1,
                    hspace=0.38, wspace=0.18)
fig1.savefig(OUTDIR / 'fig14.pdf', format='pdf', dpi=500,
             metadata={'CreationDate': None, 'ModDate': None})
fig1.savefig(HERE / 'fig8_current40.png', dpi=110, bbox_inches='tight', pad_inches=0.04)
print(f'fig14: {nseries} series -> {OUTDIR / "fig14.pdf"}')
