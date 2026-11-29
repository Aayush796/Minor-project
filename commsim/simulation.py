"""Event-driven rerouting and continuous-duration overload timers."""
from copy import deepcopy
from dataclasses import asdict
import heapq
import itertools
from .graph import Graph, positive
from .routing import route, RoutingConfig
from .incidents import resolve, refresh
from .recorder import Recorder


def baseline(network, demands, config=None):
    cfg = config or RoutingConfig()
    graph = Graph(network)
    state = route(graph, graph.initial_state(), demands, cfg)
    state['overload'] = {}
    return dict(schema_version=1, network=network, demands=demands, routing_config=asdict(cfg), baseline=state)


def simulate(base, incident_inputs, graph_dir, scenario_id, seed=44, horizon=12.0, overload_delay=.5):
    positive(horizon, 'horizon')
    positive(overload_delay, 'overload delay')
    graph = Graph(base['network'])
    cfg = RoutingConfig(**base['routing_config'])
    state = deepcopy(base['baseline'])
    incidents = resolve(graph, incident_inputs, seed)
    recorder = Recorder(graph_dir, scenario_id, base, dict(seed=seed, horizon=horizon, overload_delay=overload_delay, resolved_incidents=incidents, model_version='0.1.0'))
    queue, counter, generations = [], itertools.count(), itertools.count()

    def schedule(time, priority, kind, payload):
        heapq.heappush(queue, (time, priority, next(counter), kind, payload))

    def monitor(time, parent):
        changed = False
        for kind in ('nodes', 'links'):
            for target, c in state[kind].items():
                key = kind+'/'+target
                overloaded = c['status'] != 'failed' and c['load'] > c['capacity']+1e-8
                if overloaded and key not in state['overload']:
                    token = next(generations)
                    state['overload'][key] = dict(since=time, due=time+overload_delay, token=token, parent_seq=parent)
                    schedule(time+overload_delay, 2, 'overload_failure', dict(kind=kind, target=target, token=token))
                    changed = True
                elif not overloaded and key in state['overload']:
                    del state['overload'][key]
                    changed = True
        if changed:
            recorder.record(time, 'overload_detection', state, dict(rule='load > nominal effective capacity continuously for delay'), parent)
        if not state['overload']:
            recorder.record(time, 'cascade_stabilized', state, dict(scope='current topology; future incidents/recoveries may remain'), parent)

    for incident in incidents:
        schedule(incident['time'], 1, 'incident', incident)
        if incident['recovery_at'] is not None:
            schedule(incident['recovery_at'], 0, 'recovery', incident)
    try:
        monitor(0.0, 0)
        while queue and queue[0][0] <= horizon:
            time, _, _, kind, payload = heapq.heappop(queue)
            if kind == 'overload_failure':
                # Fail all components whose deadlines coincide against the same load state.
                batch = [payload]
                while queue and queue[0][0] == time and queue[0][3] == kind:
                    batch.append(heapq.heappop(queue)[4])
                triggers = []
                for item in batch:
                    group, target = item['kind'], item['target']
                    c = state[group][target]
                    timer = state['overload'].get(group+'/'+target)
                    if not timer or timer['token'] != item['token']:
                        continue
                    if c['load'] <= c['capacity']+1e-8 or c['status'] == 'failed':
                        continue
                    details = {**item, 'since': timer['since'], 'load_at_failure': c['load'], 'capacity_at_failure': c['capacity']}
                    c['effects']['cascade'] = dict(capacity_factor=0.0, latency_factor=1.0, reliability_factor=1.0)
                    del state['overload'][group+'/'+target]
                    refresh(graph, state, group, target)
                    triggers.append(recorder.record(time, kind, state, details, timer['parent_seq']))
                if not triggers:
                    continue
            else:
                group, target = payload['kind'], payload['target']
                c = state[group][target]
                if kind == 'incident':
                    c['effects']['incident:'+payload['id']] = payload['effect']
                else:
                    c['effects'].pop('incident:'+payload['id'], None)
                refresh(graph, state, group, target)
                triggers = [recorder.record(time, kind, state, payload)]
            route(graph, state, base['demands'], cfg)
            routed_seq = recorder.record(time, 'rerouting_completed', state, dict(trigger_seqs=triggers), triggers[0])
            monitor(time, routed_seq)
        recorder.record(horizon, 'simulation_end', state, dict(reason='horizon', unresolved_overloads=len(state['overload']), future_incidents=sum(i['time'] > horizon for i in incidents), future_recoveries=sum(i['recovery_at'] is not None and i['recovery_at'] > horizon for i in incidents)))
        recorder.close()
    except Exception:
        recorder.close(complete=False)
        raise
    return state, recorder.path
