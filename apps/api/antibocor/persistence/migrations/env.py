"""Alembic environment: migrations run online against the configured database."""
from alembic import context

from antibocor.persistence import db, schema

with db.engine.connect() as connection:
    context.configure(connection=connection, target_metadata=schema.Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
