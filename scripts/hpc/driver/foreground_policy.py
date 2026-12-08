"""New-cohort foreground policy: exact literals, job0 science only."""
import json
MOTIFS=('Allreduce','FFT3D','Stencil5d','Lulesh','LQCD','NASLU')
def scientific_command(motif, args, env):
    if motif not in MOTIFS:
        raise ValueError('Unsupported exact foreground motif: '+motif)
    if 'BOOKSIM_STOP_AFTER_FOREGROUND' in env:
        raise ValueError('Legacy cutoff variable forbidden; use BOOKSIM_WAIT_FOR_FINI')
    wait=env.get('BOOKSIM_WAIT_FOR_FINI','false')
    if wait != 'false':
        raise ValueError('Research scientific-only policy requires literal false')
    if any(k+'=' in args for k in ('wait_for_fini','foreground_motif','stop_after_foreground_measurement')):
        raise ValueError('Conflicting foreground policy in motif args')
    tokens=args.split()
    if sum(t.startswith('iterations=') for t in tokens)!=1:
        raise ValueError('Exactly one iterations option required')
    raw=next(t.split('=',1)[1] for t in tokens if t.startswith('iterations='))
    phases=4 if motif=='Lulesh' else 1
    maximum=min(2**31-2,(2**32-1)//phases)
    if not raw or (len(raw)>1 and raw[0]=='0') or any(c not in '0123456789' for c in raw):
        raise ValueError('Unsigned decimal iterations required')
    it=int(raw)
    if not 1<=it<=maximum: raise ValueError('Iterations outside safe phase/counter range')
    if motif=='Lulesh' and wait=='false':
        for flag in ('dobcast','doreduce','do3dnn26','do3dsweep'):
            values=[t.split('=',1)[1] for t in tokens if t.startswith(flag+'=')]
            if len(values)>1: raise ValueError('Duplicate Lulesh flag: '+flag)
            value=values[0] if values else '1'
            if not value or (len(value)>1 and value[0]=='0') or any(c not in '0123456789' for c in value) or not 1<=int(value)<=2**31-1:
                raise ValueError('Cutoff requires enabled Lulesh flag: '+flag)
    record=dict(protocol_version=2,job_id=0,motif=motif,wait_for_fini=wait=='true',iterations=it,
                phases_per_iteration=4 if motif=='Lulesh' else 1,scope='job0_scientific_only',fini_preserved=True)
    with open('foreground_policy.json','w') as out: json.dump(record,out,indent=2)
    return f'{motif} {args} wait_for_fini={wait} foreground_motif={motif}'
# Do not apply this helper to Init, Fini or either primary=0 background job.
# Missing env value intentionally enables cutoff for this new cohort driver.
# Off/control is BOOKSIM_WAIT_FOR_FINI=true, never 1/0/yes/no.
