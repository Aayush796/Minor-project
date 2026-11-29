"""Directional demand rates conditioned on hierarchy and upstream ancestry."""
import random


def generate_demands(graph, seed=43, scale=1.0):
    from .graph import positive
    positive(scale, 'traffic scale', True)
    rng = random.Random(seed)
    demands = []
    ancestors = {}
    for node in sorted(graph.nodes.values(), key=lambda n: n.level):
        above = [n for n, _ in graph.adjacency[node.id] if graph.nodes[n].level < node.level]
        ancestors[node.id] = set(above)
        for n in above:
            ancestors[node.id].update(ancestors[n])
    for a in graph.nodes.values():
        for b in graph.nodes.values():
            if a.id == b.id:
                continue
            if a.level == 1 or b.level == 1:
                kind, probability, bounds, priority = 'hq', .70, (8, 20), 0
            elif a.id in ancestors[b.id] or b.id in ancestors[a.id]:
                kind, probability, bounds, priority = 'hierarchy', .45, (4, 12), 1
            elif a.level == b.level:
                kind, probability, bounds, priority = 'peer', .18, (2, 7), 2
            else:
                kind, probability, bounds, priority = 'unrelated', .06, (1, 5), 3
            if rng.random() < probability:
                demands.append(dict(id=f'D{len(demands)+1:05d}', source=a.id, target=b.id, amount=round(rng.uniform(*bounds)*scale, 6), kind=kind, priority=priority))
    return demands
