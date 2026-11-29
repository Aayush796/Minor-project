# Model and algorithm contract

## 1. Topology

Level 1 has exactly one HQ. Defaults sample 2–4, 5–8, and 9–14 nodes at levels 2–4. Each parent's Bernoulli bit-vector proposes connections to the next level. Constraint repair gives every child at least one upstream neighbor, at most two, and limits a parent's adjacent-level fanout to 12. When fewer parents exist than the requested upstream minimum, that minimum is capped by the available parent count. Impossible fanout settings are rejected. Counts/ranges and probabilities are configurable in `configs/generator.json`.

The repair first balances mandatory assignments, using random bits to break equal-load ties, then admits optional sampled parents within limits. Therefore the final graph is deliberately not an unconstrained Bernoulli sample. Optional same-level links and links skipping exactly one level provide backup paths. Fanout limits apply to immediate next-level links, not these backup links. Every node has an upstream chain to HQ, so the generated graph is connected. Multiple parents are permitted: this is a hierarchy, not a tree. Capacities are sampled by level, with link capacity based on the deeper endpoint.

## 2. Graph construction

`Graph` constructs maps of `Node` and `Link` instances and `adjacency[node_id] = [(neighbor_id, link_id), ...]`. Each physical link is inserted into both endpoint adjacency lists, but its load/capacity live in one shared record. Self-links, duplicate IDs, duplicate endpoint pairs, absent endpoints, non-finite values, nonpositive capacity and invalid reliability are rejected. No graph construction or routing is delegated to NetworkX.

Nominal attributes are immutable inputs. Mutable scenario state holds effective capacity, latency, reliability, load, status and active incident effects separately. Failed nodes remain in topology for reconstruction and recovery, but the router excludes them.

## 3. Traffic

For each ordered pair, sample whether a demand exists and then its rate:

| Relationship | Probability | Rate before scale | Priority |
|---|---:|---:|---:|
| HQ ↔ another node | 0.70 | 8–20 | 0 |
| Ancestor ↔ descendant | 0.45 | 4–12 | 1 |
| Same level | 0.18 | 2–7 | 2 |
| Other | 0.06 | 1–5 | 3 |

Default scale is 0.65. Ancestry follows upward links, including backup skip links. Demands are directional; links have shared bidirectional capacity. Traffic is a steady rate, not a number of packets. The base stores all resolved demands, plus generation seed and scale for CLI-generated datasets.

## 4. Routing and loads

For a candidate step along edge e into node v, cost is:

```text
w_latency × (latency_e + latency_v) / 20
+ w_congestion × [(load_e / capacity_e)^2 + (load_v / capacity_v)^2]
+ w_reliability × -ln(reliability_e × reliability_v)
+ w_hop
+ w_capacity × 100 / min(capacity_e, capacity_v)
```

Defaults are 1, 3, 4, 0.3 and 0.5 respectively. All weights are configurable through `RoutingConfig`. The 20 ms and 100 traffic-unit reference values normalize terms for the synthetic defaults. Source-node attributes are constant across alternatives for one demand, so its cost is omitted; its capacity still constrains every split.

Custom Dijkstra finds a lowest-cost path over positive residual capacities. Residual capacity is `effective_capacity × headroom − current_load`. The default admits 25% temporary headroom. The router allocates at most one eighth of a demand at a time, recalculates congestion-sensitive paths, and uses up to four distinct paths per demand. Once the path limit is reached, it fills the chosen path with the most residual room. Unallocatable traffic is recorded as `dropped` (unserved rate). Paths are simple because nonnegative-cost Dijkstra does not accept repeated equal-distance relaxations.

Each allocation adds its amount once to every node and link in the path, including source and destination. Thus `offered = sum(path allocations) + dropped`; load is exactly the sum of allocations traversing a component. Rerouting clears all previous loads and recomputes all fixed demands in priority/ID order. This avoids double-counting and rebalances after recovery, but is a global greedy reroute rather than a locally incremental optimizer. Demand order can affect admission and does not guarantee fairness.

Default routing allows transient overload. A healthy baseline is desirable but not imposed by scaling capacities after observing loads: if baseline demand is already excessive, the monitor starts timers at time zero. The supplied generated example and controlled diamond both have healthy baselines. Users can adjust demand scale, capacity ranges or headroom explicitly.

## 5. Cause-specific incidents

Incident inputs contain `id` (optional), `time`, `cause`, `kind` (`nodes` or `links`), `target`, optional `severity` in (0,1], and optional `duration` in hours. IDs must be unique. Environmental regions can be represented by multiple same-time incidents targeting their component set; automatic geographic region selection is not implemented.

| Cause | Effect | Recovery |
|---|---|---|
| hardware / equipment | capacity = 0 | permanent |
| power_loss | node capacity = 0 | sampled 1–6 h unless explicitly supplied |
| environmental | capacity × (1−s), latency × (1+2s), reliability × (1−0.3s) | sampled 1–6 h or supplied |
| software | node capacity × (1−s), latency × (1+3s) | sampled 1–6 h or supplied |
| link_degradation | selected link: capacity × (1−s), latency × (1+2s), reliability × (1−0.3s) | sampled 1–6 h or supplied |
| maintenance | capacity × (1−s), full outage when s=1 | **duration must be supplied** |
| external | 40% probability of outage; otherwise environmental profile | sampled 1–6 h or supplied |

Unspecified severity is sampled uniformly from 0.25–0.70. These are simulation settings, not empirical claims. Power loss and software faults require node targets; link degradation requires a link. Hardware/equipment failures reject a recovery duration.

Effects compose multiplicatively against nominal attributes. Recovery removes only its incident ID. A component with concurrent hardware or cascade failure therefore stays failed when a temporary effect expires. Resolved effect factors and absolute recovery times are stored in the scenario manifest; no rerolling is needed for replay.

## 6. Event-driven dynamics and cascades

A heap ordered by `(time, priority, insertion_order)` holds initial incidents, recoveries and overload deadlines. No per-minute/per-second loop exists. At the same time, recoveries run before new incidents, which run before overload deadlines. Equal-time incidents/recoveries are processed in input insertion order, with rerouting after each; these are deterministic intermediate decision states, not a simultaneous physical transient model.

After a network change: apply its effects → record the change → reroute → record routing deltas → monitor overload. A live component with `load > effective_capacity + 1e-8` starts a deadline at `now + overload_delay`. Continued overload preserves the original deadline. Relief clears the timer; generation tokens prevent stale heap entries from firing. Failed components do not receive overload timers.

All still-valid overload deadlines at the same timestamp fail their components as a batch before the next reroute. This avoids arbitrarily rescuing one already-due component by failing another first. Cascade failure sets capacity to zero for the remainder of the scenario. Its event records load, capacity, overload start time and the causal rerouting event. No separate random cascade coin toss or impact score is used.

When no overload timer remains, record stabilization **for the current state**. Later scheduled incidents or recoveries can change it again. Simulation ends at the explicit horizon and records unresolved timers and future incidents/recoveries, so a time-limited run is not mislabeled as fully recovered. Latencies affect routing choice, not queue propagation time.

## 7. Limits and computational cost

This first stage uses one traffic matrix per graph, fixed throughout its scenarios. For a different traffic matrix use a different graph dataset directory/base. Adding/removing topology during a scenario and resuming a simulation from a checkpoint are not implemented; checkpoints reconstruct state for inspection and later dataset consumption.

Topology and traffic pair sampling are O(N²). One Dijkstra search is approximately O((N+E) log N). It runs repeatedly per admitted demand and again after each changing event. This is suitable for a transparent minor-project implementation, but hundreds of nodes or thousands of graph/scenario combinations should be measured with the chosen settings before a long run. There is no claim of production-scale performance or realism.
