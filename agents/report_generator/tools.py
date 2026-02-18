"""Report generation utilities."""


def calculate_weighted_score(pillar_scores: dict[str, int]) -> int:
    """Calculate weighted overall score from pillar scores."""
    weights = {
        "security": 0.25,
        "maintainability": 0.15,
        "scalability": 0.15,
        "observability": 0.10,
        "testability": 0.10,
        "modularity": 0.10,
        "efficiency": 0.15,
    }

    total_weight = 0
    weighted_sum = 0

    for pillar, score in pillar_scores.items():
        weight = weights.get(pillar, 0.1)
        weighted_sum += score * weight
        total_weight += weight

    if total_weight == 0:
        return 0

    return int(weighted_sum / total_weight)


def prioritize_action_items(items: list[dict]) -> list[dict]:
    """Sort action items by priority and effort."""
    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    effort_order = {"low": 0, "medium": 1, "high": 2}

    return sorted(
        items,
        key=lambda x: (
            severity_order.get(x.get("severity", "low"), 3),
            effort_order.get(x.get("effort", "medium"), 1),
        ),
    )
