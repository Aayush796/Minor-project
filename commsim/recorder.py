"""Lossless decision-boundary deltas, immutable base, indexed checkpoints."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, allow_nan=False)+'\n')


def difference(before, after, path=()):
    if isinstance(before, dict) and isinstance(after, dict):
        operations = []
        for key in sorted(before.keys()-after.keys()):
            operations.append(dict(op='delete', path=list(path+(key,))))
        for key in sorted(after):
            if key not in before:
                operations.append(dict(op='set', path=list(path+(key,)), value=deepcopy(after[key])))
            else:
                operations.extend(difference(before[key], after[key], path+(key,)))
        return operations
    return [] if canonical(before) == canonical(after) else [dict(op='set', path=list(path), value=deepcopy(after))]


def apply(state, operations):
    for op in operations:
        parent = state
        for key in op['path'][:-1]:
            parent = parent[key]
        key = op['path'][-1]
        if op['op'] == 'delete':
            del parent[key]
        elif op['op'] == 'set':
            parent[key] = deepcopy(op['value'])
        else:
            raise ValueError('Unknown delta operation')
    return state


class Recorder:
    def __init__(self, graph_dir, scenario_id, base, metadata):
        if not scenario_id or Path(scenario_id).name != scenario_id or scenario_id in ('.', '..'):
            raise ValueError('Invalid scenario ID')
        root = Path(graph_dir)
        root.mkdir(parents=True, exist_ok=True)
        base_path = root/'base_graph.json'
        # Exclusive creation prevents silent overwrite of a shared base graph.
        try:
            with base_path.open('x') as f:
                f.write(json.dumps(base, indent=2, allow_nan=False)+'\n')
        except FileExistsError:
            if digest(json.loads(base_path.read_text())) != digest(base):
                raise ValueError('Existing base differs; choose another graph directory')
        self.path = root/scenario_id
        self.path.mkdir()  # Never overwrite an existing scenario.
        self.previous = deepcopy(base['baseline'])
        self.seq = 0
        self.events = (self.path/'events.jsonl').open('wb')
        self.checkpoints = (self.path/'checkpoints.jsonl').open('w')
        self.metadata = dict(schema_version=1, base_sha256=digest(base), **metadata, complete=False)
        write_json(self.path/'manifest.json', self.metadata)
        self.checkpoints.write(canonical(dict(seq=0, time=0, event_offset=None, next_offset=0, reason='baseline', state_sha256=digest(self.previous)))+'\n')

    def record(self, time, kind, state, details=None, parent_seq=None):
        self.seq += 1
        event = dict(seq=self.seq, time=time, kind=kind, parent_seq=parent_seq,
                     details=details or {}, delta=difference(self.previous, state), state_sha256=digest(state))
        offset = self.events.tell()
        self.events.write((canonical(event)+'\n').encode())
        self.checkpoints.write(canonical(dict(seq=self.seq, time=time, reason=kind, event_offset=offset, next_offset=self.events.tell(), state_sha256=event['state_sha256']))+'\n')
        self.previous = deepcopy(state)
        return self.seq

    def close(self, complete=True):
        self.events.close()
        self.checkpoints.close()
        self.metadata.update(complete=complete, event_count=self.seq, final_state_sha256=digest(self.previous))
        write_json(self.path/'manifest.json', self.metadata)


def replay(graph_dir, scenario_id, until_seq=None):
    root = Path(graph_dir)
    base = json.loads((root/'base_graph.json').read_text())
    manifest = json.loads((root/scenario_id/'manifest.json').read_text())
    if digest(base) != manifest['base_sha256']:
        raise ValueError('Base hash mismatch')
    if until_seq is not None and (type(until_seq) is not int or until_seq < 0 or until_seq > manifest['event_count']):
        raise ValueError('Checkpoint sequence out of range')
    state, last = deepcopy(base['baseline']), 0
    with (root/scenario_id/'events.jsonl').open() as f:
        for line in f:
            row = json.loads(line)
            if until_seq is not None and row['seq'] > until_seq:
                break
            if row['seq'] != last+1:
                raise ValueError('Event sequence gap')
            apply(state, row['delta'])
            if digest(state) != row['state_sha256']:
                raise ValueError(f"Replay mismatch at event {row['seq']}")
            last = row['seq']
    if until_seq is None and (last != manifest['event_count'] or digest(state) != manifest['final_state_sha256']):
        raise ValueError('Truncated or corrupt event stream')
    return state
