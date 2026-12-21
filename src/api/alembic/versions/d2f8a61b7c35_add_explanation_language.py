"""add explanation language to player profiles and language errors

Revision ID: d2f8a61b7c35
Revises: c8a4f1e6b2d0
Create Date: 2026-12-21 12:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd2f8a61b7c35'
down_revision: Union[str, None] = 'c8a4f1e6b2d0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Every existing player and every stored explanation is Turkish, which is the server default
    op.add_column('player_profiles', sa.Column('explanation_language', sa.String(length=2), server_default='tr', nullable=False))
    op.create_check_constraint('ck_player_profiles_explanation_language', 'player_profiles', "explanation_language IN ('tr', 'en')")
    op.add_column('language_errors', sa.Column('explanation_language', sa.String(length=2), server_default='tr', nullable=False))
    op.create_check_constraint('ck_language_errors_explanation_language', 'language_errors', "explanation_language IN ('tr', 'en')")


def downgrade() -> None:
    op.drop_constraint('ck_language_errors_explanation_language', 'language_errors', type_='check')
    op.drop_column('language_errors', 'explanation_language')
    op.drop_constraint('ck_player_profiles_explanation_language', 'player_profiles', type_='check')
    op.drop_column('player_profiles', 'explanation_language')
