"""Turns an AiQualification's stored details into what the screens show."""

DIMENSIONS = [
    ("buying_intent", "Buying intent"),
    ("budget", "Budget"),
    ("business_fit", "Fit with your ideal customer"),
    ("requirements_clarity", "Requirements clarity"),
]

ACTIONS = {
    "call_within_24h": "Call within 24 hours",
    "send_proposal": "Send a proposal",
    "request_more_info": "Ask for more information",
    "nurture": "Nurture",
    "disqualify": "Disqualify",
    "manual_review": "Review by hand",
}

RESEARCH = {
    "found": "Company website checked",
    "unknown": "Website had no description",
    "failed": "Website could not be reached",
    "skipped": "No business website (free-mail address)",
}


def action_label(code):
    return ACTIONS.get(code, (code or "").replace("_", " ").capitalize())


def present(qualification):
    """Score card data, or None when the contact was never scored."""
    if qualification is None:
        return None
    details = qualification.details or {}
    breakdown = details.get("score_breakdown") or {}
    dimensions = details.get("dimensions") or {}

    rows = []
    for key, label in DIMENSIONS:
        part = breakdown.get(key)
        if not part:
            continue
        evidence = (dimensions.get(key) or {}).get("evidence")
        rows.append({
            "label": label,
            "level": part.get("level", "unknown"),
            "points": part.get("points", 0),
            "max": part.get("max", 0),
            "pct": round(100 * part.get("points", 0) / part["max"]) if part.get("max") else 0,
            "evidence": evidence,
        })
    engagement = breakdown.get("engagement")
    if engagement:
        rows.append({
            "label": "Engagement",
            "level": None,
            "points": engagement.get("points", 0),
            "max": engagement.get("max", 10),
            "pct": round(10 * engagement.get("points", 0)),
            "evidence": None,
        })

    research = details.get("research") or {}
    return {
        "q": qualification,
        "score": qualification.score,
        "tier": qualification.tier,
        "action": action_label(qualification.recommended_action),
        "summary": qualification.summary,
        "rows": rows,
        "requirements": details.get("requirements") or [],
        "pain_points": details.get("pain_points") or [],
        "research": RESEARCH.get(research.get("status"), ""),
        "research_text": research.get("findings") if research.get("status") == "found" else "",
        "notes": details.get("notes") or [],
        "errors": details.get("errors") or [],
    }
