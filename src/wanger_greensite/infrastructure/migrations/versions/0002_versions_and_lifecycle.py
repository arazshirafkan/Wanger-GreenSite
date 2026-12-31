"""Add the change history, and give stored analysis runs their new states."""

from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_RUNS = sa.table("analysis_runs", sa.column("sequence", sa.Integer), sa.column("document", sa.JSON))


def upgrade() -> None:
    op.create_table(
        "record_changes",
        sa.Column("sequence", sa.Integer, autoincrement=True, nullable=False),
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("document", sa.JSON, nullable=False),
        sa.Column("parent_id", sa.String(64), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("sequence", name="pk_record_changes"),
        sa.UniqueConstraint("id", name="uq_record_changes_id"),
        sa.UniqueConstraint("parent_id", "version", name="uq_record_changes_parent_id_version"),
    )
    op.create_index("ix_record_changes_parent_id", "record_changes", ["parent_id"])
    _rewrite("success", "succeeded", _upgrade_execution)


def downgrade() -> None:
    _rewrite("succeeded", "success", _downgrade_execution)
    op.drop_table("record_changes")


def _rewrite(old: str, new: str, change: Any) -> None:
    connection = op.get_bind()
    for sequence, document in connection.execute(sa.select(_RUNS.c.sequence, _RUNS.c.document)):
        if document.get("status") == old:
            document["status"] = new
        for index, execution in enumerate(document.get("executions", [])):
            if execution.get("status") == old:
                execution["status"] = new
            change(document, index, execution)
        connection.execute(
            sa.update(_RUNS).where(_RUNS.c.sequence == sequence).values(document=document)
        )


def _upgrade_execution(run: dict[str, Any], index: int, execution: dict[str, Any]) -> None:
    execution["id"] = f"{run['id'][:58]}-{index}"
    inputs: list[Any] = []
    for result in execution.get("results", []):
        inputs += [i for i in result["inputs"] if i not in inputs]
    execution["inputs"] = inputs


def _downgrade_execution(run: dict[str, Any], index: int, execution: dict[str, Any]) -> None:
    for name in ("id", "inputs", "input_fingerprint"):
        execution.pop(name, None)
