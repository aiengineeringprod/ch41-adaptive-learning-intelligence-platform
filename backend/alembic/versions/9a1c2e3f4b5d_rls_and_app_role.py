"""Row-level security policies on tenant-scoped tables, and the non-owner application role.

Idempotent: the role is created only if missing, grants are re-applied, and each policy is dropped
and recreated. Enforcement is runtime-only: the app switches to role `adaptive_app` per transaction
when FEATURE_RLS=true (see app/db/session.py). With the flag OFF the policies exist but the owner
connection bypasses them, so behaviour is unchanged.

Revision ID: 9a1c2e3f4b5d
Revises: 7d647829f0b0
"""

from collections.abc import Sequence

from alembic import op

revision: str = "9a1c2e3f4b5d"
down_revision: str | None = "7d647829f0b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = (
    "learners", "consent_records", "skills", "skill_prerequisites", "learning_objects", "assessment_items",
    "attempts", "evidence_events", "mastery_estimates", "workflow_runs", "recommendations",
    "recommendation_feedback", "approvals", "experiments", "experiment_assignments", "audit_events",
    "idempotency_keys", "content_documents", "content_chunks",
)
POLICY = "tenant_isolation"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'adaptive_app') THEN
            CREATE ROLE adaptive_app NOLOGIN;
          END IF;
          IF current_user <> 'adaptive_app' THEN
            EXECUTE format('GRANT adaptive_app TO %I', current_user);
          END IF;
        END $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO adaptive_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO adaptive_app")
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS {POLICY} ON {table}")
        op.execute(
            f"CREATE POLICY {POLICY} ON {table} "
            "USING (tenant_id = current_setting('app.tenant_id', true)) "
            "WITH CHECK (tenant_id = current_setting('app.tenant_id', true))"
        )


def downgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {POLICY} ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
