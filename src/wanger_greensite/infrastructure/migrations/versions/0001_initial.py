"""Create the initial schema."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# In dependency order.
_TABLES = (
    ("projects", None),
    ("sites", "projects"),
    ("evidence", "projects"),
    ("decisions", "projects"),
    ("boundaries", "sites"),
    ("observations", "sites"),
    ("assumptions", "sites"),
    ("climate_series", "sites"),
    ("scenarios", "sites"),
    ("analysis_runs", "sites"),
)


def upgrade() -> None:
    for name, parent in _TABLES:
        items: list[sa.schema.SchemaItem] = [
            sa.Column("sequence", sa.Integer, autoincrement=True, nullable=False),
            sa.Column("id", sa.String(64), nullable=False),
            sa.Column("document", sa.JSON, nullable=False),
            sa.PrimaryKeyConstraint("sequence", name=f"pk_{name}"),
            sa.UniqueConstraint("id", name=f"uq_{name}_id"),
        ]
        if parent:
            items += [
                sa.Column("parent_id", sa.String(64), nullable=False),
                sa.ForeignKeyConstraint(["parent_id"], [f"{parent}.id"], f"fk_{name}_parent_id"),
            ]
        if name == "boundaries":
            items += [
                sa.Column("revision", sa.Integer, nullable=False),
                sa.UniqueConstraint(
                    "parent_id", "revision", name="uq_boundaries_parent_id_revision"
                ),
            ]
        op.create_table(name, *items)
        if parent:
            op.create_index(f"ix_{name}_parent_id", name, ["parent_id"])


def downgrade() -> None:
    for name, _ in reversed(_TABLES):
        op.drop_table(name)
