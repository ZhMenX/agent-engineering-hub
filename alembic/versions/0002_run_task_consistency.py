"""enforce run task consistency and add task version

Revision ID: 0002_run_task_consistency
Revises: 0001_initial_schema
Create Date: 2026-12-16 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

import backend.db.types


revision: str = '0002_run_task_consistency'
down_revision: Union[str, Sequence[str], None] = '0001_initial_schema'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_MISMATCH_SQL = """
SELECT child.id
FROM {table} AS child
LEFT JOIN agent_runs AS run ON run.run_id = child.run_id
WHERE child.run_id IS NOT NULL
  AND (run.run_id IS NULL OR run.task_id <> child.task_id)
ORDER BY child.id
"""


def _assert_existing_rows_consistent(bind: sa.Connection) -> None:
    """Abort with a clear error if existing rows reference another task's run."""

    problems: list[str] = []
    for table in ("task_events", "artifacts"):
        bad_ids = list(bind.execute(sa.text(_MISMATCH_SQL.format(table=table))).scalars())
        if bad_ids:
            problems.append(f"{table} ids={bad_ids}")
    if problems:
        raise RuntimeError(
            "0002_run_task_consistency cannot migrate inconsistent data: "
            "non-null run_id must belong to the row's task_id ("
            + "; ".join(problems)
            + "). Fix or archive these rows explicitly; they were not modified."
        )


def _assert_foreign_keys_valid(bind: sa.Connection) -> None:
    violations = bind.execute(sa.text("PRAGMA foreign_key_check")).fetchall()
    if violations:
        raise RuntimeError(
            f"0002_run_task_consistency left foreign key violations: {violations}"
        )


def _create_task_events_same_task(table_name: str) -> None:
    op.create_table(
        table_name,
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=True),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            backend.db.types.UTCDateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_task_events_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "task_id"],
            ["agent_runs.run_id", "agent_runs.task_id"],
            name=op.f("fk_task_events_run_task_agent_runs"),
            ondelete="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_events")),
        sa.UniqueConstraint(
            "task_id",
            "sequence_no",
            name="uq_task_events_task_id_sequence_no",
        ),
    )


def _create_artifacts_same_task(table_name: str) -> None:
    op.create_table(
        table_name,
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=True),
        sa.Column("artifact_type", sa.String(length=64), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            backend.db.types.UTCDateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_artifacts_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "task_id"],
            ["agent_runs.run_id", "agent_runs.task_id"],
            name=op.f("fk_artifacts_run_task_agent_runs"),
            ondelete="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_artifacts")),
    )


def _create_task_events_single_run_fk(table_name: str) -> None:
    op.create_table(
        table_name,
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=True),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            backend.db.types.UTCDateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agent_runs.run_id"],
            name=op.f("fk_task_events_run_id_agent_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_task_events_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_events")),
        sa.UniqueConstraint(
            "task_id",
            "sequence_no",
            name="uq_task_events_task_id_sequence_no",
        ),
    )


def _create_artifacts_single_run_fk(table_name: str) -> None:
    op.create_table(
        table_name,
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=True),
        sa.Column("artifact_type", sa.String(length=64), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            backend.db.types.UTCDateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agent_runs.run_id"],
            name=op.f("fk_artifacts_run_id_agent_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_artifacts_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_artifacts")),
    )


def _rebuild_table(
    table: str,
    columns: tuple[str, ...],
    create_new,
) -> None:
    new_table = f"_{table}_new"
    bind = op.get_bind()
    create_new(new_table)
    column_list = ", ".join(columns)
    bind.execute(
        sa.text(
            f"INSERT INTO {new_table} ({column_list}) "
            f"SELECT {column_list} FROM {table}"
        )
    )
    op.drop_table(table)
    op.rename_table(new_table, table)


_TASK_EVENT_COLUMNS = (
    "id",
    "task_id",
    "run_id",
    "event_type",
    "payload",
    "sequence_no",
    "created_at",
)
_ARTIFACT_COLUMNS = (
    "id",
    "task_id",
    "run_id",
    "artifact_type",
    "file_path",
    "sha256",
    "created_at",
)


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    _assert_existing_rows_consistent(bind)

    op.add_column(
        "tasks",
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.create_index(
        "uq_agent_runs_run_id_task_id",
        "agent_runs",
        ["run_id", "task_id"],
        unique=True,
    )

    _rebuild_table("task_events", _TASK_EVENT_COLUMNS, _create_task_events_same_task)
    op.create_index(
        op.f("ix_task_events_run_id"),
        "task_events",
        ["run_id"],
        unique=False,
    )

    _rebuild_table("artifacts", _ARTIFACT_COLUMNS, _create_artifacts_same_task)
    op.create_index(
        op.f("ix_artifacts_run_id"),
        "artifacts",
        ["run_id"],
        unique=False,
    )
    op.create_index(
        "ix_artifacts_task_id_artifact_type",
        "artifacts",
        ["task_id", "artifact_type"],
        unique=False,
    )

    _assert_foreign_keys_valid(bind)


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()

    _rebuild_table(
        "task_events", _TASK_EVENT_COLUMNS, _create_task_events_single_run_fk
    )
    op.create_index(
        op.f("ix_task_events_run_id"),
        "task_events",
        ["run_id"],
        unique=False,
    )

    _rebuild_table(
        "artifacts", _ARTIFACT_COLUMNS, _create_artifacts_single_run_fk
    )
    op.create_index(
        op.f("ix_artifacts_run_id"),
        "artifacts",
        ["run_id"],
        unique=False,
    )
    op.create_index(
        "ix_artifacts_task_id_artifact_type",
        "artifacts",
        ["task_id", "artifact_type"],
        unique=False,
    )

    op.drop_index("uq_agent_runs_run_id_task_id", table_name="agent_runs")
    bind.execute(sa.text("ALTER TABLE tasks DROP COLUMN version"))