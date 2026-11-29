"""Custom undirected graph; each physical link shares capacity in both directions."""
from dataclasses import dataclass, asdict
import math


@dataclass
class Node:
    id: str
    level: int
    capacity: float
    latency: float
    reliability: float


@dataclass
class Link:
    id: str
    source: str
    target: str
    capacity: float
    latency: float
    reliability: float


def positive(value, name, allow_zero=False):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or (value < 0 if allow_zero else value <= 0):
        raise ValueError(f"{name} must be finite and {'nonnegative' if allow_zero else 'positive'}")


class Graph:
    def __init__(self, data):
        if data.get('schema_version') != 1:
            raise ValueError('Unsupported graph schema')
        self.nodes, self.links, self.adjacency = {}, {}, {}
        for row in data['nodes']:
            node = Node(**row)
            if not isinstance(node.id, str) or not node.id or node.id in self.nodes:
                raise ValueError('Empty or duplicate node id')
            if type(node.level) is not int or node.level < 1:
                raise ValueError('Invalid hierarchy level')
            self._validate(node)
            self.nodes[node.id] = node
            self.adjacency[node.id] = []
        if not self.nodes:
            raise ValueError('Graph must contain nodes')
        pairs = set()
        for row in data['links']:
            link = Link(**row)
            pair = tuple(sorted((link.source, link.target)))
            if not isinstance(link.id, str) or not link.id or link.id in self.links or pair in pairs or link.source == link.target:
                raise ValueError('Invalid/duplicate link')
            if link.source not in self.nodes or link.target not in self.nodes:
                raise ValueError('Link endpoint missing')
            self._validate(link)
            self.links[link.id] = link
            pairs.add(pair)
            self.adjacency[link.source].append((link.target, link.id))
            self.adjacency[link.target].append((link.source, link.id))

    @staticmethod
    def _validate(component):
        positive(component.capacity, 'capacity')
        positive(component.latency, 'latency', True)
        positive(component.reliability, 'reliability')
        if component.reliability > 1:
            raise ValueError('Reliability must be <= 1')

    def initial_state(self):
        return {**{kind: {key: {field: getattr(c, field) for field in ('capacity', 'latency', 'reliability')} | {'load': 0.0, 'status': 'active', 'effects': {}} for key, c in components.items()} for kind, components in [('nodes', self.nodes), ('links', self.links)]}, 'routes': {}}

    def connected(self):
        seen, pending = set(), [next(iter(self.nodes))]
        while pending:
            node = pending.pop()
            if node not in seen:
                seen.add(node)
                pending.extend(n for n, _ in self.adjacency[node])
        return len(seen) == len(self.nodes)
