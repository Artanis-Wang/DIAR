"""Figure 5: static local/global port classification.
Data: percent per collision type, four scales x 100 permutations, read from
collision_boundary_counts.csv; produce it first with
`python3 collision_boundary_audit.py --full` (about a minute).
"""
from pathlib import Path
import csv
import sys
import matplotlib
matplotlib.use('Agg')
matplotlib.rcParams['pdf.fonttype'] = 42
import matplotlib.pyplot as plt
import numpy as np
_here = Path(__file__).resolve().parent
_counts = _here/'collision_boundary_counts.csv'
if not _counts.exists():
    sys.exit(f'{_counts} not found; run collision_boundary_audit.py --full first')
_scales = [1056, 5256, 16512, 40200]
_audited = {}
for _r in csv.DictReader(open(_counts)):
    _audited[int(_r['N']), _r['type']] = float(_r['percent'])
labels=['000','001','010','011','100','101','110','111']
DATA = [[_audited[_n, _t] for _t in labels] for _n in _scales]
legends=['N = 1,056 (dfly(4,8,4,33))','N = 5,256 (dfly(6,12,6,73))',
         'N = 16,512 (dfly(8,16,8,129))','N = 40,200 (dfly(10,20,10,201))']
fig,ax=plt.subplots(figsize=(10,4.5))
x=np.arange(8); width=.2
for i,(values,label,color) in enumerate(zip(DATA,legends,['skyblue','salmon','dodgerblue','lightgreen'])):
    ax.bar(x+(i-1.5)*width,values,width=width,label=label,color=color,edgecolor='black')
ax.set_xticks(x,labels,fontsize=15)
ax.set_yticks(np.arange(0,22.6,2.5),[f'{v:.1f}' for v in np.arange(0,22.6,2.5)],fontsize=15)
ax.set_ylim(0.0,max(map(max,DATA))*1.05)
ax.set_xlabel('Path Collision Type',fontsize=16)
ax.set_ylabel('Proportion (%)',fontsize=16)
ax.legend(fontsize=14)
ax.grid(axis='y',linestyle='--',alpha=.6)
fig.tight_layout()
output = _here/'fig4.pdf'
fig.savefig(output,format='pdf',dpi=500)
print(f'{output}: ylim={ax.get_ylim()}, size={fig.get_size_inches().tolist()}, bars={len(ax.patches)}')
