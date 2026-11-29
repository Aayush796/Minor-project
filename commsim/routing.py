"""Custom residual-capacity Dijkstra with incremental multipath allocation."""
import heapq
import math
from dataclasses import dataclass, asdict
from .graph import positive

EPS = 1e-9


@dataclass(frozen=True)
class RoutingConfig:
    headroom: float = 1.25
    max_paths: int = 4
    split_chunks: int = 8
    latency_weight: float = 1.0
    congestion_weight: float = 3.0
    reliability_weight: float = 4.0
    hop_weight: float = .3
    capacity_weight: float = .5

    def __post_init__(self):
        positive(self.headroom, 'headroom')
        if self.headroom < 1 or type(self.max_paths) is not int or self.max_paths < 1 or type(self.split_chunks) is not int or self.split_chunks < 1:
            raise ValueError('Invalid routing configuration')
        for key, value in asdict(self).items():
            if key.endswith('_weight'):
                positive(value, key, True)


def residual(c, cfg):
    return c['capacity']*cfg.headroom-c['load'] if c['status'] != 'failed' else 0


def shortest_path(graph, state, source, target, cfg):
    if residual(state['nodes'][source], cfg) <= EPS or residual(state['nodes'][target], cfg) <= EPS:
        return None
    queue, distance, previous = [(0.0, source)], {source: 0.0}, {}
    while queue:
        cost, u = heapq.heappop(queue)
        if cost != distance[u]:
            continue
        if u == target:
            nodes, edges = [u], []
            while u != source:
                u, eid = previous[u]
                nodes.append(u)
                edges.append(eid)
            return nodes[::-1], edges[::-1]
        for v, eid in graph.adjacency[u]:
            node, edge = state['nodes'][v], state['links'][eid]
            if min(residual(node, cfg), residual(edge, cfg)) <= EPS:
                continue
            congestion = (node['load']/node['capacity'])**2 + (edge['load']/edge['capacity'])**2
            step = (cfg.latency_weight*(node['latency']+edge['latency'])/20
                    + cfg.congestion_weight*congestion
                    + cfg.reliability_weight*(-math.log(max(node['reliability']*edge['reliability'], 1e-12)))
                    + cfg.hop_weight + cfg.capacity_weight*100/min(node['capacity'], edge['capacity']))
            new_cost = cost+step
            if new_cost < distance.get(v, math.inf):
                distance[v], previous[v] = new_cost, (u, eid)
                heapq.heappush(queue, (new_cost, v))
    return None


def route(graph, state, demands, cfg=None):
    cfg = cfg or RoutingConfig()
    seen = set()
    for d in demands:
        if d['id'] in seen or d['source'] not in graph.nodes or d['target'] not in graph.nodes or d['source'] == d['target']:
            raise ValueError('Invalid demand id/endpoints')
        positive(d['amount'], 'demand amount', True)
        seen.add(d['id'])
    for kind in ('nodes', 'links'):
        for c in state[kind].values():
            c['load'] = 0.0
    state['routes'] = {}
    for demand in sorted(demands, key=lambda d: (d['priority'], d['id'])):
        remaining, paths = demand['amount'], {}
        quantum = max(remaining/cfg.split_chunks, EPS)
        # Each iteration allocates a quantum or exhausts a component's residual.
        bound = cfg.split_chunks + len(graph.nodes) + len(graph.links) + 2
        for _ in range(bound):
            if remaining <= EPS:
                break
            if len(paths) < cfg.max_paths:
                found = shortest_path(graph, state, demand['source'], demand['target'], cfg)
            else:
                candidates = [(p['nodes'], p['links']) for p in paths.values()]
                found = max(candidates, key=lambda p: min(residual(state[k][x], cfg) for k, ids in zip(('nodes', 'links'), p) for x in ids))
            if not found:
                break
            ns, es = found
            capacity = min(residual(state[k][x], cfg) for k, ids in [('nodes', ns), ('links', es)] for x in ids)
            amount = min(remaining, quantum, capacity)
            if amount <= EPS:
                break
            key = tuple(es)
            if key not in paths:
                paths[key] = dict(nodes=ns, links=es, amount=0.0)
            paths[key]['amount'] += amount
            for kind, ids in [('nodes', ns), ('links', es)]:
                for x in ids:
                    state[kind][x]['load'] += amount
            remaining -= amount
        state['routes'][demand['id']] = dict(paths=list(paths.values()), dropped=max(0.0, remaining))
    return state
