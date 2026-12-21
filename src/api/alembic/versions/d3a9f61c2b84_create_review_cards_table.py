"""create review cards table

Revision ID: d3a9f61c2b84
Revises: d2f8a61b7c35
Create Date: 2026-12-21 16:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd3a9f61c2b84'
down_revision: Union[str, None] = 'd2f8a61b7c35'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('review_cards',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('card_key', sa.String(length=300), nullable=False),
    sa.Column('streak', sa.SmallInteger(), nullable=False),
    sa.Column('due_on', sa.Date(), nullable=True),
    sa.Column('last_reviewed_on', sa.Date(), nullable=False),
    sa.Column('reviews', sa.Integer(), nullable=False),
    sa.Column('correct_reviews', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('streak >= 0 AND reviews >= 1 AND correct_reviews BETWEEN 0 AND reviews', name='ck_review_cards_counts'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'card_key', name='uq_review_cards_user_key'),
    # Only SQLite reads this; PostgreSQL never reuses ids anyway
    sqlite_autoincrement=True,
    )


def downgrade() -> None:
    op.drop_table('review_cards')
