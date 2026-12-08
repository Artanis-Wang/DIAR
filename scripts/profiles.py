DEFAULT_NUM_VCS = 4
VC_OVERRIDES = {'MIN': 2, 'RLM': 3, 'OFAR': 6, 'PAR_PH': 5}
ALGORITHMS = (
    ('MIN', 'main', 'min'), ('VAL', 'main', 'valn'),
    ('UGAL', 'main', 'ugal'), ('UGAL_LE', 'piar', 'UGAL_LE'),
    ('DGB', 'main', 'dgb'), ('PAR_PH', 'piar', 'PAR_W2L_avg_offset'),
    ('PIAR', 'piar', 'PIAR'), ('OFAR', 'main', 'ofar_6vc'),
    ('RLM', 'main', 'rlm'), ('DIAR', 'main', 'diar'),
)
PATTERNS = {
    'UR': {'traffic': 'uniform'}, 'ADV': {'traffic': 'bad_dragon'},
    'PERM': {'traffic': 'randperm'}, 'UR_half': {'traffic': 'uniform_half'},
    'UR_PERM': {'traffic': 'mixed', 'mixedType': 1, 'cutRate': 0.5},
    'UR_ADV': {'traffic': 'mixed', 'mixedType': 0, 'cutRate': 0.5},
}
BASE = {
    'vc_buf_size': 32, 'global_vc_buf_size': 256, 'wait_for_tail_credit': 0,
    'vc_allocator': 'islip', 'sw_allocator': 'islip', 'alloc_iters': 4,
    'priority': 'none', 'credit_delay': 0, 'routing_delay': 1,
    'vc_alloc_delay': 1, 'sw_alloc_delay': 1, 'st_final_delay': 1,
    'st_prepare_delay': 0, 'output_delay': 0, 'speculative': 0,
    'internal_speedup': 2.0, 'input_speedup': 1, 'output_speedup': 1,
    'warmup_periods': 3, 'sample_period': 1000, 'max_samples': 10,
    'sim_count': 1, 'sim_type': 'latency', 'seed': 0, 'perm_seed': 0,
    'latency_thres': 500000.0, 'traffic_change_time': 9999999,
    'injection_rate_uses_flits': 1, 'outputFileDir': 'native', 'n': 1,
}


def configuration(algorithm, backend, route, vcs, pattern, k, packet_size, mode):
    config = dict(BASE, **PATTERNS[pattern], k=k, packet_size=packet_size,
                  routing_function=route, num_vcs=vcs)
    if backend == 'main':
        config.update(topology='dragonflynew', DIAR_TH=25)
    else:
        config.update(topology='dragonflynew', routing_function_min='min',
                      vc_allocation_mode='optimal', df_arrangement='absolute_arrangement',
                      df_a=2*k, df_g=2*k*k+1, df_p=k,
                      local_latency=10, global_latency=100)
    if algorithm in ('OFAR', 'RLM'):
        config.update(local_misroute_threshold_percent=90 if algorithm == 'OFAR' else 45,
                      local_misroute_min_percent=0, local_misroute_per_vc=1,
                      lm_fog_vc=0, lm_fog_strict=int(algorithm == 'RLM'))
    if mode == 'native4':
        config.update(internal_speedup=4.0, vc_buf_size=40, global_vc_buf_size=264)
        if backend == 'piar':
            config.update(local_latency=12, global_latency=102)
    return config


def curves(figure):
    if figure == 6:
        scenarios = [(4, pattern, 1) for pattern in PATTERNS]
    elif figure == 8:
        scenarios = [(2, 'UR', 1), (3, 'ADV', 1), (5, 'UR_half', 1), (6, 'PERM', 1)]
    elif figure == 9:
        scenarios = [(6, 'PERM', size) for size in (1, 8)]
    else:
        raise ValueError(f'unsupported figure: {figure}')
    mode = 'native4' if figure == 9 else 'single'
    profiles = []
    for k, pattern, packet_size in scenarios:
        for algorithm, backend, route in ALGORITHMS:
            vcs = VC_OVERRIDES.get(algorithm, DEFAULT_NUM_VCS)
            config = configuration(algorithm, backend, route, vcs, pattern,
                                   k, packet_size, mode)
            profiles.append(dict(id=f'fig{figure}_k{k}_{pattern}_p{packet_size}_{algorithm}',
                                 algorithm=algorithm, backend=backend, traffic=pattern,
                                 k=k, packet_size=packet_size, config=config,
                                 build_mode=mode))
    return profiles
