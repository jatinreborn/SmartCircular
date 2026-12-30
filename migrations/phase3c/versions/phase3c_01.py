"""Extend a verified SmartCircular schema without modifying existing records."""
import sqlalchemy as sa
from alembic import op

revision = "phase3c_01"
down_revision = None


def upgrade():
    from app.extensions import db

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    names = set(inspector.get_table_names()) - {"smartcircular_phase3c_version"}
    if not names:
        db.metadata.create_all(bind)
        return
    # Live metadata also includes optional tables added by later revisions.
    additions = {"recipient_engagement", "notification_reads", "circular_revisions", "signature_reviews"}
    for table in db.metadata.sorted_tables:
        if table.name in additions and table.name not in names:
            continue
        if table.name not in names:
            raise RuntimeError("Missing baseline table " + table.name)
        actual = {c["name"] for c in inspector.get_columns(table.name)}
        missing = set(table.columns.keys()) - actual
        if missing or inspector.get_pk_constraint(table.name)["constrained_columns"] != list(table.primary_key.columns.keys()):
            raise RuntimeError(f"Incompatible schema for {table.name}. Missing columns: {sorted(missing)}")
    if "recipient_engagement" not in names:
        op.create_table("recipient_engagement",
            sa.Column("recipient_id", sa.Integer, sa.ForeignKey("circular_recipients.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("first_opened_at", sa.DateTime),
            sa.Column("unread", sa.Boolean, nullable=False),
            sa.Column("saved", sa.Boolean, nullable=False),
            sa.Column("tracked_from_start", sa.Boolean, nullable=False))
    if "notification_reads" not in names:
        op.create_table("notification_reads",
            sa.Column("recipient_id", sa.Integer, sa.ForeignKey("circular_recipients.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("event_key", sa.String(100), primary_key=True))
    if "circular_revisions" not in names:
        op.create_table("circular_revisions",
            sa.Column("circular_id", sa.Integer, sa.ForeignKey("circulars.id"), primary_key=True),
            sa.Column("previous_id", sa.Integer, sa.ForeignKey("circulars.id"), nullable=False, index=True))


def downgrade():
    raise RuntimeError("Restore a verified backup instead of dropping engagement history.")
