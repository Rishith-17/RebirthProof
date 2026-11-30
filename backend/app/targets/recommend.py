"""Deterministic target recommendation from customer requirements and existing technology."""
from __future__ import annotations

from . import PLANNED, REGISTRY

PRIORITIES = {
    "type-safety": {"java": 2},
    "enterprise-integration": {"java": 2},
    "long-running-service": {"java": 1},
    "rapid-iteration": {"python": 2},
    "data-analytics": {"python": 2},
    "scripting-batch": {"python": 1},
}
PLATFORMS = {"jvm": "java", "python": "python"}


def recommend(team_languages: list[str], platform: str, priorities: list[str], project_languages: dict | None = None) -> dict:
    team = {t.lower() for t in team_languages}
    unknown = [p for p in priorities if p not in PRIORITIES]
    if unknown:
        raise ValueError(f"unknown priorities {unknown}; allowed {sorted(PRIORITIES)}")
    if platform not in ("any", *PLATFORMS):
        raise ValueError("platform must be any, jvm or python")
    scored = []
    for tid, adapter in REGISTRY.items():
        score, reasons = 0, []
        if tid in team:
            score += 3
            reasons.append("+3 team already uses " + adapter.name)
        if (project_languages or {}).get(adapter.file_language):
            score += 2
            reasons.append(f"+2 project already contains {adapter.file_language} files")
        if PLATFORMS.get(platform) == tid:
            score += 3
            reasons.append(f"+3 required runtime platform is {platform}")
        for p in priorities:
            w = PRIORITIES[p].get(tid, 0)
            if w:
                score += w
                reasons.append(f"+{w} priority {p}")
        available = adapter.available()
        if not available:
            reasons.append("excluded: isolated worker not available")
        scored.append({"target": tid, "name": adapter.name, "score": score, "available": available, "reasons": reasons})
    ranked = sorted(scored, key=lambda s: (-s["available"], -s["score"], list(REGISTRY).index(s["target"])))
    best = ranked[0] if ranked and ranked[0]["available"] else None
    return {"recommended": best and best["target"], "ranking": ranked,
            "planned_not_implemented": [p["id"] for p in PLANNED],
            "method": "additive rule scores; ties broken by registry order; only available targets eligible"}
