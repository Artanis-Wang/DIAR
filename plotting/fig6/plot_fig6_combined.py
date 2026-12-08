from pathlib import Path
import csv, hashlib, json, os, sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).resolve().parent/'output'
OUT.mkdir(exist_ok=True)
# Point FIG6_RESULTS (or argv[1]) at a scripts/fig6.py output directory.
if len(sys.argv)>1: DATA=Path(sys.argv[1])
elif os.environ.get('FIG6_RESULTS'): DATA=Path(os.environ['FIG6_RESULTS'])
else: sys.exit('usage: plot_fig6_combined.py <fig6-results dir> (or set FIG6_RESULTS)')
ALGS=['min','valn','UGAL_LE','ugal','dgb','PAR_W2L_avg_offset','PIAR','ofar_6vc','rlm','diar_25']
RUN_ALG={'min':'MIN','valn':'VAL','UGAL_LE':'UGAL_LE','ugal':'UGAL','dgb':'DGB',
 'PAR_W2L_avg_offset':'PAR_PH','PIAR':'PIAR','ofar_6vc':'OFAR','rlm':'RLM','diar_25':'DIAR'}
RUN_PAT={'uniform':'UR','bad_dragon':'ADV','randperm':'PERM','uniform_half':'UR_half',
 'mixed_1_50%':'UR_PERM','mixed_0_50%':'UR_ADV'}
def curve_rows(traffic,alg):
    path=DATA/f'fig6_k4_{RUN_PAT[traffic]}_p1_{RUN_ALG[alg]}'/'curve.csv'
    with path.open() as f:
        rows=[r for r in csv.DictReader(f)
              if r.get('status') in ('ok','latency_threshold') and r.get('Config inject rate')]
    return path,rows
LABELS=['MIN','VAL','UGAL-LE','UGAL','DGB',r'$\mathrm{PAR_{PH}}$','PIAR','OFAR','RLM','DIAR']
COLORS=['saddlebrown','grey','pink','skyblue','orange','lightgreen','dodgerblue','#7B2CBF','#008B8B','red']
MARKERS=['','o','^','P','X','8','*','D','v','s']
STYLES=['--','--','--','-','--','-','--','--','--','-']
PANELS=[('uniform','(a) Uniform Random',1.0),('bad_dragon','(b) Adversarial',.55),
 ('randperm','(c) Random Permutation',.7),('uniform_half',r'(d) $\mathrm{UR_{half}}$',1.0),
 ('mixed_1_50%','(e) Mixed (50% UR + 50% PERM)',.8),('mixed_0_50%','(f) Mixed (50% UR + 50% ADV)',.7)]
# Match allFigures.py: display-only endpoint clipping, never rewrite CSV data.
def plotting_values(rows):
    x=[float(r['Config inject rate']) for r in rows]
    y=[float(r['Packet latency average']) for r in rows]
    for i in range(len(x)-1):
        if x[i] > x[i+1]:
            x[i],x[i+1]=x[i+1],x[i]
            y[i],y[i+1]=y[i+1],y[i]
        if y[-1] > 400:
            break
    raw_last=y[-1]
    # Endpoint lift only at the scan cap (injection rate 1.0): a curve that
    # reaches full load below 400 cycles saturates beyond the measured range.
    # Curves ending at a measured >400 point are drawn as-is.
    # The rule is applied uniformly to every algorithm (in panel (d) UR_half it
    # fires for both DIAR and PIAR); no algorithm receives special treatment.
    # The paper's in-text throughput ratios for such curves use the last grid
    # point below the cap (0.975), not 1.0.
    if y[-1] < 400 and x[-1] == 1.0:
        y[-1] += 400
    return x,y,raw_last
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':28,'pdf.fonttype':42})
fig,axes=plt.subplots(2,3,figsize=(30,15))
manifest=[]
for ax,(traffic,title,xmax) in zip(axes.flat,PANELS):
    for i,alg in enumerate(ALGS):
        path,rows=curve_rows(traffic,alg)
        x,y,raw_last=plotting_values(rows)
        # Keep sparse markers, but always mark the measured boundary and endpoint.
        marker_indices=set(range(0,len(x),2)) | {len(x)-1}
        qualified=[float(r['Config inject rate']) for r in rows
                   if float(r['Packet latency average'])<=400]
        if qualified:
            boundary_load=max(qualified)
            marker_indices.update(j for j,load in enumerate(x) if load==boundary_load)
        # Retain the last visible point too.
        visible=[j for j in range(len(x)) if 0<=x[j]<=xmax and 0<=y[j]<=405]
        if visible:
            marker_indices.add(max(visible,key=lambda j:x[j]))
        ax.plot(x,y,color=COLORS[i],marker=MARKERS[i],linestyle=STYLES[i],
                linewidth=3 if alg=='diar_25' else 2.5,markersize=10,markevery=sorted(marker_indices),
                markerfacecolor='none' if alg in ('ofar_6vc','rlm') else COLORS[i],
                markeredgewidth=1.5,zorder=i+2,label=LABELS[i])
        entry={'panel':title,'algorithm':alg,'path':str(path),'rows':len(rows),
                         'raw_last_latency':raw_last,'display_last_latency':y[-1],
                         'display_rule':'adjacent swaps; +400 lift only when the curve ends below 400 at injection rate 1.0; applied uniformly to every algorithm',
                         'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        if y[-1]!=raw_last:
            entry['paper_throughput_note']=('Display-only lift; the paper\'s in-text throughput '
                'ratios for this curve use the last grid point below the cap (0.975), not 1.0.')
        manifest.append(entry)
    ax.set_xlim(0,xmax); ax.set_ylim(0,405); ax.set_yticks([0,100,200,300,400])
    ax.set_xticks([j/10 for j in range(round(xmax*10)+1)] if xmax<1 else [0,.2,.4,.6,.8,1])
    ax.xaxis.set_major_formatter(FuncFormatter(lambda value, pos: '0' if abs(value)<1e-12 else f'{value:.1f}'))
    ax.set_xlabel('Load (flits/cycle/node)',fontsize=28,labelpad=12)
    ax.set_ylabel('Latency (Cycles)',fontsize=32,labelpad=10)
    ax.text(.5,-.26,title,transform=ax.transAxes,ha='center',va='top',fontsize=34)
    ax.grid(alpha=1,linewidth=.8); ax.set_axisbelow(True)
    for side in ('top','right'): ax.spines[side].set_visible(False)
    for side in ('left','bottom'): ax.spines[side].set_linewidth(3)
handles,labels=axes[0,0].get_legend_handles_labels()
# Single-row legend: MIN VAL UGAL UGAL-LE PAR_PH OFAR RLM DGB PIAR DIAR.
order=[0,1,3,2,5,7,8,4,6,9]
fig.legend([handles[i] for i in order],[labels[i] for i in order],loc='upper center',
           bbox_to_anchor=(.51,.985),ncol=10,frameon=False,fontsize=34,handlelength=2.0,columnspacing=.85)
fig.subplots_adjust(left=.065,right=.99,bottom=.145,top=.905,wspace=.30,hspace=.4)
fig.savefig(OUT/'fig6_combined.png',dpi=110,bbox_inches='tight',pad_inches=.04)
fig.savefig(OUT/'fig6_combined.pdf',bbox_inches='tight',pad_inches=.04)
(OUT/'fig6_combined_data_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('SAVED',OUT/'fig6_combined.pdf','panels',len(axes.flat),'curves',len(manifest))
