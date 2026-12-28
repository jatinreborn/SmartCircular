"""Independent additive lineage. Never stamp a site's existing Alembic history."""
from alembic import context
from flask import current_app

db = current_app.extensions["migrate"].db
with db.engine.connect() as connection:
    context.configure(connection=connection, target_metadata=db.metadata,
                      version_table="smartcircular_phase3c_version")
    with context.begin_transaction():
        context.run_migrations()
