"""SST entry point; Merlin/Firefly Python modules come from the runtime."""
import json
from pathlib import Path
import runpy
import sys

DRIVER = Path(__file__).resolve().parent / 'driver'
sys.path.insert(0, str(DRIVER))
Path('ember_stats').mkdir(exist_ok=True)
state = runpy.run_path(str(DRIVER / 'emberLoad_hpc512.py'), run_name='__main__')
config = {key: state[key] for key in state['_research']}
config.update(nicParams=state['nicParams'], booksimParams=state['topo'].consumed_params)
Path('runtime_config.json').write_text(json.dumps(config, indent=2, sort_keys=True) + '\n')
jobs = {}
raw_motifs = {job[0]: job[4] for job in state['workList']}
for nid, endpoint in state['topo'].built_endpoints.items():
    jid = endpoint.driverParams['jobId']
    job = jobs.setdefault(jid, dict(job_id=jid, nids=[], cores=endpoint.numCores,
        primary=endpoint.motifs['motif0.primary'], motifs=raw_motifs[jid],
        parsed_motifs=dict(endpoint.motifs)))
    job['nids'].append(nid)
for job in jobs.values():
    job['nids'].sort(key=lambda nid: state['loadInfo'].globalToLocalNidMap[nid])
Path('job_memberships.json').write_text(json.dumps(
    [jobs[jid] for jid in sorted(jobs)], indent=2, sort_keys=True) + '\n')
