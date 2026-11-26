"""Initial schema and booking exclusion constraints."""

from alembic import op

from app.database.base import Base
import app.models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    Base.metadata.create_all(bind=op.get_bind())
    op.execute(
        """
        ALTER TABLE bookings
        ADD CONSTRAINT bookings_studio_no_overlap
        EXCLUDE USING gist (
            studio_id WITH =,
            tstzrange(starts_at, ends_at, '[)') WITH &&
        )
        WHERE (status IN ('HOLD', 'CONFIRMED'))
        """
    )
    op.execute(
        """
        ALTER TABLE bookings
        ADD CONSTRAINT bookings_photographer_no_overlap
        EXCLUDE USING gist (
            photographer_id WITH =,
            tstzrange(starts_at, ends_at, '[)') WITH &&
        )
        WHERE (status IN ('HOLD', 'CONFIRMED') AND photographer_id IS NOT NULL)
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE bookings DROP CONSTRAINT IF EXISTS bookings_photographer_no_overlap")
    op.execute("ALTER TABLE bookings DROP CONSTRAINT IF EXISTS bookings_studio_no_overlap")
    Base.metadata.drop_all(bind=op.get_bind())
