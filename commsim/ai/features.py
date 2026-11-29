"""Feature extraction for cascading-failure prediction."""

from __future__ import annotations

from typing import Any


def component_features(graph, state: dict[str, Any], incident_target: str | None = None):
    """Extract ML features for every node and link in the current state.

    Returns a list of dictionaries. Each dictionary represents one
    network component at the current simulation state.
    """
    features = []

    # Node features
    for node_id, node in graph.nodes.items():
        current = state["nodes"][node_id]

        neighbors = graph.adjacency[node_id]

        failed_neighbors = 0
        overloaded_neighbors = 0

        for neighbor_id, _ in neighbors:
            neighbor_state = state["nodes"][neighbor_id]

            if neighbor_state["status"] == "failed":
                failed_neighbors += 1

            if (
                neighbor_state["status"] != "failed"
                and neighbor_state["capacity"] > 0
                and neighbor_state["load"] > neighbor_state["capacity"]
            ):
                overloaded_neighbors += 1

        capacity = current["capacity"]
        load = current["load"]

        load_ratio = load / capacity if capacity > 0 else 0.0

        features.append(
            {
                "component_id": node_id,
                "component_type": "node",
                "capacity": capacity,
                "load": load,
                "load_ratio": load_ratio,
                "latency": current["latency"],
                "reliability": current["reliability"],
                "degree": len(neighbors),
                "level": node.level,
                "failed_neighbors": failed_neighbors,
                "overloaded_neighbors": overloaded_neighbors,
                "incident_affected": int(node_id == incident_target),
            }
        )

    # Link features
    for link_id, link in graph.links.items():
        current = state["links"][link_id]

        source_state = state["nodes"][link.source]
        target_state = state["nodes"][link.target]

        capacity = current["capacity"]
        load = current["load"]

        load_ratio = load / capacity if capacity > 0 else 0.0

        failed_neighbors = int(
            source_state["status"] == "failed"
        ) + int(
            target_state["status"] == "failed"
        )

        overloaded_neighbors = int(
            source_state["status"] != "failed"
            and source_state["capacity"] > 0
            and source_state["load"] > source_state["capacity"]
        ) + int(
            target_state["status"] != "failed"
            and target_state["capacity"] > 0
            and target_state["load"] > target_state["capacity"]
        )

        features.append(
            {
                "component_id": link_id,
                "component_type": "link",
                "capacity": capacity,
                "load": load,
                "load_ratio": load_ratio,
                "latency": current["latency"],
                "reliability": current["reliability"],
                "degree": 2,
                "level": 0,
                "failed_neighbors": failed_neighbors,
                "overloaded_neighbors": overloaded_neighbors,
                "incident_affected": int(link_id == incident_target),
            }
        )

    return features