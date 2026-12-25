"""Fairness & Quality Evaluator Agent: evidence sufficiency, consequential-decision gating, subgroup disparity.

It cannot approve anything. It attaches a verdict and flags; a `needs_human_review` verdict routes
the recommendation to an instructor. Subgroup statistics are suppressed below a minimum cohort size.
"""

from __future__ import annotations

from collections.abc import Mapping

from app.agents.base import AgentOutput

AGENT = "fairness_evaluator"
MIN_EVIDENCE = 3
MAX_DISPARITY = 0.20  # max allowed gap between subgroup success rates
MIN_COHORT = 5


def disparity(groups: Mapping[str, tuple[int, int]], min_cohort: int = MIN_COHORT) -> dict:
    """groups: name -> (successes, total). Returns the max pairwise gap among reportable groups."""
    rates = {g: s / t for g, (s, t) in groups.items() if t >= min_cohort}
    suppressed = sorted(g for g, (_, t) in groups.items() if t < min_cohort)
    if len(rates) < 2:
        return {"max_gap": None, "passes": True, "reportable_groups": sorted(rates), "suppressed_groups": suppressed}
    gap = round(max(rates.values()) - min(rates.values()), 4)
    return {"max_gap": gap, "passes": gap <= MAX_DISPARITY, "reportable_groups": sorted(rates),
            "suppressed_groups": suppressed}


def evaluate(recommendations: list[dict]) -> AgentOutput:
    flags: list[str] = []
    for rec in recommendations:
        refs = rec.get("evidence_refs", {})
        if refs.get("evidence_count", 0) < MIN_EVIDENCE and rec["intervention_kind"] != "diagnostic":
            flags.append(f"low_evidence:{rec['skill_code']}")
        if rec.get("human_review_required"):
            flags.append(f"human_review:{rec['skill_code']}")
        if rec["intervention_kind"] == "review" and rec.get("rule") == "review_prerequisite":
            flags.append(f"prerequisite_gate:{rec['skill_code']}")
    needs_review = any(f.startswith(("human_review", "prerequisite_gate")) for f in flags)
    verdict = "needs_human_review" if needs_review else ("pass_with_flags" if flags else "pass")
    return AgentOutput(
        agent=AGENT,
        summary=f"verdict={verdict}; {len(flags)} flag(s)",
        data={"verdict": verdict, "flags": sorted(set(flags)), "auto_apply": False},
    )
