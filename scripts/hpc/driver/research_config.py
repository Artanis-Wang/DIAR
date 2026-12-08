"""Fixed research knobs; env selects scenario/routing, never remaps jobs."""
from nobg_config import MOTIFS, ROUTES, arguments
SCENARIOS = ('N', 'E')
FORMAL_ARGS = 'count=6250 iterations=1 compute=0 wait2start=100 dobarrier=false'

def configuration(env):
    scenario = env.get('RESEARCH_SCENARIO', 'E')
    if scenario not in SCENARIOS:
        raise ValueError('unknown RESEARCH_SCENARIO: ' + scenario)
    small = env.get('RESEARCH_SMALL', 'false')
    if small not in ('true', 'false'):
        raise ValueError('RESEARCH_SMALL must be true/false')
    k = 2 if small == 'true' else 4
    count = env.get('RESEARCH_COUNT', '6250')
    if count != '6250': raise ValueError('Allreduce count fixed at6250')
    motif = env.get('BOOKSIM_MOTIF', 'Allreduce')
    if motif not in MOTIFS: raise ValueError('unknown motif')
    motif_args = arguments(motif, small == 'true')
    algorithm = env.get('RESEARCH_ALGORITHM', next((a for a,(r,v) in ROUTES.items() if r == env.get('BOOKSIM_ROUTING')), 'DIAR'))
    if algorithm not in ROUTES: raise ValueError('unknown algorithm')
    route, vcs = ROUTES[algorithm]
    diar_threshold = 25
    native = True  # Match the completed native4 no-background baseline.
    bg_iters = 1000000000 if scenario == 'E' else 0
    bg_mode = 'mixed_perm_w8' if scenario == 'E' else 'null'
    threshold = '45' if algorithm == 'RLM' else '90'
    for key, expected in {'BOOKSIM_BG_ITERS':str(bg_iters),'BOOKSIM_WAIT_FOR_FINI':'false',
        'BOOKSIM_BG_LOCAL_ITERS':'8' if scenario == 'E' else '0', 'BOOKSIM_BG_WIDE_ITERS':str(bg_iters),
        'BOOKSIM_LOCAL_MISROUTE_THRESHOLD_PERCENT':threshold,
        'BOOKSIM_LOCAL_MISROUTE_MIN_PERCENT':'0'}.items():
        if key in env and env[key] != expected: raise ValueError('conflicting '+key)
    if 'BOOKSIM_MOTIF_ARGS' in env and env['BOOKSIM_MOTIF_ARGS'] != motif_args:
        raise ValueError('conflicting BOOKSIM_MOTIF_ARGS')
    for key, expected in {'BOOKSIM_ROUTING':route, 'BOOKSIM_NUM_VCS':str(vcs),
        'BOOKSIM_BG':bg_mode, 'BOOKSIM_JOB0_NODES':'8' if small == 'true' else '512',
        'BOOKSIM_SAMPLE_SEED':'20260726', 'BOOKSIM_MAP_SEED':'13579',
        'BOOKSIM_DIAR_TH':str(diar_threshold), 'BOOKSIM_S5D_FPC':'1550', 'BOOKSIM_TRAFFIC':'mid'}.items():
        if key in env and env[key] != expected: raise ValueError('conflicting '+key)
    placement = env.get('BOOKSIM_RANDOM', 'false')
    if placement not in ('true','false'): raise ValueError('BOOKSIM_RANDOM must be true/false')
    a, g = 2*k, 2*k*k+1
    config = dict(research_scenario=scenario, research_small=small == 'true',
                topo_k=k, topo_n=1, hosts_per_router=k, routers_per_group=a,
                num_groups=g, nodes_per_group=k*a, num_nodes=k*a*g,
                job0_nodes=8 if small == 'true' else 512,
                random_placement=placement == 'true', sample_seed=20260726, map_seed=13579,
                routing_function=route, num_vcs=vcs,
                motif_name=motif, motif_args=motif_args, allreduce_count=6250,
                bg_mode=bg_mode, bg_iters=bg_iters,
                bg_local_iters=8 if scenario == 'E' else 0, bg_wide_iters=bg_iters,
                background_jobs=2 if scenario == 'E' else 0,
                diar_th=diar_threshold, internal_speedup=4.0 if native else 2.0,
                vc_buf_size=40 if native else 32, global_vc_buf=264 if native else 256,
                link_bw='25GB/s', flit_size='128B', packet_size='1024B' if native else '128B',
                topology='dragonflynew', booksim_clock='200Mhz', force_flitsize=0)
    if native:
        config.update(routing_delay=1, vc_alloc_delay=1, sw_alloc_delay=1,
                      st_final_delay=1, st_prepare_delay=0, speculative=0,
                      local_latency=12, global_latency=102)
    return config
