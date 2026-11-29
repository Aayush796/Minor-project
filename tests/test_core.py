import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from commsim.graph import Graph
from commsim.generator import generate, DEFAULT
from commsim.traffic import generate_demands
from commsim.routing import route, RoutingConfig
from commsim.simulation import baseline, simulate
from commsim.recorder import replay, difference, apply, digest, Recorder
from commsim.incidents import resolve


def diamond(amount=18):
    nodes = [dict(id=x, level=l, capacity=100, latency=1, reliability=.99) for x,l in [('HQ',1),('A',2),('B',2),('T',3)]]
    links = [dict(id=e, source=a, target=b, capacity=10, latency=1, reliability=.99) for e,a,b in [('HA','HQ','A'),('AT','A','T'),('HB','HQ','B'),('BT','B','T')]]
    network = dict(schema_version=1,nodes=nodes,links=links)
    demands = [dict(id='D',source='HQ',target='T',amount=amount,priority=0)]
    return network, demands


class CoreTests(unittest.TestCase):
    def test_generator_constraints_and_reproducibility(self):
        for seed in range(30):
            data = generate(seed)
            self.assertEqual(data, generate(seed))
            g = Graph(data)
            self.assertTrue(g.connected())
            for n in g.nodes.values():
                parents = [x for x,_ in g.adjacency[n.id] if g.nodes[x].level == n.level-1]
                children = [x for x,_ in g.adjacency[n.id] if g.nodes[x].level == n.level+1]
                self.assertLessEqual(len(children), DEFAULT['downstream_max'])
                if n.level > 1:
                    self.assertGreaterEqual(len(parents),1)
                    self.assertLessEqual(len(parents),2)
            for level,(lo,hi) in enumerate(DEFAULT['levels'],1):
                self.assertTrue(lo <= sum(n.level==level for n in g.nodes.values()) <= hi)

    def test_invalid_graphs(self):
        n,_=diamond()
        for mutate in [lambda x:x['nodes'].append(x['nodes'][0]),lambda x:x['links'][0].update(target='missing'),lambda x:x['links'][0].update(capacity=-1),lambda x:x['nodes'][0].update(reliability=float('nan')),lambda x:x['links'].append(x['links'][0])]:
            bad=deepcopy(n);mutate(bad)
            with self.assertRaises(ValueError):Graph(bad)

    def test_traffic(self):
        graph=Graph(generate())
        demands=generate_demands(graph)
        self.assertEqual(demands,generate_demands(graph))
        self.assertTrue(all(d['source']!=d['target'] and d['amount']>0 for d in demands))
        self.assertIn('hq',{d['kind'] for d in demands})

    def test_multipath_and_load_conservation(self):
        n,d=diamond();g=Graph(n);s=route(g,g.initial_state(),d,RoutingConfig(headroom=1))
        self.assertEqual(len(s['routes']['D']['paths']),2)
        self.assertAlmostEqual(s['routes']['D']['dropped'],0)
        self.assertAlmostEqual(s['nodes']['HQ']['load'],18)
        self.assertAlmostEqual(sum(e['load'] for e in s['links'].values()),36)
        for kind in ('nodes','links'):
            for key,c in s[kind].items():
                expected=sum(p['amount'] for r in s['routes'].values() for p in r['paths'] if key in p[kind])
                self.assertAlmostEqual(c['load'],expected)
                self.assertLessEqual(c['load'],c['capacity']+1e-8)

    def test_drop_and_failed_endpoints(self):
        n,d=diamond(30);g=Graph(n);s=route(g,g.initial_state(),d,RoutingConfig(headroom=1))
        self.assertAlmostEqual(s['routes']['D']['dropped'],10)
        s['nodes']['HQ']['status']='failed';s['nodes']['HQ']['capacity']=0
        route(g,s,d)
        self.assertAlmostEqual(s['routes']['D']['dropped'],30)
        self.assertTrue(all(c['load']==0 for c in s['nodes'].values()))

    def test_disconnected(self):
        n,d=diamond();n['links']=[];g=Graph(n)
        self.assertFalse(g.connected())
        self.assertEqual(route(g,g.initial_state(),d)['routes']['D']['dropped'],18)

    def run_sim(self,incidents,amount=12,headroom=1.25,horizon=5):
        n,d=diamond(amount);base=baseline(n,d,RoutingConfig(headroom=headroom))
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        state,path=simulate(base,incidents,temp.name,'s',horizon=horizon)
        events=[json.loads(x) for x in (path/'events.jsonl').read_text().splitlines()]
        self.assertEqual(state,replay(temp.name,'s'))
        for ev in events:
            self.assertEqual(digest(replay(temp.name,'s',ev['seq'])),ev['state_sha256'])
        return state,events,base,Path(temp.name)

    def test_cascade_simultaneous_deadlines(self):
        s,events,_,_=self.run_sim([dict(cause='hardware',kind='nodes',target='A',time=1)])
        failures=[e for e in events if e['kind']=='overload_failure']
        self.assertEqual({e['details']['target'] for e in failures},{'HB','BT'})
        self.assertTrue(all(e['time']==1.5 for e in failures))
        self.assertAlmostEqual(s['routes']['D']['dropped'],12)

    def test_strict_headroom_prevents_cascade(self):
        s,e,_,_=self.run_sim([dict(cause='hardware',kind='nodes',target='A',time=1)],headroom=1)
        self.assertFalse(any(x['kind']=='overload_failure' for x in e))
        self.assertAlmostEqual(s['routes']['D']['dropped'],2)

    def test_recovery_cancels_overload_timer(self):
        s,e,_,_=self.run_sim([dict(cause='power_loss',kind='nodes',target='A',time=1,duration=.2)])
        self.assertFalse(any(x['kind']=='overload_failure' for x in e))
        self.assertFalse(s['overload'])
        self.assertEqual(s['nodes']['A']['status'],'active')

    def test_overlap_does_not_resurrect_hardware(self):
        s,_,_,_=self.run_sim([dict(cause='power_loss',kind='nodes',target='A',time=1,duration=1),dict(cause='hardware',kind='nodes',target='A',time=1.1)],amount=8)
        self.assertEqual(s['nodes']['A']['capacity'],0)
        self.assertEqual(len(s['nodes']['A']['effects']),1)

    def test_independent_scenarios_immutable_base(self):
        s,e,b,root=self.run_sim([dict(cause='hardware',kind='nodes',target='A',time=1)],amount=8)
        before=(root/'base_graph.json').read_bytes()
        fresh,_=simulate(b,[],root,'second')
        self.assertEqual(fresh,b['baseline'])
        self.assertEqual(before,(root/'base_graph.json').read_bytes())
        with self.assertRaises(FileExistsError):simulate(b,[],root,'second')
        b['demands'][0]['amount']=99
        with self.assertRaises(ValueError):simulate(b,[],root,'third')

    def test_cause_profiles_and_validation(self):
        n,_=diamond();g=Graph(n)
        for cause in ('hardware','equipment','power_loss','environmental','software','link_degradation','maintenance','external'):
            row=dict(cause=cause,kind='links' if cause=='link_degradation' else 'nodes',target='HA' if cause=='link_degradation' else 'A',time=1)
            if cause=='maintenance':row['duration']=2
            result=resolve(g,[row],42)[0]
            self.assertEqual(result,resolve(g,[row],42)[0])
            self.assertTrue(0<=result['effect']['capacity_factor']<=1)
            self.assertEqual(result['duration'] is None,cause in ('hardware','equipment'))
        with self.assertRaises(ValueError):resolve(g,[dict(cause='maintenance',kind='nodes',target='A')],42)
        with self.assertRaises(ValueError):resolve(g,[dict(cause='link_degradation',kind='nodes',target='A')],42)

    def test_degradation_and_recovery(self):
        s,e,b,_=self.run_sim([dict(cause='software',kind='nodes',target='A',time=1,severity=.4,duration=1)],amount=8)
        self.assertEqual(s,b['baseline'])
        incident=next(x for x in e if x['kind']=='incident')
        recovered=next(x for x in e if x['kind']=='recovery')
        self.assertEqual(recovered['time'],2)
        self.assertTrue(incident['delta'])

    def test_horizon_preserves_unresolved_state(self):
        s,e,_,_=self.run_sim([dict(cause='power_loss',kind='nodes',target='A',time=1,duration=4)],amount=8,horizon=2)
        self.assertEqual(s['nodes']['A']['status'],'failed')
        self.assertEqual(e[-1]['details']['future_recoveries'],1)
        self.assertTrue(all(x['time']<=2 for x in e))

    def test_delta_exactness_and_tamper_detection(self):
        old={'a':{'load':1,'effects':{'i':1}},'routes':{'d':[1,2]}}
        new={'a':{'load':1.000000001,'effects':{}},'routes':{'d':[3]}}
        self.assertEqual(apply(deepcopy(old),difference(old,new)),new)
        _,_,_,root=self.run_sim([],amount=8)
        path=root/'s'/'events.jsonl';rows=path.read_text().splitlines();row=json.loads(rows[0]);row['state_sha256']='wrong';rows[0]=json.dumps(row);path.write_text('\n'.join(rows)+'\n')
        with self.assertRaises(ValueError):replay(root,'s')

    def test_deterministic_events(self):
        incidents=[dict(cause='power_loss',kind='nodes',target='A',time=1)]
        _,events,_,_=self.run_sim(incidents,amount=8)
        _,again,_,_=self.run_sim(incidents,amount=8)
        self.assertEqual(events,again)

    def test_numeric_type_changes_replay_exactly(self):
        old={'x':1,'nested':[1]}
        new={'x':1.0,'nested':[1.0]}
        rebuilt=apply(deepcopy(old),difference(old,new))
        self.assertEqual(digest(rebuilt),digest(new))

    def test_checkpoint_offsets(self):
        _,_,_,root=self.run_sim([dict(cause='hardware',kind='nodes',target='A',time=1)])
        entries=[json.loads(x) for x in (root/'s'/'checkpoints.jsonl').read_text().splitlines()]
        with (root/'s'/'events.jsonl').open('rb') as f:
            for entry in entries[1:]:
                f.seek(entry['event_offset']);row=json.loads(f.readline())
                self.assertEqual(row['seq'],entry['seq'])
                self.assertEqual(f.tell(),entry['next_offset'])


if __name__=='__main__':unittest.main()
