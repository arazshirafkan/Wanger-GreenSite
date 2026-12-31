"""Alembic environment. The application supplies the connection."""

from alembic import context

from wanger_greensite.infrastructure.database import metadata

context.configure(
    connection=context.config.attributes["connection"],
    target_metadata=metadata,
    render_as_batch=True,
)
with context.begin_transaction():
    context.run_migrations()
