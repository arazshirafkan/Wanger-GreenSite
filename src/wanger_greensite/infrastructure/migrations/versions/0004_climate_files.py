"""Add original climate files and the records of their import."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

_TABLES = {"source_files": "projects", "climate_imports": "sites"}


def upgrade() -> None:
    for name, parent in _TABLES.items():
        op.create_table(
            name,
            sa.Column("sequence", sa.Integer, autoincrement=True, nullable=False),
            sa.Column("id", sa.String(64), nullable=False),
            sa.Column("parent_id", sa.String(64), nullable=False),
            sa.Column("document", sa.JSON, nullable=False),
            sa.PrimaryKeyConstraint("sequence", name=f"pk_{name}"),
            sa.UniqueConstraint("id", name=f"uq_{name}_id"),
            sa.ForeignKeyConstraint(["parent_id"], [f"{parent}.id"], f"fk_{name}_parent_id"),
        )
        op.create_index(f"ix_{name}_parent_id", name, ["parent_id"])


def downgrade() -> None:
    for name in reversed(_TABLES):
        op.drop_table(name)
