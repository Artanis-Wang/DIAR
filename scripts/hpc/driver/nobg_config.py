"""Exact foreground arguments: original 1056/mid, explicit S5D1550."""
MOTIFS = ('Allreduce', 'FFT3D', 'Stencil5d', 'Lulesh', 'LQCD', 'NASLU')
ROUTES = {'MIN':('min',2), 'VAL':('valn',4), 'UGAL':('ugal',4),
          'UGAL_LE':('UGAL_LE',4), 'PAR_PH':('PAR_W2L_avg_offset',5),
          'OFAR':('ofar_6vc',6), 'RLM':('rlm',3), 'DGB':('dgb',4),
          'PIAR':('piar',4), 'DIAR':('diar',4)}

def arguments(motif, small=False):
    grid = '[2,2,2,1,1]' if small else '[4,4,4,4,2]'
    side, row = (16,4) if small else (128,32)
    pe3, pe2 = ('pex=2 pey=2 pez=2','pep=4 peq=2') if small else ('pex=8 pey=8 pez=8','pep=32 peq=16')
    values = {
      'Allreduce':'count=6250 iterations=1 compute=0 wait2start=100 dobarrier=false',
      'FFT3D':f'nx={side} ny={side} nz={side} npRow={row} iterations=1 wait2start=100',
      'Stencil5d':f'gridsize={grid} fields_per_cell=1550 datatype_width=8 computetime=0 doreduce=0 iterations=1 wait2start=100',
      'Lulesh':f'{pe3} {pe2} kba=1 msgscale=0.021 dobcast=1 doreduce=1 do3dnn26=1 do3dsweep=1 iterations=1 compute=0 wait2start=100',
      'LQCD':'nx=48 ny=48 nz=48 nt=8 computetime=1 iterations=1 wait2start=100',
      'NASLU':f'nx=400 ny=400 nz=32 nzblock=8 pex={4 if small else 32} pey={2 if small else 16} computetime=1 iterations=1 wait2start=100'}
    return values[motif]
