"""Contract tests: the published OpenAPI document is complete, documented and matches the committed snapshot.

The snapshot (tests/contract/openapi_contract.json) lists every (method, path, operationId) and the
documented status codes. Any API change must update the snapshot deliberately (see scripts/export_openapi.py).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.contract
SNAPSHOT = Path(__file__).with_name("openapi_contract.json")
REQUIRED_PATHS = {
    ("post", "/v1/learners"), ("post", "/v1/learners/{learner_id}/consents"),
    ("post", "/v1/learners/{learner_id}/consents/{consent_id}/withdraw"), ("post", "/v1/attempts"),
    ("get", "/v1/learners/{learner_id}/mastery"), ("post", "/v1/interventions/recommend"),
    ("post", "/v1/recommendations/{rec_id}/feedback"), ("post", "/v1/recommendations/{rec_id}/override"),
    ("get", "/v1/instructors/classes/{class_id}/insights"), ("post", "/v1/experiments"),
    ("post", "/v1/approvals/{approval_id}/execute"), ("get", "/v1/content/search"),
    ("post", "/v1/ingestion/documents"), ("get", "/v1/audit-events"), ("get", "/v1/health"),
}


@pytest.fixture()
def spec(app):
    return app.openapi()


def _ops(spec):
    for path, item in spec["paths"].items():
        for method, op in item.items():
            if method in {"get", "post", "put", "patch", "delete"}:
                yield method, path, op


def test_required_endpoints_are_published(spec):
    published = {(m, p) for m, p, _ in _ops(spec)}
    missing = REQUIRED_PATHS - published
    assert not missing, missing


def test_every_operation_has_summary_tags_and_documented_errors(spec):
    for method, path, op in _ops(spec):
        assert op.get("summary"), f"{method} {path} lacks summary"
        assert op.get("tags"), f"{method} {path} lacks tags"
        if path not in ("/v1/health", "/v1/auth/dev-token", "/v1/demo/personas"):
            assert "401" in op["responses"], f"{method} {path} does not document 401"


def test_document_metadata_is_present(spec):
    assert spec["info"]["title"].startswith("Adaptive Learning")
    assert spec["info"]["version"]
    assert {t["name"] for t in spec["tags"]} >= {"learners", "attempts", "workflows", "approvals", "audit"}


def test_request_bodies_are_typed_components(spec):
    body = spec["paths"]["/v1/attempts"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert body["$ref"].endswith("AttemptCreate")
    assert "Idempotency-Key" in [p["name"] for p in spec["paths"]["/v1/attempts"]["post"]["parameters"]]


def test_answer_key_is_not_in_any_response_schema(spec):
    assert "answer_key" not in json.dumps({k: v for k, v in spec["components"]["schemas"].items()
                                           if k in ("ItemOut", "SkillOut", "AttemptOut", "ExportOut")})


def test_snapshot_matches_published_contract(spec):
    current = sorted(
        [{"method": m, "path": p, "operationId": op.get("operationId"),
          "codes": sorted(op["responses"].keys())} for m, p, op in _ops(spec)],
        key=lambda d: (d["path"], d["method"]))
    expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert current == expected, "API changed: regenerate with scripts/export_openapi.py and review the diff"
