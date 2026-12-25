"""Curriculum skill graph rules: cycle detection and prerequisite satisfaction."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

MASTERY_THRESHOLD = 0.70  # a prerequisite counts as satisfied at or above this posterior


class CycleError(ValueError):
    def __init__(self, cycle: list[str]):
        super().__init__("prerequisite cycle: " + " -> ".join(cycle))
        self.cycle = cycle


def find_cycle(edges: Mapping[str, Iterable[str]]) -> list[str] | None:
    """edges: skill -> prerequisites. Returns one cycle path or None (iterative DFS)."""
    white, grey, black = 0, 1, 2
    color: dict[str, int] = {}
    for root in edges:
        if color.get(root, white) != white:
            continue
        stack: list[tuple[str, iter]] = [(root, iter(edges.get(root, ())))]
        path = [root]
        color[root] = grey
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                color[node] = black
                stack.pop()
                path.pop()
                continue
            state = color.get(nxt, white)
            if state == grey:
                start = path.index(nxt)
                return path[start:] + [nxt]
            if state == white:
                color[nxt] = grey
                path.append(nxt)
                stack.append((nxt, iter(edges.get(nxt, ()))))
    return None


def assert_acyclic(edges: Mapping[str, Iterable[str]]) -> None:
    cycle = find_cycle({k: list(v) for k, v in edges.items()})
    if cycle:
        raise CycleError(cycle)


def unmet_prerequisites(prereqs: Iterable[str], mastery: Mapping[str, float]) -> list[str]:
    return sorted(p for p in prereqs if mastery.get(p, 0.0) < MASTERY_THRESHOLD)


def transitive_prerequisites(skill: str, edges: Mapping[str, Iterable[str]]) -> set[str]:
    seen: set[str] = set()
    frontier = [skill]
    while frontier:
        cur = frontier.pop()
        for p in edges.get(cur, ()):
            if p not in seen:
                seen.add(p)
                frontier.append(p)
    return seen
