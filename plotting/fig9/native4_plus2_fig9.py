"""Figure 9: native four-cycle routers, k=6 PERM, 1-flit and 8-flit panels
plus the 8-flit inter-router hop bar.

Input: a scripts/fig9.py output directory (argv[1] or FIG9_RESULTS) with
curve directories fig9_k6_PERM_p{1,8}_{ALG}.
Bars: 8-flit average inter-router hops at the last load immediately before
the first measured latency >400 cycles (independent of display).
"""
import csv
import os
import sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt

HERE = Path(__file__).resolve().parent
if len(sys.argv) > 1:
    PREFIX = Path(sys.argv[1])
elif os.environ.get('FIG9_RESULTS'):
    PREFIX = Path(os.environ['FIG9_RESULTS'])
else:
    sys.exit('usage: native4_plus2_fig9.py <fig9-results dir> (or set FIG9_RESULTS)')

ORDER = ['MIN', 'VAL', 'UGAL_LE', 'UGAL', 'DGB', 'PAR_PH', 'PIAR', 'OFAR', 'RLM', 'DIAR']
LABELS = ['MIN', 'VAL', 'UGAL-LE', 'UGAL', 'DGB', chr(36)+r'\rm {PAR_{PH}}'+chr(36), 'PIAR', 'OFAR', 'RLM', 'DIAR']
COLORS = ['saddlebrown', 'grey', 'pink', 'skyblue', 'orange', 'lightgreen', 'dodgerblue', '#7B2CBF', '#008B8B', 'red']
MARKERS = ['+', 'o', '^', 'P', 'X', '8', '*', 'D', 'v', 's']
STYLES = ['--', '--', '--', '-', '--', '-', '--', '--', '--', '-']
FIGSIZE, WIDTH_RATIOS = (3.5, 1.9), (7, 7, 6)
XLIMS, YLIM = {1: (.2, .65), 8: (.2, .65)}, (100, 400)
STEM = 'native4_plus2_fig9'


def read_curve(packet, alg):
    path = PREFIX / f'fig9_k6_PERM_p{packet}_{alg}' / 'curve.csv'
    with path.open() as stream:
        rows = [r for r in csv.DictReader(stream)
                if r.get('status') in ('ok', 'latency_threshold')
                and r.get('Config inject rate')]
    rows.sort(key=lambda r: float(r['Config inject rate']))
    x = [float(r['Config inject rate']) for r in rows]
    y = [float(r['Packet latency average']) for r in rows]
    hops = [float(r['inter_router_hops']) if r.get('inter_router_hops') else None
            for r in rows]
    return x, y, hops


def visible_marker_indices(x, y, packet):
    visible = [i for i, (px, py) in enumerate(zip(x, y))
               if XLIMS[packet][0] <= px <= XLIMS[packet][1]
               and YLIM[0] <= py <= YLIM[1]]
    assert visible
    return sorted(set(range(0, len(x), 2)) | {len(x)-1, visible[-1]})


def style_axis(ax):
    for side in ('bottom', 'left'):
        ax.spines[side].set_linewidth(.55)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis='both', labelsize=5.5, width=.5, length=2, pad=1.5)
    ax.set_axisbelow(True)


plt.rcParams.update({'font.family': 'DejaVu Sans', 'pdf.fonttype': 42})
fig, axes = plt.subplots(1, 3, figsize=FIGSIZE,
                         gridspec_kw={'width_ratios': WIDTH_RATIOS})
bars = []
for ax, packet in zip(axes[:2], (1, 8)):
    style_axis(ax)
    for i, alg in enumerate(ORDER):
        x, y, hops = read_curve(packet, alg)
        marker_idx = visible_marker_indices(x, y, packet)
        plotted_y = list(y)
        if plotted_y and x[-1] == 1.0 and all(v <= 400 for v in plotted_y):
            plotted_y[-1] += 400
        ax.plot(x, plotted_y, color=COLORS[i], marker=MARKERS[i], markevery=marker_idx,
                markersize=1.5, linewidth=.65, linestyle=STYLES[i],
                label=LABELS[i], zorder=3+i,
                markerfacecolor='none' if alg in ('OFAR', 'RLM') else COLORS[i])
        if packet == 8:
            # bar: last point strictly before the first >400 measurement
            over = [j for j, v in enumerate(y) if v > 400]
            j = (over[0] - 1) if over else len(y) - 1
            assert j >= 0 and hops[j] is not None, (alg, 'no bar point')
            bars.append(hops[j])  # runner exports inter-router hops directly
    ticks = [.2, .3, .4, .5, .6]
    ax.set(xlim=XLIMS[packet], ylim=YLIM, xticks=ticks, yticks=[100, 200, 300, 400])
    ax.set_xlabel('Load (flits/cycle/node)', fontsize=4.3, labelpad=2)
    if packet == 1:
        ax.set_ylabel('Latency (cycles)', fontsize=6, labelpad=2)
    ax.grid(alpha=.4, linewidth=.35)
ax = axes[2]
style_axis(ax)
ax.bar(range(10), bars, width=.8, color=COLORS, edgecolor='black', linewidth=.2)
ax.set(ylim=(0, 6), yticks=[0, 2, 4, 6], xlim=(-.6, 9.6), xticks=[])
ax.grid(axis='y', alpha=.4, linewidth=.35)
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, loc='upper center', bbox_to_anchor=(.5, .92),
           ncol=5, frameon=False, fontsize=6.2, columnspacing=3.3,
           handletextpad=.35, handlelength=1.6, labelspacing=.35)
fig.subplots_adjust(left=.095, right=.985, top=.75, bottom=.24, wspace=.38)
for ax, caption in zip(axes, ('(a) 1-flit packet', '(b) 8-flit packet', '(c) Average hops')):
    box = ax.get_position()
    fig.text((box.x0 + box.x1) / 2, .078, caption, ha='center', fontsize=6.2)
fig.savefig(HERE / f'{STEM}.pdf', dpi=450, metadata={'CreationDate': None, 'ModDate': None})
fig.savefig(HERE / f'{STEM}.png', dpi=300)
print('fig9 saved:', HERE / f'{STEM}.pdf', 'bars',
      [round(b, 3) for b in bars])
