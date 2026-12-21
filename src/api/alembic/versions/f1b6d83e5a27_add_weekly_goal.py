"""add weekly goal to player profiles

Revision ID: f1b6d83e5a27
Revises: e7b2c94a1f03
Create Date: 2026-12-22 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f1b6d83e5a27'
down_revision: Union[str, None] = 'e7b2c94a1f03'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # NULL means no weekly goal, which is what every existing player starts with (#141)
    op.add_column('player_profiles', sa.Column('weekly_goal', sa.SmallInteger(), nullable=True))
    op.create_check_constraint('ck_player_profiles_weekly_goal', 'player_profiles', 'weekly_goal IN (2, 3, 5)')


def downgrade() -> None:
    op.drop_constraint('ck_player_profiles_weekly_goal', 'player_profiles', type_='check')
    op.drop_column('player_profiles', 'weekly_goal')
