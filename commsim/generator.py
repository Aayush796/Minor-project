"""Bernoulli bit-vector connections, repaired to satisfy upstream constraints."""
import random
from .graph import Graph

DEFAULT = {
    'levels': [[1, 1], [2, 4], [5, 8], [9, 14]],
    'upstream_min': 1, 'upstream_max': 2, 'downstream_max': 12,
    'parent_probability': 0.35, 'peer_probability': 0.10,
    'skip_probability': 0.04,
    'node_capacity': [[900, 1400], [450, 750], [220, 400], [100, 200]],
    'link_capacity': [[180, 320], [100, 200], [50, 120], [35, 90]],
}


def generate(seed=42, config=None):
    cfg = config or DEFAULT
    levels = cfg['levels']
    if not levels or levels[0] != [1, 1]:
        raise ValueError('Level 1 must contain exactly one HQ')
    if len(cfg['node_capacity']) != len(levels) or len(cfg['link_capacity']) != len(levels):
        raise ValueError('One capacity range per level is required')
    for ranges in (levels, cfg['node_capacity'], cfg['link_capacity']):
        for lo, hi in ranges:
            if type(lo) is not int or type(hi) is not int or not 1 <= lo <= hi:
                raise ValueError('Ranges must be positive ordered integers')
    if not 1 <= cfg['upstream_min'] <= cfg['upstream_max']:
        raise ValueError('Invalid upstream limits')
    for key in ('parent_probability', 'peer_probability', 'skip_probability'):
        if not 0 <= cfg[key] <= 1:
            raise ValueError('Probabilities must be in [0,1]')
    rng = random.Random(seed)
    nodes, groups, links, pairs = [], [], [], set()
    for level, limits in enumerate(levels, 1):
        group = []
        for i in range(rng.randint(*limits)):
            name = 'HQ' if level == 1 else f'L{level}-{i+1:02d}'
            group.append(name)
            nodes.append(dict(id=name, level=level, capacity=rng.randint(*cfg['node_capacity'][level-1]), latency=round(rng.uniform(0.2, 2.0), 4), reliability=round(rng.uniform(.96, .999), 5)))
        groups.append(group)
    lookup = {n['id']: n for n in nodes}

    def connect(a, b):
        pair = tuple(sorted((a, b)))
        if pair in pairs:
            return
        pairs.add(pair)
        level = max(lookup[a]['level'], lookup[b]['level'])
        links.append(dict(id=f'E{len(links)+1:04d}', source=a, target=b, capacity=rng.randint(*cfg['link_capacity'][level-1]), latency=round(rng.uniform(2, 20), 4), reliability=round(rng.uniform(.95, .999), 5)))

    for parents, children in zip(groups, groups[1:]):
        # Each row is a parent's random connection bit-vector over the next level.
        bits = [[rng.random() < cfg['parent_probability'] for _ in children] for _ in parents]
        low, high = min(cfg['upstream_min'], len(parents)), min(cfg['upstream_max'], len(parents))
        limit = cfg.get('downstream_max', len(children))
        if type(limit) is not int or limit < 1 or len(children)*low > len(parents)*limit:
            raise ValueError('Infeasible downstream/upstream limits for sampled level sizes')
        assigned, counts = {j: set() for j in range(len(children))}, [0]*len(parents)
        order = list(range(len(children)))
        rng.shuffle(order)
        # Balanced minimum assignment preserves feasibility; bits break load ties.
        for j in order:
            for _ in range(low):
                candidates = [i for i in range(len(parents)) if i not in assigned[j] and counts[i] < limit]
                i = min(candidates, key=lambda i: (counts[i], not bits[i][j], rng.random()))
                assigned[j].add(i)
                counts[i] += 1
        for j in order:
            extra = [i for i in range(len(parents)) if bits[i][j] and i not in assigned[j]]
            rng.shuffle(extra)
            for i in extra:
                if len(assigned[j]) < high and counts[i] < limit:
                    assigned[j].add(i)
                    counts[i] += 1
            for i in sorted(assigned[j]):
                connect(parents[i], children[j])
    for i, a in enumerate(nodes):
        for b in nodes[i+1:]:
            gap = abs(a['level']-b['level'])
            p = cfg['peer_probability'] if gap == 0 else cfg['skip_probability'] if gap == 2 else 0
            if p and rng.random() < p:
                connect(a['id'], b['id'])
    data = dict(schema_version=1, seed=seed, generator_config=cfg, units=dict(capacity='synthetic traffic units', latency='ms', time='hours'), nodes=nodes, links=links)
    assert Graph(data).connected()
    return data
