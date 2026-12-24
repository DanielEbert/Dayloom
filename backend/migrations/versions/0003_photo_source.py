"""remember where web images come from"""

from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('photos', sa.Column('source', sa.Text(), nullable=True))


def downgrade():
    with op.batch_alter_table('photos') as batch_op:
        batch_op.drop_column('source')
