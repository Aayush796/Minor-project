import unittest
from commsim.graph import Graph
from commsim.routing import shortest_path, RoutingConfig
from test_core import diamond


class RoutingFactors(unittest.TestCase):
    def check_factor(self, factor, alter):
        n,_=diamond();g=Graph(n);s=g.initial_state();alter(s)
        cfg=RoutingConfig(**{f'{f}_weight':float(f==factor) for f in ('capacity','latency','reliability','congestion','hop')})
        path=shortest_path(g,s,'HQ','T',cfg)
        self.assertEqual(path[0],['HQ','B','T'])

    def test_latency(self):
        self.check_factor('latency',lambda s:s['links']['HA'].update(latency=100))

    def test_capacity(self):
        self.check_factor('capacity',lambda s:s['links']['HA'].update(capacity=1))

    def test_reliability(self):
        self.check_factor('reliability',lambda s:s['links']['HA'].update(reliability=.1))

    def test_congestion(self):
        self.check_factor('congestion',lambda s:s['links']['HA'].update(load=9))

    def test_hops(self):
        n,_=diamond();n['links'].append(dict(id='HT',source='HQ',target='T',capacity=10,latency=100,reliability=.1));g=Graph(n)
        cfg=RoutingConfig(latency_weight=0,capacity_weight=0,reliability_weight=0,congestion_weight=0,hop_weight=1)
        self.assertEqual(shortest_path(g,g.initial_state(),'HQ','T',cfg)[0],['HQ','T'])
