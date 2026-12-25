"""Pydantic v2 request/response schemas (API boundary) and versioned agent output schemas.

Names are stable public contract; changes must bump SCHEMA_VERSION and update the OpenAPI snapshot.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "2026-12-01"
Choice = Literal["A", "B", "C", "D"]
AgeBand = Literal["under_13", "13_17", "18_plus"]
ConsentPurpose = Literal["adaptive_practice", "progress_dashboard"]
InterventionKind = Literal["practice", "explanation", "review", "diagnostic"]
FeedbackKind = Literal["accept", "reject", "helpful", "contest"]
WorkflowStatus = Literal["running", "paused", "succeeded", "failed", "timed_out", "cancelled"]
ApprovalStatus = Literal[
    "proposed", "approved", "executing", "succeeded", "failed", "unknown_outcome", "expired", "rejected"
]


class Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ---- auth -------------------------------------------------------------------
class DevTokenRequest(Base):
    subject: str = Field(min_length=1, max_length=128, examples=["instructor-001"])
    tenant_id: str = Field(min_length=1, max_length=64, examples=["institution-demo"])
    role: Literal["learner", "instructor", "admin", "analyst"]


class DevTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = 28800
    issuer: str
    warning: str = "DEMO ONLY: dev issuer; refused when APP_ENV=production"


# ---- learners and consent -----------------------------------------------------
class LearnerCreate(Base):
    pseudonym: str = Field(min_length=3, max_length=64, pattern=r"^[a-z0-9-]+$", examples=["learner-ana-01"])
    class_id: str = Field(min_length=1, max_length=64, examples=["class-stats-101"])
    age_band: AgeBand
    goal_skill_code: str | None = Field(default=None, max_length=64)


class LearnerOut(BaseModel):
    id: UUID
    pseudonym: str
    class_id: str
    age_band: AgeBand
    goal_skill_code: str | None
    status: Literal["active", "deleted"]
    created_at: datetime


class ConsentCreate(Base):
    purpose: ConsentPurpose
    basis: Literal["self", "guardian", "institution"]
    granted_by: str = Field(min_length=1, max_length=128)
    policy_version: str = Field(default="privacy-policy-2026.1", max_length=32)


class ConsentOut(BaseModel):
    id: UUID
    learner_id: UUID
    purpose: str
    basis: str
    granted_by: str
    policy_version: str
    granted_at: datetime
    withdrawn_at: datetime | None


class ExportOut(BaseModel):
    learner: LearnerOut
    consents: list[ConsentOut]
    attempts: list[dict[str, Any]]
    mastery: list[dict[str, Any]]
    note: str


class DeletionOut(BaseModel):
    learner_id: UUID
    status: Literal["deleted"]
    removed: dict[str, int]


# ---- curriculum ---------------------------------------------------------------
class SkillIn(Base):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9_.-]+$")
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    prerequisites: list[str] = Field(default_factory=list, max_length=20)


class ItemIn(Base):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9_.-]+$")
    skill_code: str = Field(min_length=2, max_length=64)
    prompt: str = Field(min_length=5, max_length=1000)
    choices: list[str] = Field(min_length=4, max_length=4)
    answer_key: Choice
    difficulty: float = Field(ge=0.0, le=1.0)
    hint: str = Field(default="", max_length=500)


class LearningObjectIn(Base):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9_.-]+$")
    skill_code: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=2, max_length=200)
    objective: str = Field(default="", max_length=1000)


class CurriculumImport(Base):
    skills: list[SkillIn] = Field(min_length=1, max_length=200)
    learning_objects: list[LearningObjectIn] = Field(default_factory=list, max_length=500)
    items: list[ItemIn] = Field(default_factory=list, max_length=2000)


class CurriculumImportResult(BaseModel):
    skills_upserted: int
    learning_objects_upserted: int
    items_upserted: int
    graph_version: int


class SkillOut(BaseModel):
    code: str
    name: str
    description: str
    version: int
    prerequisites: list[str]


class ItemOut(BaseModel):
    """Assessment item WITHOUT the answer key (protected)."""

    code: str
    skill_code: str
    prompt: str
    choices: list[str]
    difficulty: float
    hint: str


class Page(BaseModel):
    limit: int
    offset: int
    total: int


class SkillPage(Page):
    items: list[SkillOut]


# ---- attempts and mastery -----------------------------------------------------
class AttemptCreate(Base):
    learner_id: UUID
    item_code: str = Field(min_length=2, max_length=64)
    selected_answer: Choice
    event_time: datetime | None = None


class MasteryOut(BaseModel):
    skill_code: str
    p_mastery: float
    interval_low: float
    interval_high: float
    uncertainty: float
    evidence_count: int
    model_version: str
    unmet_prerequisites: list[str]


class MasteryList(BaseModel):
    learner_id: UUID
    items: list[MasteryOut]


class AttemptOut(BaseModel):
    attempt_id: UUID
    learner_id: UUID
    item_code: str
    skill_code: str
    correct: bool
    feedback: str
    mastery: MasteryOut


# ---- workflows and recommendations --------------------------------------------
class RecommendRequest(Base):
    learner_id: UUID
    goal_skill_code: str | None = Field(default=None, max_length=64)
    pause_after_node: str | None = Field(
        default=None,
        pattern=r"^(learner_context|knowledge_tracing|content_mapping|intervention_planner|assessment_coach|fairness_evaluator)$",
        description="Optional checkpoint: stop (status=paused) after this agent node; resume with POST /v1/workflow-runs/{id}/resume.",
    )


class StepOut(BaseModel):
    agent: str
    status: Literal["succeeded", "failed", "skipped"]
    output_schema_version: str
    summary: str
    started_at: datetime
    finished_at: datetime


class RecommendationOut(BaseModel):
    id: UUID
    learner_id: UUID
    skill_code: str
    intervention_kind: InterventionKind
    target_item_code: str | None
    rationale: str
    confidence: float
    uncertainty: float
    evidence_refs: dict[str, Any]
    provenance: dict[str, Any]
    human_review_required: bool
    status: Literal["proposed", "overridden", "suspended"]
    created_at: datetime


class WorkflowRunOut(BaseModel):
    id: UUID
    learner_id: UUID
    kind: str
    status: WorkflowStatus
    next_node: str | None
    steps: list[StepOut]
    error: str | None
    correlation_id: str
    created_at: datetime
    updated_at: datetime
    recommendations: list[RecommendationOut] = Field(default_factory=list)


class WorkflowRunPage(Page):
    items: list[WorkflowRunOut]


class FeedbackCreate(Base):
    kind: FeedbackKind
    comment: str = Field(default="", max_length=500)


class FeedbackOut(BaseModel):
    id: UUID
    recommendation_id: UUID
    actor_role: str
    kind: str
    comment: str
    created_at: datetime


class OverrideRequest(Base):
    intervention_kind: InterventionKind
    reason: str = Field(min_length=10, max_length=500)


# ---- approvals ----------------------------------------------------------------
class ApprovalOut(BaseModel):
    id: UUID
    action: str
    target_type: str
    target_id: UUID
    status: ApprovalStatus
    requester_id: str
    approver_id: str | None
    payload: dict[str, Any]
    payload_hash: str
    outcome_detail: str | None
    expires_at: datetime
    created_at: datetime
    updated_at: datetime


class ApprovalPage(Page):
    items: list[ApprovalOut]


# ---- insights, experiments, audit, ingestion, search ---------------------------
class SkillInsight(BaseModel):
    skill_code: str
    learners_with_evidence: int | None
    mean_mastery: float | None
    suppressed: bool


class InsightsOut(BaseModel):
    class_id: str
    learner_count: int | None
    suppressed: bool
    min_cohort_size: int
    skills: list[SkillInsight]
    note: str


class ExperimentCreate(Base):
    name: str = Field(min_length=3, max_length=120)
    arms: list[str] = Field(min_length=2, max_length=4)
    learner_ids: list[UUID] = Field(min_length=1, max_length=5000)


class Assignment(BaseModel):
    learner_id: UUID
    arm: str


class ExperimentOut(BaseModel):
    id: UUID
    name: str
    arms: list[str]
    assignments: list[Assignment]
    created_at: datetime


class AuditEventOut(BaseModel):
    id: UUID
    actor_id: str
    actor_role: str
    action: str
    resource_type: str
    resource_id: str
    decision: str
    approval_id: str | None
    outcome: str
    correlation_id: str
    details: dict[str, Any]
    created_at: datetime


class AuditPage(Page):
    items: list[AuditEventOut]


class DocumentIngest(Base):
    title: str = Field(min_length=3, max_length=200)
    source_uri: str = Field(min_length=3, max_length=300, examples=["fixture://question-bank/stats-101.md"])
    document_type: Literal["learning_object", "question_bank", "guide"]
    text: str = Field(min_length=20, max_length=200_000)
    source_time: datetime | None = None


class DocumentOut(BaseModel):
    id: UUID
    title: str
    source_uri: str
    document_type: str
    chunk_count: int
    suspicious_chunks: int
    source_time: datetime | None
    ingested_at: datetime
    duplicate: bool = False


class DocumentPage(Page):
    items: list[DocumentOut]


class SearchHit(BaseModel):
    chunk_id: UUID
    document_id: UUID
    title: str
    chunk_index: int
    text: str
    score: float
    suspicious: bool


class SearchOut(BaseModel):
    query: str
    items: list[SearchHit]
    note: str


class HealthOut(BaseModel):
    status: Literal["ok"]
    service: str
    schema_version: str
    database: Literal["ok"]
