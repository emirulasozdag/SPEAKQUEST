"""add reaction and trust_change to dialogue messages

Revision ID: f7a3c1d9e284
Revises: c5d2f7a81e36
Create Date: 2026-12-23 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f7a3c1d9e284'
down_revision: Union[str, None] = 'c5d2f7a81e36'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Messages from before have no reaction: it was never stored
    op.add_column('dialogue_messages', sa.Column('reaction', sa.Text(), nullable=True))
    op.add_column('dialogue_messages', sa.Column('trust_change', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    op.drop_column('dialogue_messages', 'trust_change')
    op.drop_column('dialogue_messages', 'reaction')
