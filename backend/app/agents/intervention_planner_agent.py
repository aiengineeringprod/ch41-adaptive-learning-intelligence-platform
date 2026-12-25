"""Intervention Planner Agent: recommends next practice, explanation, review or diagnostic.

Deterministic, explainable rules over mastery, uncertainty and prerequisites. Every planned
intervention carries evidence references (attempt ids), confidence, uncertainty and whether a
human must review it. Output is ADVISORY: nothing here changes grades or eligibility.

Rule order (first match wins):
  1. prerequisite unmet        -> review the weakest prerequisite (human review required)
  2. evidence_count < 3        -> diagnostic item (reduce uncertainty)
  3. p < 0.5 and wrong streak  -> explanation (easiest item's hint)
  4. p < 0.85                  -> practice near p + 0.1
  5. otherwise                 -> spaced review at difficulty 0.5
"""

from __future__ import annotations

from typing import Any

from app.agents.base import AgentOutput
from app.agents.content_mapping_agent import SkillNode
from app.domain import bkt
from app.domain.graph import MASTERY_THRESHOLD, unmet_prerequisites

AGENT = "intervention_planner"
PRIORITY = {"review_prerequisite": 0, "diagnostic": 1, "explanation": 2, "practice": 3, "review": 4}
MIN_EVIDENCE = 3
POLICY_VERSION = "policy-2026.1"


def _default_mastery() -> dict[str, Any]:
    return {"p_mastery": bkt.DEFAULT_PARAMS.p_init, "uncertainty": 1.0, "evidence_count": 0,
            "attempt_ids": [], "recent_wrong_streak": 0}


def _nearest(items: list[dict], target: float) -> dict | None:
    if not items:
        return None
    return min(items, key=lambda i: (abs(i["difficulty"] - target), i["code"]))


def _confidence(p: float, u: float) -> float:
    return round((1 - u) * (0.5 + 0.5 * abs(2 * p - 1)), 2)


def plan_interventions(
    skills: dict[str, SkillNode],
    mastery: dict[str, dict[str, Any]],
    mapping: dict[str, dict],
    scope: list[str],
    max_items: int = 3,
) -> AgentOutput:
    mastery = {code: {**_default_mastery(), **mastery.get(code, {})} for code in set(skills) | set(mastery)}
    mastery_p = {code: mastery.get(code, _default_mastery())["p_mastery"] for code in skills}
    planned: list[tuple[int, dict]] = []
    blocked_skills: dict[str, list[str]] = {}
    for code in scope:
        m = {**_default_mastery(), **mastery.get(code, {})}
        info = mapping.get(code, {"items": []})
        items = info.get("items", [])
        unmet = unmet_prerequisites(skills[code].prerequisites if code in skills else [], mastery_p)
        evidence_refs = {"attempt_ids": m["attempt_ids"][:5], "evidence_count": m["evidence_count"],
                         "model_version": bkt.MODEL_VERSION}
        p, u = m["p_mastery"], m["uncertainty"]
        conf = _confidence(p, u)

        if unmet:
            weakest = min(unmet, key=lambda c: (mastery_p[c], c))
            blocked_skills.setdefault(weakest, []).append(code)
            continue

        if m["evidence_count"] < MIN_EVIDENCE:
            target = _nearest(items, 0.3)
            kind, rule, why = "diagnostic", "diagnostic", (
                f"Only {m['evidence_count']} observation(s); a diagnostic item reduces uncertainty ({u:.2f}).")
        elif p < 0.5 and m["recent_wrong_streak"] >= 2:
            target = _nearest(items, 0.0)
            kind, rule, why = "explanation", "explanation", (
                f"Mastery p={p:.2f} and {m['recent_wrong_streak']} consecutive misses; review the worked hint first.")
        elif p < 0.85:
            target = _nearest(items, min(0.95, p + 0.1))
            kind, rule, why = "practice", "practice", (
                f"Mastery p={p:.2f} (interval uncertainty {u:.2f}); practice at a slightly harder item.")
        else:
            target = _nearest(items, 0.5)
            kind, rule, why = "review", "review", (
                f"Mastery p={p:.2f} is at or above 0.85; schedule a spaced review.")
        rec = {
            "skill_code": code,
            "intervention_kind": kind,
            "target_item_code": target["code"] if target else None,
            "rationale": why,
            "confidence": conf,
            "uncertainty": u,
            "evidence_refs": evidence_refs,
            "human_review_required": conf < 0.3,
            "rule": rule,
        }
        planned.append((PRIORITY[rule], rec))

    for weakest, blocked in sorted(blocked_skills.items()):
        w = {**_default_mastery(), **mastery.get(weakest, {})}
        items = mapping.get(weakest, {"items": []}).get("items", [])
        target = _nearest(items, 0.3)
        rec = {
            "skill_code": weakest,
            "intervention_kind": "review",
            "target_item_code": target["code"] if target else None,
            "rationale": (f"Prerequisite '{weakest}' is at p={mastery_p[weakest]:.2f} (< {MASTERY_THRESHOLD}); "
                          f"blocked skill(s): {', '.join(sorted(set(blocked)))}. Review it before them."),
            "confidence": _confidence(mastery_p[weakest], w["uncertainty"]),
            "uncertainty": w["uncertainty"],
            "evidence_refs": {"attempt_ids": w["attempt_ids"][:5], "evidence_count": w["evidence_count"],
                              "blocks_skills": sorted(set(blocked)), "model_version": bkt.MODEL_VERSION},
            "human_review_required": True,
            "rule": "review_prerequisite",
        }
        planned.append((PRIORITY["review_prerequisite"], rec))

    planned.sort(key=lambda t: (t[0], t[1]["skill_code"]))
    recs = [r for _, r in planned[:max_items]]
    return AgentOutput(
        agent=AGENT,
        summary=f"planned {len(recs)} advisory intervention(s) under {POLICY_VERSION}",
        data={"recommendations": recs, "policy_version": POLICY_VERSION, "model_version": bkt.MODEL_VERSION},
    )
