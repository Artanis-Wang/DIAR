"""Figure 10: complete native4 results."""
import csv, math, sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
HERE = Path(__file__).resolve().parent
ALGS = ['MIN','VAL','UGAL','UGAL_LE','PAR_PH','OFAR','RLM','DGB','PIAR','DIAR']
LABELS = ['MIN','VAL','UGAL','UGAL-LE',r'$\mathrm{PAR_{PH}}$','OFAR','RLM','DGB','PIAR','DIAR']
COLORS = ['saddlebrown','grey','skyblue','pink','lightgreen','#7B2CBF','#008B8B','orange','dodgerblue','red']
MOTIFS = ['Allreduce','FFT3D','Stencil5d','Lulesh','LQCD','NASLU']
TICKS = ['Cosmoflow','FFT3D','Stencil5D','Lulesh','LQCD','NASLU']
PANELS = [('linear',False),('random',False),('linear',True),('random',True)]
# Input: optional scripts/fig10.py output directory (or its fig10_final.csv);
# without an argument, the bundled HPC result table is plotted.
if len(sys.argv) > 1:
    SOURCE = Path(sys.argv[1])
    if SOURCE.is_dir(): SOURCE = SOURCE / 'fig10_final.csv'
else:
    SOURCE = HERE / 'fig10_execution_times.csv'
if not SOURCE.is_file():
    sys.exit('usage: plot_fig10_native4.py [<fig10-results dir or fig10_final.csv>]')
data = {}
with SOURCE.open() as f:
    for r in csv.DictReader(f):
        if r.get('status', 'success') != 'success': continue
        value = float(r['execution_time_us'])
        assert math.isfinite(value) and value > 0
        data[r['placement'], r['background'] == 'E', r['motif'], r['algorithm']] = value
missing = [(p, 'E' if b else 'N', m, a) for p, b in PANELS for m in MOTIFS for a in ALGS
           if (p, b, m, a) not in data]
if missing:
    sys.exit(f'{SOURCE}: {len(missing)} of 240 cases missing or unsuccessful, '
             f'first: {missing[0]}; Figure 10 needs the full matrix.')
print('Source:', SOURCE)
bars = []
for placement, background in PANELS:
    bars.append([[data[placement, False, m, a] / data[placement, True, m, a] if background
                  else data['linear', False, m, 'UGAL'] / data[placement, False, m, a]
                  for m in MOTIFS] for a in ALGS])
retmin = min(v for panel in bars[2:] for row in panel for v in row)
perfmin = min(v for panel in bars[:2] for row in panel for v in row)
print('Validated 240 final results; min noBG normalized:', perfmin, 'min retained:', retmin)
assert min(perfmin, retmin) > .4, 'Adjust axes to avoid clipping'
plt.rcParams.update({'font.family':'DejaVu Sans', 'pdf.fonttype':42})
fig, axes = plt.subplots(2, 2, figsize=(30, 11))
width = .078
for k, (ax, (placement, background)) in enumerate(zip(axes.flat, PANELS)):
    for side in ('left','bottom'): ax.spines[side].set_linewidth(4)
    for side in ('top','right'): ax.spines[side].set_visible(False)
    for i, (label, color) in enumerate(zip(LABELS, COLORS)):
        ax.bar([x + (i-4.5)*width for x in range(6)], bars[k][i], width=width,
               color=color, edgecolor='black', linewidth=1.2, label=label if k == 0 else None, zorder=3)
    ax.axhline(1, color='black', linestyle='--', linewidth=2, alpha=.6, zorder=2)
    ax.set_xticks(range(6)); ax.set_xticklabels(TICKS, fontsize=30)
    ax.tick_params(axis='y', labelsize=30)
    ymax = 1.05 if background else max(v for panel in bars[:2] for row in panel for v in row)*1.06
    ax.set_ylim(.4, ymax)
    ax.set_ylabel('Retained Perf.' if background else 'Norm. Perf.', fontsize=32)
    ax.grid(axis='y', alpha=.6, zorder=0)
    title = f'({"abcd"[k]}) {placement.capitalize()} placement'
    title += ': perf. retained under background' if background else ', no background'
    ax.set_xlabel(title, fontsize=34, labelpad=6); ax.set_xlim(-.5, 5.5)
fig.subplots_adjust(left=.05, right=.99, top=.91, bottom=.11, hspace=.52, wspace=.14)
fig.legend(frameon=False, loc='upper center', bbox_to_anchor=(.5, 1.01), ncol=10,
           fontsize=36, columnspacing=.85, handlelength=1.5)
# Explicitly include long panel labels; tight bbox may underestimate their width.
from matplotlib.transforms import Bbox
fig.canvas.draw()
renderer = fig.canvas.get_renderer()
label_boxes = [ax.xaxis.label.get_window_extent(renderer).transformed(fig.dpi_scale_trans.inverted())
               for ax in axes.flat]
export_box = Bbox.union([fig.get_tightbbox(renderer), *label_boxes]).padded(.15)
fig.savefig(HERE / 'figHPC.pdf', dpi=500, bbox_inches=export_box)
fig.savefig(HERE / 'figHPC.png', dpi=120, bbox_inches=export_box)
print('Wrote figHPC.pdf/png; 4 panels x 6 workloads x 10 algorithms')
