from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from commsim.generator import generate
from commsim.graph import Graph
from commsim.traffic import generate_demands
from commsim.simulation import baseline, simulate
from commsim.recorder import replay


def has_initial_overload(state: dict) -> bool:

    for kind in ("nodes", "links"):
        for component in state[kind].values():
            if (
                component["status"] != "failed"
                and component["capacity"] > 0
                and component["load"] > component["capacity"] + 1e-8
            ):
                return True
    return False


def load_events(graph_dir: Path, scenario_id: str) -> list[dict]:

    path = graph_dir / scenario_id / "events.jsonl"

    with path.open("r", encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def has_cascade(events: list[dict]) -> bool:
    return any(event["kind"] == "overload_failure" for event in events)


def run_scenario(
    base: dict,
    graph: Graph,
    graph_dir: Path,
    scenario_id: str,
    incident: dict,
    seed: int,
) -> list[dict]:


    simulate(
        base,
        [incident],
        graph_dir,
        scenario_id,
        seed=seed,
    )

    replay(graph_dir, scenario_id)

    return load_events(graph_dir, scenario_id)


def generate_dataset(
    output: Path,
    target_cascades: int,
    target_non_cascades: int,
    seed: int,
    scale: float,
    max_graphs: int,
    scenarios_per_graph: int,
) -> None:
    if output.exists():
        raise ValueError(f"Output directory already exists: {output}")

    output.mkdir(parents=True)

    cascade_count = 0
    non_cascade_count = 0
    graph_count = 0
    total_attempts = 0

    target_total = target_cascades + target_non_cascades

    print("Generating balanced AI training scenarios...")
    print(f"Target cascades:     {target_cascades}")
    print(f"Target non-cascades: {target_non_cascades}")
    print(f"Traffic scale:       {scale}")
    print()

    while (
        cascade_count < target_cascades
        or non_cascade_count < target_non_cascades
    ):
        if graph_count >= max_graphs:
            break

        graph_seed = seed + graph_count * 100000

        print(
            f"Generating graph {graph_count + 1}/{max_graphs} "
            f"(seed={graph_seed})..."
        )

        network = generate(graph_seed)
        graph = Graph(network)

        traffic_seed = graph_seed + 1

        demands = generate_demands(
            graph,
            traffic_seed,
            scale,
        )

        base = baseline(network, demands)

        if has_initial_overload(base["baseline"]):
            print("  Rejected: baseline network is already overloaded.")
            print()
            graph_count += 1
            continue

        base["traffic_generation"] = {
            "seed": traffic_seed,
            "scale": scale,
        }

        graph_dir = output / f"graph_{graph_count + 1:04d}"
        graph_dir.mkdir(parents=True)

        targets = list(graph.nodes)

        graph_attempts = 0
        graph_cascades = 0
        graph_non_cascades = 0

        causes = (
            "power_loss",
            "hardware",
            "software",
            "environmental",
            "maintenance",
            "external",
            "link_degradation",
        )

        for scenario_index in range(scenarios_per_graph):
            if (
                cascade_count >= target_cascades
                and non_cascade_count >= target_non_cascades
            ):
                break

            total_attempts += 1
            graph_attempts += 1

            cause = causes[scenario_index % len(causes)]

            if cause == "link_degradation" and not graph.links:
                cause = "environmental"

            if cause == "link_degradation" and graph.links:
                target = list(graph.links)[
                    scenario_index % len(graph.links)
                ]
                kind = "links"
            else:
                target = targets[
                    (scenario_index + 1) % len(targets)
                ]
                kind = "nodes"

            incident = {
                "cause": cause,
                "kind": kind,
                "target": target,
                "time": 1.0,
            }

            if cause == "maintenance":
                incident["duration"] = 2.0

            scenario_id = f"scenario_{scenario_index + 1:04d}"

            events = run_scenario(
                base,
                graph,
                graph_dir,
                scenario_id,
                incident,
                graph_seed + 2 + scenario_index,
            )

            cascade = has_cascade(events)

            if cascade:
                if cascade_count >= target_cascades:
                    print(f"  {scenario_id}: CASCADE (extra, discarded)")
                    shutil.rmtree(graph_dir / scenario_id)
                    continue

                cascade_count += 1
                graph_cascades += 1
                print(f"  {scenario_id}: CASCADE")

            else:
                if non_cascade_count >= target_non_cascades:
                    print(f"  {scenario_id}: no cascade (extra, discarded)")
                    shutil.rmtree(graph_dir / scenario_id)
                    continue

                non_cascade_count += 1
                graph_non_cascades += 1
                print(f"  {scenario_id}: no cascade")
                
                
        print(
            f"  Graph contribution: "
            f"{graph_cascades} cascades, "
            f"{graph_non_cascades} non-cascades"
        )

        print(
            f"  Overall progress: "
            f"{cascade_count}/{target_cascades} cascades, "
            f"{non_cascade_count}/{target_non_cascades} non-cascades"
        )

        print()

        graph_count += 1

    collected = cascade_count + non_cascade_count

    print("Generation complete.")
    print(f"Cascade scenarios:     {cascade_count}/{target_cascades}")
    print(
        f"Non-cascade scenarios: "
        f"{non_cascade_count}/{target_non_cascades}"
    )
    print(f"Usable scenarios:      {collected}/{target_total}")
    print(f"Graphs attempted:      {graph_count}")
    print(f"Scenario attempts:     {total_attempts}")
    print(f"Output: {output.resolve()}")

    if (
        cascade_count < target_cascades
        or non_cascade_count < target_non_cascades
    ):
        print()
        print(
            "Warning: the requested class balance could not "
            "be reached within max-graphs."
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Generate balanced training scenarios "
            "for cascading-failure prediction."
        )
    )

    parser.add_argument(
        "--out",
        required=True,
        help="Output directory.",
    )

    parser.add_argument(
        "--cascades",
        type=int,
        default=20,
        help="Target number of cascade scenarios.",
    )

    parser.add_argument(
        "--non-cascades",
        type=int,
        default=20,
        help="Target number of non-cascade scenarios.",
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=5000,
        help="Starting random seed.",
    )

    parser.add_argument(
        "--scale",
        type=float,
        default=0.75,
        help="Traffic generation scale.",
    )

    parser.add_argument(
        "--max-graphs",
        type=int,
        default=100,
        help="Maximum number of graphs to attempt.",
    )

    parser.add_argument(
        "--scenarios-per-graph",
        type=int,
        default=7,
        help="Maximum scenarios generated per graph.",
    )

    args = parser.parse_args()

    if args.cascades < 1:
        raise ValueError("Cascade count must be positive.")

    if args.non_cascades < 1:
        raise ValueError("Non-cascade count must be positive.")

    if args.max_graphs < 1:
        raise ValueError("max-graphs must be positive.")

    if args.scenarios_per_graph < 1:
        raise ValueError("scenarios-per-graph must be positive.")

    if args.scale <= 0:
        raise ValueError("Traffic scale must be positive.")

    generate_dataset(
        output=Path(args.out),
        target_cascades=args.cascades,
        target_non_cascades=args.non_cascades,
        seed=args.seed,
        scale=args.scale,
        max_graphs=args.max_graphs,
        scenarios_per_graph=args.scenarios_per_graph,
    )


if __name__ == "__main__":
    main()