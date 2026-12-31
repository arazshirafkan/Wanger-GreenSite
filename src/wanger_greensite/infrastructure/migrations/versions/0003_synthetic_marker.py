"""Make synthetic a marker of its own."""

from collections.abc import Callable
from typing import Any

import sqlalchemy as sa
from alembic import op

from wanger_greensite.shared import upgrade as rewrite

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

_LABELLED = ("boundaries", "observations", "climate_series")


def upgrade() -> None:
    for table in _LABELLED:
        _rewrite(table, rewrite.split_label)
    _rewrite("sites", rewrite.split_site)
    _rewrite("analysis_runs", rewrite.split_run)
    _rewrite("record_changes", rewrite.split_change)


def downgrade() -> None:
    for table in _LABELLED:
        _rewrite(table, rewrite.merge_label)
    _rewrite("sites", rewrite.merge_site)
    _rewrite("analysis_runs", rewrite.merge_run)
    _rewrite("record_changes", rewrite.merge_change)


def _rewrite(name: str, change: Callable[[dict[str, Any]], None]) -> None:
    table = sa.table(name, sa.column("sequence", sa.Integer), sa.column("document", sa.JSON))
    connection = op.get_bind()
    # One record at a time: a document can be large.
    for sequence in connection.execute(sa.select(table.c.sequence)).scalars().all():
        document = connection.execute(
            sa.select(table.c.document).where(table.c.sequence == sequence)
        ).scalar_one()
        try:
            change(document)
        except (KeyError, TypeError, AttributeError):
            # A damaged record stays as it is. It is listed as invalid, as before.
            continue
        connection.execute(
            sa.update(table).where(table.c.sequence == sequence).values(document=document)
        )
