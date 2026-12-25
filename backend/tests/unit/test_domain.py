"""Unit tests: domain rules (BKT, prerequisite graph, state machines, redaction, metrics)."""

from __future__ import annotations

import pytest
from app.core.telemetry import redact
from app.domain import bkt
from app.domain.graph import (
    CycleError,
    assert_acyclic,
    find_cycle,
    transitive_prerequisites,
    unmet_prerequisites,
)
from app.domain.state_machine import (
    InvalidTransition,
    transition_approval,
    transition_workflow,
)


def test_bkt_correct_answers_raise_mastery_monotonically():
    p = bkt.DEFAULT_PARAMS.p_init
    seen = []
    for _ in range(6):
        p = bkt.update_mastery(p, True)
        seen.append(p)
    assert seen == sorted(seen)
    assert 0 < seen[0] < seen[-1] <= 1.0


def test_bkt_wrong_answer_lowers_posterior_before_transition():
    high = 0.9
    after_miss = bkt.update_mastery(high, False)
    assert after_miss < high  # 0.9 -> about 0.61 with the default parameters


def test_bkt_replay_matches_incremental_update():
    obs = [True, False, True, True, False, True]
    p = bkt.DEFAULT_PARAMS.p_init
    for o in obs:
        p = bkt.update_mastery(p, o)
    assert bkt.replay(obs) == pytest.approx(p)


def test_uncertainty_shrinks_with_evidence_and_is_bounded():
    values = [bkt.uncertainty(n) for n in range(20)]
    assert values[0] == 1.0
    assert values == sorted(values, reverse=True)
    assert all(0.0 <= v <= 1.0 for v in values)


def test_interval_is_clipped_to_unit_interval():
    low, high = bkt.interval95(0.99, 1)
    assert 0.0 <= low <= high <= 1.0


def test_graph_detects_cycles_with_path():
    cycle = find_cycle({"a": ["b"], "b": ["c"], "c": ["a"]})
    assert cycle is not None and cycle[0] == cycle[-1]
    with pytest.raises(CycleError):
        assert_acyclic({"a": ["b"], "b": ["a"]})


def test_graph_accepts_dag():
    assert find_cycle({"a": ["b", "c"], "b": ["c"], "c": []}) is None


def test_unmet_prerequisites_use_mastery_threshold():
    assert unmet_prerequisites(["x", "y"], {"x": 0.9, "y": 0.5}) == ["y"]
    assert unmet_prerequisites(["x"], {}) == ["x"]


def test_transitive_prerequisites():
    edges = {"c": ["b"], "b": ["a"], "a": []}
    assert transitive_prerequisites("c", edges) == {"a", "b"}


def test_workflow_state_machine_rejects_illegal_moves():
    assert transition_workflow("running", "paused") == "paused"
    assert transition_workflow("paused", "running") == "running"
    with pytest.raises(InvalidTransition):
        transition_workflow("succeeded", "running")
    with pytest.raises(InvalidTransition):
        transition_workflow("cancelled", "running")


def test_approval_state_machine_has_no_path_from_proposed_to_executed():
    with pytest.raises(InvalidTransition):
        transition_approval("proposed", "executing")  # must be approved first
    with pytest.raises(InvalidTransition):
        transition_approval("unknown_outcome", "executing")  # never retried blindly
    assert transition_approval("unknown_outcome", "succeeded") == "succeeded"


def test_redaction_removes_sensitive_keys_recursively():
    payload = {"learner": {"email": "a@b.c", "pseudonym": "p-1", "diagnosis": "x"}, "answer_key": "B",
               "note": "Bearer abc.def", "items": [{"token": "t"}]}
    out = redact(payload)
    assert out["learner"]["email"] == "[REDACTED]"
    assert out["learner"]["pseudonym"] == "p-1"
    assert out["learner"]["diagnosis"] == "[REDACTED]"
    assert out["answer_key"] == "[REDACTED]"
    assert out["note"] == "[REDACTED]"
    assert out["items"][0]["token"] == "[REDACTED]"
