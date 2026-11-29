from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import pandas as pd

from commsim.graph import Graph
from commsim.recorder import replay
from commsim.ai.features import component_features
from commsim.ai.build_dataset import find_prediction_point, load_jsonl


def predict_scenario(
    data_root: Path,
    graph_id: str,
    scenario_id: str,
    model_path: Path,
) -> dict:
    graph_dir = data_root / graph_id
    scenario_dir = graph_dir / scenario_id

    events_path = scenario_dir / "events.jsonl"
    base_path = graph_dir / "base_graph.json"

    if not events_path.exists():
        raise FileNotFoundError(f"Events file not found: {events_path}")

    if not base_path.exists():
        raise FileNotFoundError(f"Base graph not found: {base_path}")

    # Load model
    bundle = joblib.load(model_path)
    model = bundle["model"]
    features = bundle["features"]

    # Load graph and events
    base = json.loads(base_path.read_text(encoding="utf-8"))
    events = load_jsonl(events_path)

    prediction_info = find_prediction_point(events)

    if prediction_info is None:
        raise ValueError(
            f"No valid prediction point found for "
            f"{graph_id}/{scenario_id}"
        )

    prediction_seq, _ = prediction_info

    incident = next(
        event for event in events
        if event["kind"] == "incident"
    )

    incident_details = incident["details"]

    # Reconstruct simulator state at prediction point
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

    # Add incident-level features used during training
    for row in component_rows:
        row["incident_severity"] = incident_details.get(
            "severity", 0.0
        )
        row["incident_duration"] = incident_details.get(
            "duration"
        ) or 0.0

    df = pd.DataFrame(component_rows)

    X = df[features]

    probabilities = model.predict_proba(X)[:, 1]

    df["failure_probability"] = probabilities

    df = df.sort_values(
        "failure_probability",
        ascending=False,
    )

    # Convert prediction results into JSON-friendly data
    components = []

    for _, row in df.head(15).iterrows():
        components.append({
            "component_id": str(row["component_id"]),
            "component_type": str(row["component_type"]),
            "load_ratio": float(row["load_ratio"]),
            "risk": float(row["failure_probability"]),
        })

    return {
        "graph_id": graph_id,
        "scenario_id": scenario_id,
        "prediction_seq": int(prediction_seq),
        "incident": {
            "target": incident_details["target"],
            "severity": float(
                incident_details.get("severity", 0.0)
            ),
            "duration": float(
                incident_details.get("duration") or 0.0
            ),
        },
        "components": components,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Predict cascading-failure risk."
    )

    parser.add_argument(
        "--data-root",
        required=True,
        help="Root directory containing graph directories.",
    )

    parser.add_argument(
        "--graph",
        required=True,
        help="Graph directory name.",
    )

    parser.add_argument(
        "--scenario",
        required=True,
        help="Scenario directory name.",
    )

    parser.add_argument(
        "--model",
        default="./dataset/cascade_model.joblib",
        help="Path to trained model.",
    )

    args = parser.parse_args()

    result = predict_scenario(
        Path(args.data_root),
        args.graph,
        args.scenario,
        Path(args.model),
    )

    print()
    print("=" * 70)
    print("CASCADE FAILURE PREDICTION")
    print("=" * 70)

    print(f"Graph:       {result['graph_id']}")
    print(f"Scenario:    {result['scenario_id']}")
    print(f"Prediction:  event sequence {result['prediction_seq']}")
    print(f"Incident:    {result['incident']['target']}")
    print()

    print("Highest-risk components:")
    print()

    print(
        f"{'Component':20s}"
        f"{'Type':10s}"
        f"{'Load Ratio':12s}"
        f"{'Risk':10s}"
    )

    print("-" * 55)

    for row in result["components"]:
        print(
            f"{row['component_id']:20s}"
            f"{row['component_type']:10s}"
            f"{row['load_ratio']:12.3f}"
            f"{row['risk'] * 100:8.1f}%"
        )


if __name__ == "__main__":
    main()