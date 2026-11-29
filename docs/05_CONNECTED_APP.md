# Network Studio: the connected local application

## Open it

Double-click **Start App.command** in this folder:

```text
/Users/vivekdahariya/Documents/Codex/2026-09-11/referenced-chatgpt-conversation-this-is-an/outputs/minor-project
```

It starts the Python application and opens `http://127.0.0.1:8765/` in your default browser. Keep the terminal window open while using the app. Press Control+C there when finished. If this project's app is already running on that port, the launcher opens the existing app.

Alternative, from the project folder:

```sh
python3 -m commsim.server
```

No installation, cloud account, internet service, or third-party Python package is required. The server binds only to your own computer. The HTML files under `examples/` remain offline recordings; their new **Open Network Studio** link returns to the app when it is running. The app's **Saved experiences** library opens the same underlying example recordings directly inside its canvas.

## One continuous workflow

1. **Build network.** Start an empty graph or generate one. Choose **＋ Node**, then click the canvas to place a node. Choose **↔ Connect**, then click the two endpoints. Choose **Select** to move or inspect a component. In the inspector edit IDs, hierarchy levels, node/link capacities, latency and reliability; click **Apply properties**. Link endpoints can also be changed in the inspector. Delete removes dependent links/demands/incidents. Undo/redo restores whole project edits.
2. **Traffic & routing.** Add individual source-to-target demands with amounts and priorities, or generate hierarchy-aware traffic. Each demand has Edit/Delete controls. Set temporary headroom, maximum paths, split chunks and all five route-cost weights. Click **Calculate routes & loads**. Select a traffic demand to highlight its paths and allocations.
3. **Incidents.** Choose cause, component, onset time, severity and recovery duration. Maintenance requires a duration; hardware is permanent. Add/update each incident in the schedule. Enter horizon, overload delay and random seed, then **Run simulation**. This uses the actual Python modules already built, including independent recovery effects and sustained-overload cascades.
4. **Replay & save.** Use Play, previous/next, the slider or event list. Node/link colors and loads come from reconstructed event-delta states. Select a component to inspect it, or a demand to inspect its split routes. **Save experience** stores the run in the local dataset. **Saved experiences** reloads it later, and also includes the original generated-network and controlled-cascade examples.

Switching workflow tabs preserves the current project. Changing topology, component attributes, traffic or routing invalidates calculated results. Changing scheduled incidents invalidates the recording but preserves the calculated baseline. Node positions are presentation-only. A simulation recalculates its baseline from the current inputs before executing.

## What the save buttons mean

- **Save project** downloads an editable JSON document containing graph attributes, canvas positions, demands, incidents and settings. Choose **Open JSON** to restore it. Your browser determines the download destination, usually Downloads. Open JSON also accepts the earlier generated `network.json` and `loaded_base.json` files.
- **Export network JSON** downloads just the topology and nominal attributes, compatible with the existing Python graph builder.
- **Run simulation** writes a temporary run under `work/app_runs/<run-id>/`. It is not automatically included in the permanent dataset.
- **Save experience** deliberately copies the verified run into `dataset/manual_<base-hash>/scenario_<run-id>/`. Identical base graphs, demands and routing configurations share one base file. The prefix `manual_` is a storage namespace; generated graphs saved through the app use it too. A scenario's `editor.json` stores only its display name and coordinates, without duplicating its graph.
- **Export complete recording** downloads a portable base + manifest + event/checkpoint bundle. The delta and checkpoint buttons export their individual JSONL streams. Open JSON is for editable projects/network inputs; replay of portable recording bundles is currently available through the Python format, not by importing them into the editor. Use the local library to reopen saved app recordings.

Save the project before closing/reloading the browser; the editor does not silently autosave drafts. Saved dataset experiences survive browser closure and server restart. The code has not been published online.

## Demonstration for your professor

Open **Load cascade demo** under Build network. It has four nodes, two paths, a 12-unit demand, and a hardware failure scheduled at node A.

- Go to Traffic & routing and calculate the baseline: both branches share traffic.
- Go to Incidents and run: A fails at t=1, then the surviving branch's links fail at t=1.5 after overload persists.
- Return to Incidents. Edit I1 to **Power loss**, enter **0.2 hours** for recovery, and click **Add / update incident**. Run again: recovery arrives at t=1.2, before the overload deadline, preventing those secondary failures.
- Save both experiences: they share the same base graph.
- Return to Build network, add another node or link, enter its attributes, and rerun to demonstrate manual control.

## Files added

| File | Responsibility |
|---|---|
| `Start App.command` | Double-click launcher for macOS |
| `commsim/server.py` | Local HTTP endpoints calling the existing Python generator/router/simulator/recorder |
| `app/index.html` | Connected application shell and shared graph canvas |
| `app/app.css` | Responsive editor layout and styles |
| `app/app.js` | Forms, canvas interactions, workflow navigation and replay controls |
| `app/model.mjs` | Graph edit operations, layout, reference updates and delta replay |
| `tests/test_app.py` | App-to-engine integration and local endpoint tests |
| `tests/test_editor.mjs` | Graph editing and browser-side replay logic tests |

Interactive limits are 80 nodes, 400 links, 1,200 demands and 100 incidents. The existing batch workflow remains separate for large dataset runs. The app stays within the requested scope: no impact scores, AI predictions, GNN training or model evaluation.

## Verification

29 Python tests and 5 editor-logic tests pass, including manual graph → routing → cascade → save → reload; random generation → traffic → baseline; same-base multiple scenarios; invalid inputs; and local request validation. JavaScript syntax is checked. The running app responds successfully on localhost. Visual/click-through browser QA was not performed. Optional WebMCP tools are feature-detected; no supported-context verification was performed, and the app does not depend on them.
