from __future__ import annotations
from typing import Any
def calculate_component_impact(
    component: dict[str, Any],
    failure_risk: float,
    incident_severity: float,
) -> float:
    risk_score = failure_risk
    load_ratio = min(
        float(component.get("load_ratio", 0.0)),
        1.5,
    ) / 1.5
    failed_neighbors = min(
        int(component.get("failed_neighbors", 0)),
        5,
    ) / 5.0

    overloaded_neighbors = min(
        int(component.get("overloaded_neighbors", 0)),
        5,
    ) / 5.0

    neighbor_exposure = (
        0.7 * failed_neighbors
        + 0.3 * overloaded_neighbors
    )

    degree = min(
        int(component.get("degree", 0)),
        10,
    ) / 10.0

    level = min(
        int(component.get("level", 0)),
        4,
    ) / 4.0

    criticality = (
        0.7 * degree
        + 0.3 * level
    )

    incident_score = min(
        max(float(incident_severity), 0.0),
        1.0,
    )

    incident_affected = int(
        component.get("incident_affected", 0)
    )

    score = (
        0.35 * risk_score
        + 0.15 * load_ratio
        + 0.15 * neighbor_exposure
        + 0.10 * incident_score
        + 0.10 * criticality
        + 0.15 * incident_affected
    )

    return round(
        min(max(score * 100.0, 0.0), 100.0),
        2,
    )


def calculate_network_impact(
    components: list[dict[str, Any]],
) -> dict[str, Any]:

    if not components:
        return {
            "score": 0.0,
            "level": "LOW",
            "affected_components": 0,
            "components": [],
        }

    scores = [
        float(component["impact"])
        for component in components
    ]

    average_impact = sum(scores) / len(scores)
    hotspot = max(scores)
    network_score = (
        0.65 * average_impact
        + 0.35 * hotspot
    )

    network_score = round(
        min(max(network_score, 0.0), 100.0),
        2,
    )

    if network_score >= 75:
        level = "CRITICAL"
    elif network_score >= 50:
        level = "HIGH"
    elif network_score >= 25:
        level = "MEDIUM"
    else:
        level = "LOW"

    affected_components = sum(
        1
        for component in components
        if component["impact"] >= 25
    )

    return {
        "score": network_score,
        "level": level,
        "affected_components": affected_components,
        "components": components,
    }