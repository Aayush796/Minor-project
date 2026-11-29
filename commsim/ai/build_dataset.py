from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from commsim.graph import Graph
from commsim.recorder import replay
from commsim.ai.features import component_features


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Load a JSON Lines file."""
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def find_prediction_point(events: list[dict[str, Any]]) -> tuple[int, dict[str, Any]] | None:
    """Find the first incident followed by its rerouting completion.

    The prediction point is the rerouting_completed event triggered by
    the initial incident.
    """
    incident = next(
        (event for event in events if event["kind"] == "incident"),
        None,
    )

    if incident is None:
        return None

    incident_seq = incident["seq"]

    for event in events:
        if event["kind"] != "rerouting_completed":
            continue

        trigger_seqs = event["details"].get("trigger_seqs", [])

        if incident_seq in trigger_seqs:
            return event["seq"], incident["details"]

    return None


def build_scenario_rows(
    graph_dir: Path,
    scenario_id: str,
) -> list[dict[str, Any]]:
    """Create training rows for one scenario."""
    base_path = graph_dir / "base_graph.json"
    scenario_dir = graph_dir / scenario_id
    events_path = scenario_dir / "events.jsonl"

    base = json.loads(base_path.read_text(encoding="utf-8"))
    events = load_jsonl(events_path)

    prediction_info = find_prediction_point(events)

    if prediction_info is None:
        print(f"Skipping {graph_dir.name}/{scenario_id}: no prediction point")
        return []

    prediction_seq, _ = prediction_info

    # Do not use scenarios where failures happened before the
    # prediction point. Those are already in a cascade before
    # the AI gets its chance to predict.
    early_failures = [
        event
        for event in events
        if event["kind"] == "overload_failure"
        and event["seq"] <= prediction_seq
    ]

    if early_failures:
        print(
            f"Skipping {graph_dir.name}/{scenario_id}: "
            f"cascade already started before prediction point"
        )
        return []

    incident = next(
        event for event in events
        if event["kind"] == "incident"
    )

    incident_details = incident["details"]
    state = replay(
        str(graph_dir),
        scenario_id,
        until_seq=prediction_seq,
    )

    graph = Graph(base["network"])

    component_rows = component_features(
        graph,
        state,
        incident_target=incident_details["target"],
    )

    # Find every component that eventually fails after the
    # prediction point.
    future_failures = {
        f"{event['details']['kind']}/{event['details']['target']}"
        for event in events
        if (
            event["kind"] == "overload_failure"
            and event["seq"] > prediction_seq
        )
    }

    graph_name = graph_dir.name

    rows = []

    for row in component_rows:
        component_key = (
            f"{'nodes' if row['component_type'] == 'node' else 'links'}"
            f"/{row['component_id']}"
        )

        output = dict(row)

        output.update(
            {
                "graph_id": graph_name,
                "scenario_id": scenario_id,
                "scenario_group": f"{graph_name}/{scenario_id}",
                "prediction_seq": prediction_seq,
                "prediction_time": next(
                    event["time"]
                    for event in events
                    if event["seq"] == prediction_seq
                ),
                "incident_target": incident_details["target"],
                "incident_cause": incident_details.get("cause", ""),
                "incident_severity": incident_details.get("severity", 0.0),
                "incident_duration": incident_details.get("duration", 0.0),
                "label": int(component_key in future_failures),
            }
        )

        rows.append(output)

    print(
        f"{graph_name}/{scenario_id}: "
        f"{len(rows)} components, "
        f"{sum(row['label'] for row in rows)} positive labels"
    )

    return rows


def find_graph_directories(data_root: Path) -> list[Path]:
    """Find directories containing base_graph.json."""
    return sorted(
        path.parent
        for path in data_root.rglob("base_graph.json")
    )


def build_dataset(data_root: Path, output_path: Path) -> None:
    """Build the complete CSV dataset."""
    all_rows: list[dict[str, Any]] = []

    graph_dirs = find_graph_directories(data_root)

    if not graph_dirs:
        raise ValueError(
            f"No graph directories found under {data_root}"
        )

    for graph_dir in graph_dirs:
        scenario_dirs = sorted(
            path
            for path in graph_dir.iterdir()
            if path.is_dir()
            and (path / "events.jsonl").exists()
        )

        for scenario_dir in scenario_dirs:
            rows = build_scenario_rows(
                graph_dir,
                scenario_dir.name,
            )
            all_rows.extend(rows)

    if not all_rows:
        raise ValueError("No usable training examples were found.")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = list(all_rows[0].keys())

    with output_path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=fieldnames,
        )
        writer.writeheader()
        writer.writerows(all_rows)

    positives = sum(row["label"] for row in all_rows)

    print()
    print("Dataset created successfully.")
    print(f"Rows: {len(all_rows)}")
    print(f"Positive labels: {positives}")
    print(f"Negative labels: {len(all_rows) - positives}")
    print(f"Output: {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build cascading-failure ML dataset."
    )

    parser.add_argument(
        "--data-root",
        required=True,
        help="Root directory containing graph_* directories.",
    )

    parser.add_argument(
        "--output",
        default="./dataset/ai_training.csv",
        help="Output CSV path.",
    )

    args = parser.parse_args()

    build_dataset(
        Path(args.data_root),
        Path(args.output),
    )


if __name__ == "__main__":
    main()