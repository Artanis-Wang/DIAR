from pathlib import Path
import csv
import matplotlib
matplotlib.use('Agg')
matplotlib.rcParams['pdf.fonttype'] = 42
from matplotlib import pyplot as plt
import numpy as np
HERE = Path(__file__).resolve().parent

# Accounting convention: the curves use an idealized closed form for balanced
# Dragonflies parameterized by a nominal radix k (a=k/2, p=h=k/4). The actual
# port count of such a router is p+(a-1)+h = k-1, which is always odd because
# the fully connected group contributes a-1 local ports. The paper's Sec. VI
# figures for the evaluated 1,056-node network use the network-exact
# parameters (a-1=7 local ports, g=ah+1=33 groups) instead, e.g. UGAL-LE
# 16.5 KB = g*a*62.5 B = 33*8*62.5, versus the k=16 closed-form point
# a^2*h*62.5 B = 16 KB; the PIAR pair (204 B vs 184 B) differs likewise.
# The DGB figure (9.3 kB) is the value reported for the same 1,056-node
# Dragonfly in the DGB paper. The two conventions coexist by design; neither
# replaces the other.

def dgb_cost(k):
    return (k/2)*(k/4)*(k/2)*(3*k/4-1)*3+(k/4)*25+(k/2)*2.5

def piar_cost(k):
    return (k*k/8)*2+(k/4)*25+(k/2)*2.5

def diar_cost(k):
    return (k/4)*25

def par_ph_cost(k):
    return (k/4)*25+(k/2)*2.5

def ugal_le_cost(k):
    return (k/2)*(k/4)*(k/2)*62.5

# OFAR/RLM: local/global candidate storage provisioned separately.
# Two fields (port, VC), each estimated at 2B; not simulator sizeof(int).
def ofar_cost(k):
    return 2*2*((k/2-1)+k/4)

k_values = np.arange(16, 129, 16)
xs = np.arange(len(k_values))
labels = ['UGAL-LE', 'PAR_PH', 'PIAR', 'DGB', 'OFAR', 'DIAR']
colors = ['pink', 'lightgreen', 'dodgerblue', 'orange', '#7B2CBF', 'red']
markers = ['P', 'X', '8', '*', 'v', 's']
funcs = [ugal_le_cost, par_ph_cost, piar_cost, dgb_cost, ofar_cost, diar_cost]
costs = np.array([[func(k) for k in k_values] for func in funcs])
assert list(costs[4]) == [44, 92, 140, 188, 236, 284, 332, 380]
with (HERE/'fig1_cost_bytes.csv').open('w') as f:
    w = csv.writer(f); w.writerow(['radix']+labels)
    for i,k in enumerate(k_values): w.writerow([k]+list(costs[:,i]))

def format_size(value):
    if value >= 1024*1024: return f'{value/(1024*1024):.1f} MB'
    if value >= 100: return f'{value/1024:.1f} KB'
    return f'{value:.1f} B'

fig, ax = plt.subplots(figsize=(15, 7.5))
for side in ('left','bottom'): ax.spines[side].set_linewidth(5)
for side in ('top','right'): ax.spines[side].set_visible(False)
for label, size, color in [('12.8 Tbps Switch: Tofino 2 (64 MB)',64*1024*1024,'darkviolet'),
                           ('51.2 Tbps Switch: Tomahawk 5 (165MB)',165*1024*1024,'teal')]:
    y = np.log10(size)
    ax.axhline(y, color=color, linestyle='--', linewidth=2.5, zorder=1)
    ax.text(3.5,y-.08,label,fontsize=20,color=color,va='top',ha='center')
for i,(label,color,marker) in enumerate(zip(labels,colors,markers)):
    display = chr(36) + r'\mathrm{PAR_{PH}}' + chr(36) if label == 'PAR_PH' else label
    ax.plot(xs,np.log10(costs[i]),color=color,marker=marker,markersize=15,linewidth=4,label=display,zorder=3)
    size = f'{costs[i,-1]:.0f} B' if label == 'OFAR' else format_size(costs[i,-1])
    above = label in ('PAR_PH','PIAR')
    label_offset = -.24 if label == 'OFAR' else (.12 if above else -.12)
    ax.text(xs[-1],np.log10(costs[i,-1])+label_offset,f'{display} ({size})',
            fontsize=22,color=color if label=='DIAR' else 'black',
            va='bottom' if above else 'top',ha='center')
ax.set_yticks(range(1,9)); ax.set_yticklabels(['10B','100B','1KB','10KB','100KB','1MB','10MB','100MB'],fontsize=32)
ax.set_xticks(xs); ax.set_xticklabels([str(k) for k in k_values],fontsize=32)
ax.grid(alpha=1,which='both')
ax.set_xlabel('Router radix (k)',fontsize=30)
ax.set_ylabel('Routing-state storage',fontsize=30)
ax.set_ylim(np.log10(10),np.log10(200*1024*1024)); ax.set_xlim(-.2,len(k_values)-.8)
fig.subplots_adjust(left=.15,right=.92,top=.92,bottom=.14)
fig.legend(frameon=False,loc='upper center',bbox_to_anchor=(.5,1.02),ncol=6,fontsize=28,columnspacing=.8)
fig.savefig(HERE/'cost_overhead.pdf',dpi=500,bbox_inches='tight',pad_inches=.15)
fig.savefig(HERE/'cost_overhead.png',dpi=150,bbox_inches='tight',pad_inches=.15)
print('OFAR bytes:',list(costs[4])); print('Saved cost_overhead.pdf/png')
