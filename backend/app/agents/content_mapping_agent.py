"""Content Mapping Agent: maps learning objects and items to skills, prerequisites and difficulty.

Pure function over the curriculum graph (no I/O), so it is cheap to unit-test. Output never
contains answer keys: only item code, difficulty and hint.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from app.agents.base import AgentOutput
from app.domain.graph import transitive_prerequisites

AGENT = "content_mapping"


@dataclass(frozen=True)
class ItemRef:
    code: str
    skill_code: str
    difficulty: float
    hint: str = ""


@dataclass
class SkillNode:
    code: str
    name: str
    prerequisites: list[str] = field(default_factory=list)


def scope_skills(skills: dict[str, SkillNode], goal: str | None) -> list[str]:
    """Goal skill plus its transitive prerequisites; all skills when no goal is set."""
    if goal is None:
        return sorted(skills)
    edges = {code: node.prerequisites for code, node in skills.items()}
    return sorted({goal} | transitive_prerequisites(goal, edges)) if goal in skills else []


def map_content(
    skills: dict[str, SkillNode], items: Iterable[ItemRef], goal: str | None = None
) -> AgentOutput:
    in_scope = scope_skills(skills, goal)
    by_skill: dict[str, list[ItemRef]] = {}
    for it in items:
        by_skill.setdefault(it.skill_code, []).append(it)
    mapping = {}
    for code in in_scope:
        candidates = sorted(by_skill.get(code, []), key=lambda i: (i.difficulty, i.code))
        mapping[code] = {
            "name": skills[code].name,
            "prerequisites": sorted(skills[code].prerequisites),
            "items": [{"code": i.code, "difficulty": i.difficulty} for i in candidates],
        }
    return AgentOutput(
        agent=AGENT,
        summary=f"mapped {len(in_scope)} skill(s) in scope" + (f" for goal '{goal}'" if goal else ""),
        data={"scope": in_scope, "mapping": mapping},
    )


def hint_for(items: Iterable[ItemRef], code: str) -> str:
    for i in items:
        if i.code == code:
            return i.hint
    return ""
