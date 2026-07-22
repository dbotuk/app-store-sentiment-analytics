from typing import Any


def distribution_rows(distribution: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for label, bucket in distribution.items():
        if not isinstance(bucket, dict):
            continue
        rows.append(
            {
                "label": label,
                "count": int(bucket.get("count", 0)),
                "percentage": float(bucket.get("percentage", 0.0)),
            }
        )
    return rows


def keyword_rows(keywords: dict[str, Any], group: str) -> list[dict[str, Any]]:
    group_value = keywords.get(group, {})
    if not isinstance(group_value, dict):
        return []
    terms = group_value.get("terms", [])
    if not isinstance(terms, list):
        return []
    rows: list[dict[str, Any]] = []
    for term in terms:
        if not isinstance(term, dict):
            continue
        rows.append(
            {
                "phrase": str(term.get("phrase", "")),
                "count": int(term.get("count", 0)),
                "score": float(term.get("score", 0.0)),
            }
        )
    return rows
