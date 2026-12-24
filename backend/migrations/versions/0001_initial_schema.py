"""initial schema"""

from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('entries',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('date', sa.Text(), nullable=False),
        sa.Column('time', sa.Text(), nullable=False),
        sa.Column('heading', sa.Text(), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('location', sa.Text(), nullable=True),
        sa.Column('country', sa.Text(), nullable=True),
        sa.Column('lat', sa.REAL(), nullable=True),
        sa.Column('lng', sa.REAL(), nullable=True),
        sa.CheckConstraint("""
        (location IS NULL AND country IS NULL AND lat IS NULL AND lng IS NULL)
        OR (location IS NOT NULL AND country IS NOT NULL AND lat IS NOT NULL AND lng IS NOT NULL
            AND lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180)
    """, name='valid_location'),
        sa.PrimaryKeyConstraint('id'),
        sqlite_autoincrement=True
    )
    op.create_table('entry_tags',
        sa.Column('entry_id', sa.Integer(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['entry_id'], ['entries.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('entry_id', 'position')
    )
    op.create_table('photos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('entry_id', sa.Integer(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('data', sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(['entry_id'], ['entries.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sqlite_autoincrement=True
    )
    op.create_index('ix_photos_entry_position', 'photos', ['entry_id', 'position'])


def downgrade():
    op.drop_index('ix_photos_entry_position', 'photos')
    op.drop_table('photos')
    op.drop_table('entry_tags')
    op.drop_table('entries')
