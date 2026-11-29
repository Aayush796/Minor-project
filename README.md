# Hierarchical Communication Network Experience Recorder

A from-scratch, synthetic network simulator for the minor project **AI and Graph-Based Cascading Impact Analysis and Assessment in Military Communication Networks**.

This repository implements only the finalized first stage: network generation → custom graph → traffic → routing → loads → visualization → incidents → rerouting → overload cascades → Event-Delta Recorder. It contains **no impact scoring, GNN, training, prediction, or model evaluation**.

**Start with [the serial build guide](docs/01_BUILD_GUIDE.md).** It explains each step, its file, input, output, and executable commands from repository creation onward.

## Connected app — start here

Double-click **Start App.command** in this repository to open the local Network Studio app. It connects manual graph drawing and random generation to traffic, routing, incidents, replay and the experience library. No cloud hosting or package installation is required. Keep the launcher window open while using the app.

See [the connected app guide](docs/05_CONNECTED_APP.md) for controls, saving, and a professor demonstration. The earlier offline HTML files remain useful recordings and now link back to the running app.

## Location and quick run

The actual repository root is:

```text
/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project
```

Requires Python 3.10+ and a modern browser. No Python packages, NetworkX, browser libraries, CDN access, or server are required. Tested with Python 3.13.7.

```sh
cd /Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project
python3 -m unittest discover -s tests -v
python3 -m commsim replay --graph-dir dataset/graph_0001 --scenario scenario_0001
```

Open `examples/loaded_graph.html` in your browser. It embeds its data and works offline. Step through events, inspect nodes/links, select a demand to highlight its split paths, pan, zoom, or expand the accessible load table. Node sizes encode hierarchy; colors encode utilization; edge widths encode traffic; dashed components indicate degradation. The viewer replays recorded experiments; incident inputs are supplied through the JSON/command-line workflow.

## Included examples

| File | What it demonstrates |
|---|---|
| `examples/network.json` | Seeded hierarchical network, nominal node/link attributes, units and generator settings |
| `examples/demands.json` | Hierarchy-conditioned traffic rates and generation seed/scale |
| `examples/loaded_base.json` | Teaching intermediate: network, demands, routing settings and calculated baseline |
| `examples/baseline_graph.html` | Loaded graph before any incident |
| `examples/loaded_graph.html` | Power loss, maintenance and recovery on the generated graph |
| `examples/link_scenario.html` | Link degradation and a software fault |
| `examples/cascade_demo.html` | Controlled secondary link failures after one initial node failure |
| `examples/recovery_demo.html` | Recovery arrives before the overload deadline, preventing the secondary failures |

The teaching intermediate files intentionally expose individual build stages. **Inside each dataset graph directory, the base is stored only once.** The standalone HTML viewers are presentation exports, not dataset records.

## Repository map

```text
commsim/
  generator.py       constrained stochastic topology
  graph.py           Node, Link, Graph and custom adjacency lists
  traffic.py         hierarchy-aware directional traffic demands
  routing.py         custom weighted routing, splitting and loads
  viewer.py          offline visualization export
  viewer.html        interactive SVG replay template
  incidents.py       cause-specific effects and independent recovery
  simulation.py      event queue, rerouting and overload deadlines
  recorder.py        deltas, checkpoints, integrity verification and replay
  __main__.py        serial commands and batch dataset generation
configs/             editable generator and incident inputs
docs/                build guide, model contract and recording schema
examples/            generated JSON and offline interactive demonstrations
dataset/             one shared base per graph, multiple scenarios
tests/               correctness tests (not model evaluation)
```

## Modeling contract

This is a **synthetic, steady-state traffic-rate simulation**, not a packet emulator or calibrated representation of real military infrastructure. All capacity ranges and failure profiles are explicit project assumptions. Time is measured in hours; latency is in milliseconds; traffic and capacity share abstract units. Reliability influences routing cost; it is not an independent random-failure process.

Links are undirected with one shared capacity budget across both directions. Node load includes origin, transit and destination traffic. Traffic stays fixed within a graph's scenarios. Routing is a deterministic greedy heuristic with demand priorities, bounded splitting, and configurable weights; it does not claim globally optimal routing or fairness.

Normal effective capacity is the sustained-load threshold. The default router admits up to **1.25 × effective capacity** temporarily; overload beyond normal capacity for **0.5 simulated hours** generates permanent cascade failure. `--headroom 1` enforces strict capacity and drops excess traffic instead. This distinction makes the cascade mechanism explicit rather than manufacturing overload in a strictly capacity-limited router.

See [model details](docs/02_MODEL.md) and [dataset/replay details](docs/03_DATASET.md).

## Larger datasets

Choose a new output directory; existing datasets/scenarios are never silently overwritten:

```sh
python3 -m commsim dataset --out dataset/batch_001 --graphs 1000 --scenarios 7 --seed 100
```

This command is available; the delivered validation run used **3 graphs × 7 scenarios**, not 1,000 graphs. Graphs are processed serially; default scenarios cycle through seven cause categories and choose targets deterministically. For specific experiments, use explicit incident JSON files with `simulate`.

A normal demo can write under `work/demo/` instead of `dataset/`; it becomes part of the training-experience collection only when you deliberately choose that storage location.

## Verification

23 automated correctness checks cover topology constraints across 30 seeds; graph validation; deterministic traffic; each routing factor; multipath/load conservation; unserved traffic; disconnected/failed endpoints; strict capacity; simultaneous cascade deadlines; recovery cancellation; overlapping incidents; immutable bases; independent scenarios; cause profiles; horizon behavior; exact replay; tamper detection; and checkpoint offsets. Every scenario in the 21-scenario smoke run also passed replay hash checks.

The offline viewer was generated and its embedded data replay-verified. Automated visual/browser interaction verification could not be completed because this session's browser policy blocked local file navigation. A local preview server was also unavailable under the session's network restrictions.
