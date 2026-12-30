"""Store optional signature observations and the independent administrator decision."""
import sqlalchemy as sa
from alembic import op

revision = "phase3c_02"
down_revision = "phase3c_01"


def upgrade():
    # Fresh databases created by phase3c_01 already use current model metadata.
    if not sa.inspect(op.get_bind()).has_table("signature_reviews"):
        op.create_table(
            "signature_reviews",
            sa.Column("circular_id", sa.Integer, sa.ForeignKey("circulars.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("result", sa.String(40), nullable=False),
            sa.Column("evidence", sa.Text),
            sa.Column("authority", sa.String(60)),
            sa.Column("preview", sa.LargeBinary),
            sa.Column("decision", sa.String(10)),
        )


def downgrade():
    raise RuntimeError("Restore a backup to avoid dropping signature decisions.")
