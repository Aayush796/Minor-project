"""Run `python3 -m commsim --help` from the repository root."""
import argparse
import json
from pathlib import Path
from .generator import generate
from .graph import Graph
from .traffic import generate_demands
from .routing import RoutingConfig
from .simulation import baseline, simulate
from .recorder import write_json, replay
from .viewer import export_view, export_baseline


def read(path):
    return json.loads(Path(path).read_text())


def save(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        raise ValueError(f'Refusing to overwrite {p}')
    write_json(p, data)
    print(p.resolve())


def main():
    parser = argparse.ArgumentParser(description='Build synthetic network experiences through the Event-Delta Recorder stage.')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('generate'); p.add_argument('--seed', type=int, default=42); p.add_argument('--config'); p.add_argument('--out', required=True)
    p = sub.add_parser('traffic'); p.add_argument('--network', required=True); p.add_argument('--seed', type=int, default=43); p.add_argument('--scale', type=float, default=.65); p.add_argument('--out', required=True)
    p = sub.add_parser('baseline'); p.add_argument('--network', required=True); p.add_argument('--demands', required=True); p.add_argument('--headroom', type=float, default=1.25); p.add_argument('--out', required=True)
    p = sub.add_parser('simulate'); p.add_argument('--base', required=True); p.add_argument('--incidents', required=True); p.add_argument('--graph-dir', required=True); p.add_argument('--scenario', required=True); p.add_argument('--seed', type=int, default=44); p.add_argument('--horizon', type=float, default=12); p.add_argument('--overload-delay', type=float, default=.5)
    p = sub.add_parser('replay'); p.add_argument('--graph-dir', required=True); p.add_argument('--scenario', required=True); p.add_argument('--seq', type=int); p.add_argument('--out')
    p = sub.add_parser('view'); p.add_argument('--graph-dir', required=True); p.add_argument('--scenario', required=True); p.add_argument('--out', required=True)
    p = sub.add_parser('view-baseline'); p.add_argument('--base', required=True); p.add_argument('--out', required=True)
    p = sub.add_parser('dataset'); p.add_argument('--out', required=True); p.add_argument('--graphs', type=int, default=2); p.add_argument('--scenarios', type=int, default=2); p.add_argument('--seed', type=int, default=100); p.add_argument('--config'); p.add_argument('--scale', type=float, default=.65)
    a = parser.parse_args()
    try:
        if a.command == 'generate':
            save(a.out, generate(a.seed, read(a.config) if a.config else None))
        elif a.command == 'traffic':
            save(a.out, dict(schema_version=1, seed=a.seed, scale=a.scale, demands=generate_demands(Graph(read(a.network)), a.seed, a.scale)))
        elif a.command == 'baseline':
            traffic = read(a.demands)
            base = baseline(read(a.network), traffic['demands'], RoutingConfig(headroom=a.headroom))
            base['traffic_generation'] = dict(seed=traffic['seed'], scale=traffic['scale'])
            save(a.out, base)
        elif a.command == 'simulate':
            _, path = simulate(read(a.base), read(a.incidents), a.graph_dir, a.scenario, a.seed, a.horizon, a.overload_delay)
            print(path.resolve())
        elif a.command == 'replay':
            state = replay(a.graph_dir, a.scenario, a.seq)
            if a.out:
                save(a.out, state)
            else:
                print('Replay verified: all applied deltas match their state hashes.')
        elif a.command == 'view':
            if Path(a.out).exists():
                raise ValueError('Viewer output already exists')
            export_view(a.graph_dir, a.scenario, a.out)
            print(Path(a.out).resolve())
        elif a.command == 'view-baseline':
            if Path(a.out).exists():
                raise ValueError('Viewer output already exists')
            export_baseline(a.base, a.out)
            print(Path(a.out).resolve())
        elif a.command == 'dataset':
            if a.graphs < 1 or a.scenarios < 1:
                raise ValueError('Graph/scenario counts must be positive')
            out = Path(a.out)
            if out.exists():
                raise ValueError('Dataset output must be a new directory')
            out.mkdir(parents=True)
            for g in range(a.graphs):
                seed = a.seed+g*100000
                network = generate(seed, read(a.config) if a.config else None)
                graph = Graph(network)
                base = baseline(network, generate_demands(graph, seed+1, a.scale))
                base['traffic_generation'] = dict(seed=seed+1, scale=a.scale)
                targets = list(graph.nodes)
                for s in range(a.scenarios):
                    cause = ('power_loss', 'hardware', 'software', 'environmental', 'maintenance', 'external', 'link_degradation')[s%7]
                    if cause == 'link_degradation' and not graph.links:
                        cause = 'environmental'
                    incident = dict(cause=cause, kind='links' if cause=='link_degradation' else 'nodes', target=list(graph.links)[s%len(graph.links)] if cause=='link_degradation' and graph.links else targets[(s+1)%len(targets)], time=1.0)
                    if cause == 'maintenance':
                        incident['duration'] = 2.0
                    name = f'scenario_{s+1:04d}'
                    root = out/f'graph_{g+1:04d}'
                    simulate(base, [incident], root, name, seed+2+s)
                    replay(root, name)
                print(f'{root.resolve()} ({a.scenarios} scenarios verified)')
    except (ValueError, KeyError, TypeError, OSError) as e:
        parser.exit(2, f'Error: {e}\n')


if __name__ == '__main__':
    main()
