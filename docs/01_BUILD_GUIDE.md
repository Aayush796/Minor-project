# Serial build guide: start here

The repository has already been created and implemented. Read/run these steps in order to understand or reproduce the build. Commands below use the real full project path and put a fresh walkthrough in `work/walkthrough`; they do not overwrite delivered examples. If you repeat a walkthrough, choose a new folder name.

The project root is:

```text
/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project
```

## Step 1 — Create and initialize the repository

For this delivery, the following creation/init has already been done:

```sh
mkdir -p /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project
cd /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project
git init -b main
mkdir -p commsim configs docs examples dataset tests work
```

The local branch is `main`. No GitHub repository/remote is configured. `.gitignore` excludes local scratch runs, virtual environments and Python caches. This is a dependency-free Python package run from its repository root; there is no package installation step.

Check Python and enter the project:

```sh
cd /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project
python3 --version
mkdir -p /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough
```

Use Python 3.10 or later. Start your code reading with `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/commsim/__main__.py`, which exposes each build stage as a separate command.

## Step 2 — Generate the constrained stochastic hierarchical network

Implementation: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/commsim/generator.py`.

Configuration: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/configs/generator.json`.

First sample node counts per level, then capacities/latencies/reliabilities. Generate parent bit-vectors for next-level children, repair connectivity/fanout constraints, and sample backup links. Seeded randomness makes a run reproducible. These are synthetic values, not claimed real military specifications.

```sh
python3 -m commsim generate \
  --seed 42 \
  --config /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/configs/generator.json \
  --out /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/network.json
```

Output: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/network.json`.

The supplied seed 42 produces 18 nodes and 34 undirected links. Read the delivered version at `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/examples/network.json`. Each node has an ID, hierarchy level, capacity, latency and reliability; each link has endpoints and its own attributes. HQ has level 1.

## Step 3 — Build your own graph from JSON

Implementation: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/commsim/graph.py`.

`Graph(json_data)` creates custom `Node`, `Link`, and adjacency-list maps. It validates IDs, endpoints, capacities, reliability, duplicates and self-links. There is no NetworkX dependency. Run this to inspect the first graph connection:

```sh
python3 - <<'PY'
import json
from pathlib import Path
from commsim.graph import Graph
path = Path('/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/network.json')
graph = Graph(json.loads(path.read_text()))
print('Nodes:', len(graph.nodes), 'Links:', len(graph.links))
print('HQ neighbors:', graph.adjacency['HQ'])
print('Connected:', graph.connected())
PY
```

This graph stays in memory; writing another topology file would duplicate the JSON unnecessarily.

## Step 4 — Generate hierarchy-aware traffic demands

Implementation: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/commsim/traffic.py`.

HQ communication is more likely and larger than unrelated communication. Ancestor/descendant, peer, and unrelated pairs have different probability/rate ranges. Requests are directional and include amount, relationship class and priority.

```sh
python3 -m commsim traffic \
  --network /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/network.json \
  --seed 43 --scale 0.65 \
  --out /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/demands.json
```

Output: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/demands.json`.

The supplied example has 87 demands. This file records traffic-generation seed and scale alongside the resolved demands. Demands remain fixed when comparing incident scenarios on this graph.

## Step 5 — Route with the custom multipath algorithm

Implementation: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/commsim/routing.py`.

Read `shortest_path` first, then `route`. The weighted cost uses capacity, latency, reliability, congestion and hop count. The router repeatedly finds a feasible path, sends a traffic chunk, updates residual capacity and may select a different path for the next chunk. It stores each path's node IDs, link IDs and assigned traffic, plus unserved traffic per demand.

## Step 6 — Calculate and save baseline node/link loads

The same routing pass accumulates load on every used node and link. `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/commsim/simulation.py` exposes `baseline`, which bundles the network, demands, routing settings and loaded state. Steps 5 and 6 share one command because load accounting occurs as traffic is assigned:

```sh
python3 -m commsim baseline \
  --network /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/network.json \
  --demands /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/demands.json \
  --headroom 1.25 \
  --out /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/loaded_base.json
```

Output: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/loaded_base.json`.

Every demand conserves traffic: offered equals routed plus unserved. Node loads include endpoints, not only relays. The example baseline has no overload. Headroom 1.25 means temporary operation up to 125% of sustained capacity is allowed; overload starts above 100%. Use 1 for strictly capacity-limited routing, which cannot generate load-induced overload from its allocations.

## Step 7 — Open the interactive loaded graph before failures

Implementation: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/commsim/viewer.py` and `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/commsim/viewer.html`.

```sh
python3 -m commsim view-baseline \
  --base /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/loaded_base.json \
  --out /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/baseline.html
```

Open `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/baseline.html` in a browser. It is an offline file. Select components to inspect values, choose a demand to highlight its split paths, drag empty space to pan, scroll to zoom, and use Fit graph to reset. The baseline view has no incident timeline yet. The delivered ready-to-open equivalent is `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/examples/baseline_graph.html`.

## Step 8 — Define a cause-specific initial incident

Implementation: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/commsim/incidents.py`.

Read/edit `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/configs/incidents_power.json`. Its first incident causes a temporary power outage at `L2-01` at t=1 hour; recovery duration is sampled reproducibly. Its second schedules 50% maintenance degradation at `L3-01`, t=3, explicitly lasting 2 hours.

An input such as this is operational, not just a label:

```json
{"id":"maintenance-1","cause":"maintenance","kind":"nodes","target":"L3-01","time":3.0,"severity":0.5,"duration":2.0}
```

The cause model resolves severity, capacity/latency/reliability factors, and recovery time before execution. Hardware stays failed; power loss recovers; software and link degradation affect different attributes. The exact seven cause profiles are documented in `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/docs/02_MODEL.md`.

## Step 9 — Run event-driven rerouting

Implementation: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/commsim/simulation.py`.

The event queue jumps directly to the next incident, recovery or overload deadline. A changed component causes a full reallocation of the fixed demands; recovery also causes rebalancing. No unnecessary periodic rerouting occurs.

```sh
python3 -m commsim simulate \
  --base /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/loaded_base.json \
  --incidents /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/configs/incidents_power.json \
  --graph-dir /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/graph_0001 \
  --scenario scenario_0001 --seed 44 --horizon 12 --overload-delay 0.5
```

## Step 10 — Detect overload and generate cascades

This is part of the simulation in Step 9: after each reroute, the custom monitor compares actual load to effective capacity. Overload starts a continuous-duration timer. Relief invalidates the timer; sustained overload causes a new failure event. Simultaneous deadlines are handled together, followed by rerouting again.

For an easy demonstration open `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/examples/cascade_demo.html`: the healthy diamond carries 12 units across two branches whose links each support 10. At t=1, node A fails. The surviving branch carries 12, so both links HB and BT exceed normal capacity. At t=1.5 they fail and all 12 units become unserved.

Then open `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/examples/recovery_demo.html`: the same initial outage recovers at t=1.2, traffic rebalances, and no secondary failure occurs. These examples make the reason for cascade timing explicit.

## Step 11 — Save graph knowledge as Event-Delta experiences, then stop

Implementation: `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/commsim/recorder.py`.

The Step 9 command already recorded the scenario. Add a different scenario to the same graph:

```sh
python3 -m commsim simulate \
  --base /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/loaded_base.json \
  --incidents /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/configs/incidents_link.json \
  --graph-dir /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/graph_0001 \
  --scenario scenario_0002 --seed 45 --horizon 12
```

Both share exactly one `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/graph_0001/base_graph.json`. Each scenario has its own `manifest.json`, `events.jsonl`, and `checkpoints.jsonl` beneath its scenario directory. Checkpoints are compact pointers and hashes, not full repeated graphs. Internal traffic split steps are coalesced into completed rerouting events. Replay applies ordered field assignments/deletions; it does not numerically add entire event objects.

Verify exact replay and export the interactive scenario:

```sh
python3 -m commsim replay \
  --graph-dir /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/graph_0001 --scenario scenario_0001
python3 -m commsim view \
  --graph-dir /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/graph_0001 --scenario scenario_0001 \
  --out /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/work/walkthrough/scenario_0001.html
```

The graph's saved “knowledge” at this stage is the observed experience: which incident occurred, how attributes/routes/loads changed, which overload persisted, which components failed or recovered, and the causal event ordering. Nothing is trained yet. See `/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project/docs/03_DATASET.md` for the exact storage/replay contract.

## Step 12 — Check the completed scope and repository

```sh
python3 -m unittest discover -s tests -v
git status --short
```

23 correctness checks should pass. These are software tests, not the later AI/model evaluation stage. The implementation ends at the Recorder. No impact scores, GNN architecture, training loop, predictive labels, model evaluation, backend service or later dashboard has been added.

The local repository is initialized and the finished files are present. You may create the first commit with your own configured Git identity:

```sh
git add .
git commit -m "Build synthetic network simulator through Event-Delta Recorder"
```

No GitHub publishing is required to run this project.
