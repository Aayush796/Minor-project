"""Regenerate the checked-in teaching examples, explicitly replacing only those outputs.
Run from repository root: python3 -m examples.build_examples
"""
import json
import shutil
from pathlib import Path
from commsim.generator import DEFAULT, generate
from commsim.traffic import generate_demands
from commsim.graph import Graph
from commsim.simulation import baseline, simulate
from commsim.recorder import write_json, replay
from commsim.viewer import export_view, export_baseline


def main():
    root = Path(__file__).resolve().parents[1]
    network = generate(42)
    traffic = dict(schema_version=1, seed=43, scale=.65, demands=generate_demands(Graph(network),43,.65))
    base = baseline(network,traffic['demands'])
    base['traffic_generation'] = dict(seed=43,scale=.65)
    write_json(root/'configs/generator.json',DEFAULT)
    write_json(root/'examples/network.json',network)
    write_json(root/'examples/demands.json',traffic)
    write_json(root/'examples/loaded_base.json',base)
    export_baseline(root/'examples/loaded_base.json',root/'examples/baseline_graph.html')
    graph_dir = root/'dataset/graph_0001'
    if graph_dir.exists():shutil.rmtree(graph_dir)
    for i,filename in enumerate(('incidents_power.json','incidents_link.json'),1):
        name=f'scenario_{i:04d}'
        simulate(base,json.loads((root/'configs'/filename).read_text()),graph_dir,name)
        replay(graph_dir,name)
    export_view(graph_dir,'scenario_0001',root/'examples/loaded_graph.html')
    export_view(graph_dir,'scenario_0002',root/'examples/link_scenario.html')
    # Controlled diamond: healthy baseline, loss of A overloads the B branch.
    network=dict(schema_version=1,units=dict(capacity='synthetic traffic units',latency='ms',time='hours'),nodes=[dict(id=x,level=l,capacity=100,latency=1.,reliability=.99) for x,l in [('HQ',1),('A',2),('B',2),('T',3)]],links=[dict(id=e,source=a,target=b,capacity=10,latency=1.,reliability=.99) for e,a,b in [('HA','HQ','A'),('AT','A','T'),('HB','HQ','B'),('BT','B','T')]])
    demands=[dict(id='D',source='HQ',target='T',amount=12.,priority=0,kind='hq')]
    base=baseline(network,demands)
    graph_dir=root/'dataset/graph_cascade_demo'
    if graph_dir.exists():shutil.rmtree(graph_dir)
    for name,cause,duration in [('scenario_failure','hardware',None),('scenario_recovery','power_loss',.2)]:
        incident=dict(id='demo',cause=cause,kind='nodes',target='A',time=1)
        if duration is not None:incident['duration']=duration
        simulate(base,[incident],graph_dir,name,horizon=3)
        replay(graph_dir,name)
    export_view(graph_dir,'scenario_failure',root/'examples/cascade_demo.html')
    export_view(graph_dir,'scenario_recovery',root/'examples/recovery_demo.html')
    print('Examples generated and replay-verified.')


if __name__=='__main__':main()
