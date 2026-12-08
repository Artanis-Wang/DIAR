"""
BookSim2 platform for SST/Ember.
Replaces Merlin's topology/router construction with booksim2 component.
Usage: imported by emberLoad_hpc512.py for the 1056-node study.
"""
import os
import sst
from sst.merlin.base import *

class BookSimTopology(Topology):
    """Minimal topology that creates a booksim2 component instead of Merlin routers."""

    def __init__(self):
        Topology.__init__(self)
        self._declareClassVariables(["_epFunc", "consumed_params", "built_endpoints"])
        self._declareParams("main", [
            "hosts_per_router", "routers_per_group", "intergroup_links", "num_groups",
            "booksim_clock", "routing_function", "num_vcs", "vc_buf_size",
            "global_vc_buf", "wait_tail_credit",
            "local_misroute_threshold_percent", "local_misroute_min_percent",
            "df_a", "df_g", "df_p",  # Optional explicit PIAR dragonfly geometry
            "topo_k", "topo_n", "topology_name", "internal_speedup",
            "alloc_iters", "vc_allocator", "sw_allocator",
            "credit_delay", "routing_delay", "vc_alloc_delay", "sw_alloc_delay",
            "st_final_delay", "st_prepare_delay", "speculative",
            "local_latency", "global_latency", "force_flitsize",
            "link_bw", "packet_size", "flit_size", "num_motif_nodes", "diar_th",
        ])
        # Defaults from usernet/dragonfly_ml
        self.booksim_clock = "50MHz"
        self.routing_function = "diar"
        self.diar_th = 30
        self.local_misroute_threshold_percent = 90
        self.local_misroute_min_percent = 0
        self.num_vcs = 4
        self.vc_buf_size = 32
        self.global_vc_buf = 256
        self.wait_tail_credit = 0
        self.topo_k = 4
        self.topo_n = 1
        self.topology_name = "dragonflynew"
        self.internal_speedup = 2.0
        self.alloc_iters = 4
        self.vc_allocator = "islip"
        self.sw_allocator = "islip"
        self.credit_delay = 0
        self.routing_delay = 1
        self.vc_alloc_delay = 1
        self.sw_alloc_delay = 1
        self.link_bw = "25GB/s"
        self.packet_size = "512B"
        self.flit_size = "128B"
        self.num_motif_nodes = 1056
        self.df_a, self.df_g, self.df_p = 8, 33, 4
        self.force_flitsize = 0

    def getName(self):
        return "BookSim2 Dragonfly"

    def prepParams(self):
        # Metadata agrees with formal 4:8:1:33 or explicit small geometry.
        if not self.hosts_per_router: self.hosts_per_router = 4
        if not self.routers_per_group: self.routers_per_group = 8
        if not self.intergroup_links: self.intergroup_links = 1
        if not self.num_groups: self.num_groups = 33
        from research_config import configuration
        c = configuration(os.environ)
        assert self.hosts_per_router == self.topo_k == c['topo_k'] and self.topo_n == 1
        assert self.routers_per_group == c['routers_per_group']
        assert self.num_groups == c['num_groups']
        assert self.getNumNodes() == self.num_motif_nodes == c['num_nodes']
        assert self.intergroup_links == 1
        for key, expected in (("df_a", c['routers_per_group']),
                              ("df_g", c['num_groups']), ("df_p", c['topo_k'])):
            assert getattr(self, key) in (None, expected), key + " disagrees with topology"

    def getNumNodes(self):
        return self.num_groups * self.routers_per_group * self.hosts_per_router

    def setEndPointFunc(self, epFunc):
        self._epFunc = epFunc

    def build(self):
        """Build the system using booksim2 instead of Merlin routers."""
        num_nodes = self.num_motif_nodes
        print(f"BookSimPlatform: building {num_nodes}-node system")
        print(f"  topology={self.topology_name}, clock={self.booksim_clock}")
        print(f"  routing={self.routing_function}, k={self.topo_k}, n={self.topo_n}")
        print(f"  VCs={self.num_vcs}, vc_buf={self.vc_buf_size}")

        # Create booksim2 component
        booksim = sst.Component("booksim2", "booksim2.booksim2")
        self.consumed_params = {}
        def add_params(params):
            self.consumed_params.update(params)
            booksim.addParams(params)
        add_params({
            "booksim_clock":       self.booksim_clock,
            "topology":            self.topology_name,
            "num_motif_nodes":     num_nodes,
            "routing_function":    self.routing_function,
            "k":                   self.topo_k,
            "n":                   self.topo_n,
            "num_vcs":             self.num_vcs,
            "vc_buf_size":         self.vc_buf_size,
            "global_vc_buf_size":  self.global_vc_buf,
            "wait_for_tail_credit": str(self.wait_tail_credit),
            "packet_size":         "1",
            "internal_speedup":    str(self.internal_speedup),
            "alloc_iters":         str(self.alloc_iters),
            "vc_allocator":        self.vc_allocator,
            "sw_allocator":        self.sw_allocator,
            "force_flitsize":      str(self.force_flitsize),
            "priority":            "none",
            "DIAR_TH":             str(self.diar_th),
        })

        # E uses the complete native4 model, including every pipeline/link knob.
        from research_config import configuration
        native = configuration(os.environ)['research_scenario'] in ('N', 'E')
        if native:
            add_params({key: getattr(self, key) for key in (
                'routing_delay', 'vc_alloc_delay', 'sw_alloc_delay', 'st_final_delay',
                'st_prepare_delay', 'speculative', 'local_latency', 'global_latency')})

        # PIAR consumes these optional keys; main may ignore unknown keys.
        add_params({key: getattr(self, key) for key in ("df_a", "df_g", "df_p")
                           if getattr(self, key) is not None})

        if self.routing_function in ("ofar_6vc", "rlm"):
            misroute = {}
            for key in ("local_misroute_threshold_percent", "local_misroute_min_percent"):
                default = (45 if self.routing_function == 'rlm' else 90) if key == 'local_misroute_threshold_percent' else 0
                value = int(os.environ.get('BOOKSIM_' + key.upper(), default))
                if not 0 <= value <= 100:
                    raise ValueError(f"{key} must be in [0,100], got {value}")
                misroute[key] = value
            add_params(misroute)

        # Build endpoints and connect to booksim2
        self.built_endpoints = {}
        for nid in range(num_nodes):
            ep_obj = self._epFunc(nid)
            if ep_obj is None:
                continue
            # Skip Null endpoints (nidMap is broken as 'Null' string in loadInfo)
            if not isinstance(getattr(ep_obj, 'nidMap', []), list):
                continue
            ep = ep_obj.build(nid, {})  # Active endpoint errors must fail the run.
            if ep is None:
                continue
            subcomp, port_name = ep[0], ep[1]
            link_lat = ep[2] if len(ep) > 2 else "1ns"

            # Connect BookSimBridge port to booksim2 motif_node port
            link = sst.Link(f"nic_{nid}_to_booksim")
            link.connect(
                (subcomp, port_name, link_lat),
                (booksim, f"motif_node{nid}", link_lat)
            )
            self.built_endpoints[nid] = ep_obj

        print(f"BookSimPlatform: connected {num_nodes} endpoints to booksim2")
