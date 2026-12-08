from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = depends_on = None


def upgrade():
    with op.batch_alter_table('resources') as batch:
        batch.add_column(sa.Column('slug', sa.String(), nullable=True))
        batch.add_column(sa.Column('media_type', sa.String(), nullable=False, server_default='anime'))
        batch.add_column(sa.Column('format', sa.String(), nullable=False, server_default='TV'))
        batch.add_column(sa.Column('english_title', sa.String(), nullable=False, server_default=''))
        batch.add_column(sa.Column('japanese_title', sa.String(), nullable=False, server_default=''))
        batch.add_column(sa.Column('genres', sa.JSON(), nullable=False, server_default='[]'))
        batch.add_column(sa.Column('score', sa.Float(), nullable=False, server_default='0'))
        batch.add_column(sa.Column('members_count', sa.Integer(), nullable=False, server_default='0'))
        batch.add_column(sa.Column('release_year', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('status', sa.String(), nullable=False, server_default='Finished'))
        batch.add_column(sa.Column('episodes', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('chapters', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('studio', sa.String(), nullable=False, server_default=''))
        batch.add_column(sa.Column('poster_url', sa.String(), nullable=False, server_default=''))
    op.create_index('ix_resources_slug', 'resources', ['slug'])

    with op.batch_alter_table('feedback') as batch:
        batch.add_column(sa.Column('rating', sa.Float(), nullable=True))
        batch.add_column(sa.Column('watchlist_status', sa.String(), nullable=True))
        batch.add_column(sa.Column('progress', sa.Integer(), nullable=False, server_default='0'))


def downgrade():
    raise RuntimeError('Destructive downgrade is not supported')
