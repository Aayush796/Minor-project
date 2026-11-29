# Event-Delta Experience Dataset, schema version 1

## Organization

```text
dataset/
  graph_0001/
    base_graph.json
    scenario_0001/
      manifest.json
      events.jsonl
      checkpoints.jsonl
    scenario_0002/
      manifest.json
      events.jsonl
      checkpoints.jsonl
  graph_cascade_demo/
    base_graph.json
    scenario_failure/...
    scenario_recovery/...
```

One graph can have one scenario or thousands. Each scenario starts independently from the shared baseline. A demo run can use `work/demo/graph_0001` and remain outside the permanent dataset. Choosing `--graph-dir` or `dataset --out` is the explicit persistence decision; viewing alone never creates a training record.

## Base graph

`base_graph.json` stores the nominal network, fixed directional demands, routing configuration and loaded baseline once. Baseline contains component loads/attributes, routes/splits/dropped rates, empty active effects and an empty overload-timer map. Generator metadata, units, traffic generation settings and schema version provide provenance. Manually supplied bases can omit generation seeds because resolved inputs are sufficient for replay.

On a second scenario, the recorder compares the existing base's SHA-256 hash to the proposed base and rejects any difference. It will not silently replace data or reuse a scenario directory. The recorder is intended for one writer per graph directory; parallel writers and transactional crash recovery are not provided.

## Scenario manifest

The manifest stores the base hash, simulator model version, random seed, time horizon, overload delay and all resolved incident profiles. Completion adds event count and final state hash. If simulation raises an error, `complete` remains false; abrupt process termination can leave an incomplete manifest/stream. Do not consume incomplete scenarios as complete experiences. Replay is an integrity check, not an authenticity signature.

## Event stream

Each newline is one JSON object:

```json
{
  "seq": 2,
  "time": 1.0,
  "kind": "incident",
  "parent_seq": null,
  "details": {"cause": "hardware", "kind": "nodes", "target": "A"},
  "delta": [
    {"op": "set", "path": ["nodes", "A", "capacity"], "value": 0.0}
  ],
  "state_sha256": "..."
}
```

This abbreviated example omits the additional effect/status fields a real incident changes. Event types are `incident`, `recovery`, `rerouting_completed`, `overload_detection`, `overload_failure`, `cascade_stabilized`, and `simulation_end`.

Deltas are **ordered assignments/deletions**, not numerical additions. Reconstruct by copying the baseline and applying events in sequence. `set` stores the new value at a dictionary-key path; `delete` removes the key. Lists such as a changed demand's path allocation list are replaced as a unit. Unchanged components/demands are omitted. Tiny internal split allocations are never individually recorded; they are coalesced into the completed reroute. There is no repeated wall-clock sampling.

Numeric changes are lossless at Python/JSON precision: rounding thresholds are not used to suppress small changes, because that would break exact reconstruction. Numeric type changes are retained as well. The recorder keeps only the previous state in memory for diffing. A global reroute may legitimately change many routes, so delta size is workload dependent; a universal compression ratio is not promised.

An incident checkpoint is the instantaneous state after the physical change and before rerouting. Its old route/load allocation can still mention a just-failed component. The next `rerouting_completed` checkpoint is the recomputed feasible allocation. Event kinds distinguish these states, so a later consumer can choose post-routing states without mistaking transient allocations for valid routes.

## Compact checkpoints

`checkpoints.jsonl` contains a baseline entry (`seq=0`) and one entry per decision event with sequence, time, reason, byte offsets into `events.jsonl`, and state hash. These are **logical checkpoints/index entries, not full snapshots**. This is the storage-saving choice. Reconstructing checkpoint k requires applying the prefix of k deltas from the base; byte offsets identify event records but cannot replace that replay prefix. No periodic full-state cache is persisted.

The timeline retains overload onset/deadline tokens, active effects, incident recovery times, demand allocations and causal references. Thus later work can reconstruct decision states and the observed next events without fabricating labels now. There is no learning or predictive knowledge extraction at this stage.

## Verify or reconstruct

From the repository root:

```sh
python3 -m commsim replay --graph-dir dataset/graph_cascade_demo --scenario scenario_failure
python3 -m commsim replay --graph-dir dataset/graph_cascade_demo --scenario scenario_failure --seq 4 --out work/state_at_4.json
```

Replay verifies the base hash, consecutive sequence numbers and every applied state hash. Full replay also verifies event count and final hash. Out-of-range sequence requests fail. Output files are not overwritten by the CLI.

The graph viewer embeds the same base and deltas and reconstructs the selected event locally; it does not need a service or duplicate graph snapshots. Exporting a viewer first performs Python replay validation.
