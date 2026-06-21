"""
ai.py
Asks Claude to read a diff and answer two questions a human actually cares
about: "did anything meaningful change?" and "should I look at this myself?"

If no ANTHROPIC_API_KEY is set, Warden still works — it falls back to a
transparent keyword-and-size heuristic instead of silently doing nothing
or pretending it has an opinion it doesn't.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

SIGNIFICANT_KEYWORDS = [
    "password", "security", "breach", "vulnerability", "data", "privacy",
    "price", "pricing", "fee", "terms", "cancel", "refund", "outage",
    "deprecate", "deprecated", "shutdown", "discontinued",
]

SEVERITY_ORDER = {"routine": 0, "minor": 1, "notable": 2, "significant": 3}


@dataclass
class Assessment:
    severity: str       # routine | minor | notable | significant
    summary: str
    source: str         # "ai" or "heuristic"


def _heuristic_assessment(diff_unified: str, old_text: str | None, new_text: str) -> Assessment:
    if old_text is None:
        return Assessment(severity="notable", summary="First snapshot captured — nothing to compare yet.", source="heuristic")

    lower_diff = diff_unified.lower()
    hits = [kw for kw in SIGNIFICANT_KEYWORDS if kw in lower_diff]
    size_ratio = abs(len(new_text) - len(old_text)) / max(len(old_text), 1)

    if hits and size_ratio > 0.02:
        severity = "significant"
    elif hits:
        severity = "notable"
    elif size_ratio > 0.15:
        severity = "notable"
    elif size_ratio > 0.02:
        severity = "minor"
    else:
        severity = "routine"

    if hits:
        summary = f"Change touches wording related to: {', '.join(hits[:4])}."
    else:
        summary = "Change appears to be wording or layout, with no flagged keywords."

    return Assessment(severity=severity, summary=summary, source="heuristic")


def assess_change(diff_unified: str, old_text: str | None, new_text: str, model: str = "claude-sonnet-4-6") -> Assessment:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return _heuristic_assessment(diff_unified, old_text, new_text)

    try:
        import anthropic
    except ImportError:
        return _heuristic_assessment(diff_unified, old_text, new_text)

    try:
        client = anthropic.Anthropic(api_key=api_key)
        prompt = (
            "You're reviewing a diff from a webpage change-monitoring tool. "
            "Classify the change's real-world significance to whoever is watching this page, "
            "and explain why in one short sentence.\n\n"
            "Respond with exactly two lines, nothing else:\n"
            "SEVERITY: one of routine, minor, notable, significant\n"
            "SUMMARY: one short plain-English sentence\n\n"
            f"DIFF:\n{diff_unified[:4000]}"
        )
        response = client.messages.create(
            model=model,
            max_tokens=200,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in response.content if getattr(block, "type", "") == "text")

        severity = "minor"
        summary = text.strip() or "No summary returned."
        for line in text.splitlines():
            if line.upper().startswith("SEVERITY:"):
                candidate = line.split(":", 1)[1].strip().lower()
                if candidate in SEVERITY_ORDER:
                    severity = candidate
            elif line.upper().startswith("SUMMARY:"):
                summary = line.split(":", 1)[1].strip()

        return Assessment(severity=severity, summary=summary, source="ai")

    except Exception as exc:
        # Never let an API hiccup take down a monitoring run — fall back instead.
        fallback = _heuristic_assessment(diff_unified, old_text, new_text)
        fallback.summary += f" (AI assessment unavailable: {exc})"
        return fallback
