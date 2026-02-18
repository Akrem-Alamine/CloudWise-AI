"""Critic agent tools for validation and cross-referencing."""


def check_score_consistency(scores: dict[str, int], threshold: int = 30) -> list[dict]:
    """Check if scores across pillars are consistent (no extreme outliers)."""
    issues = []
    if not scores:
        return issues

    values = list(scores.values())
    avg = sum(values) / len(values)

    for pillar, score in scores.items():
        if abs(score - avg) > threshold:
            issues.append({
                "issue_type": "score_discrepancy",
                "description": f"{pillar} score ({score}) deviates significantly from average ({avg:.0f})",
                "severity": "medium",
            })

    return issues


def verify_finding_references(findings: list[dict], code: str) -> list[dict]:
    """Verify that findings reference actual code patterns."""
    issues = []
    for finding in findings:
        affected_code = finding.get("affected_code", "")
        if affected_code and affected_code not in code and len(affected_code) > 10:
            issues.append({
                "issue_type": "unsupported_claim",
                "description": f"Finding '{finding.get('title', '')}' references code not found in source",
                "severity": "high",
            })
    return issues
