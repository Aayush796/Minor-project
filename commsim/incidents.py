"""Resolve cause-specific incident inputs into reproducible physical effects."""
import random
from .graph import positive

CAUSES = ('hardware', 'equipment', 'power_loss', 'environmental', 'software', 'link_degradation', 'maintenance', 'external')


def resolve(graph, rows, seed):
    rng, result, seen = random.Random(seed), [], set()
    for i, row in enumerate(rows):
        row = dict(row)
        iid = row.get('id', f'I{i+1:04d}')
        cause, kind, target = row['cause'], row['kind'], row['target']
        if not isinstance(iid, str) or not iid or iid in seen:
            raise ValueError('Incident IDs must be unique nonempty strings')
        seen.add(iid)
        if cause not in CAUSES or kind not in ('nodes', 'links') or target not in getattr(graph, kind):
            raise ValueError('Unknown incident cause or target')
        if (cause == 'link_degradation' and kind != 'links') or (cause in ('software', 'power_loss') and kind != 'nodes'):
            raise ValueError('Incident cause incompatible with component kind')
        time = row.get('time', 1.0)
        positive(time, 'incident time', True)
        severity = row.get('severity', rng.uniform(.25, .7))
        positive(severity, 'severity')
        if severity > 1:
            raise ValueError('Severity must be <= 1')
        duration = row.get('duration')
        if cause == 'maintenance' and duration is None:
            raise ValueError('Maintenance requires an explicit duration in hours')
        if cause in ('hardware', 'equipment'):
            if duration is not None:
                raise ValueError('Hardware/equipment failure is permanent')
            capacity, latency, reliability = 0.0, 1.0, 1.0
        else:
            if duration is None:
                duration = round(rng.uniform(1, 6), 6)
            positive(duration, 'recovery duration')
            if cause == 'power_loss':
                capacity, latency, reliability = 0.0, 1.0, 1.0
            elif cause == 'software':
                capacity, latency, reliability = 1-severity, 1+3*severity, 1.0
            elif cause == 'maintenance':
                capacity, latency, reliability = 1-severity, 1.0, 1.0
            elif cause == 'external' and rng.random() < .4:
                capacity, latency, reliability = 0.0, 1.0, 1.0
            else:
                capacity, latency, reliability = 1-severity, 1+2*severity, 1-.3*severity
        result.append(dict(id=iid, cause=cause, kind=kind, target=target, time=time,
                           severity=severity, duration=duration,
                           effect=dict(capacity_factor=capacity, latency_factor=latency, reliability_factor=reliability),
                           recovery_at=None if duration is None else time+duration))
    return result


def refresh(graph, state, kind, target):
    """Compose concurrent effects multiplicatively against immutable nominal values."""
    nominal = getattr(graph, kind)[target]
    current = state[kind][target]
    for field in ('capacity', 'latency', 'reliability'):
        value = getattr(nominal, field)
        for effect in current['effects'].values():
            value *= effect[field+'_factor']
        current[field] = value
    current['status'] = 'failed' if current['capacity'] <= 0 else 'degraded' if current['effects'] else 'active'
