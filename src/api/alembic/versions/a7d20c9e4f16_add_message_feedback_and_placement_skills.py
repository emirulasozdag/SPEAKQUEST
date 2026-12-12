"""add message feedback and placement skills

Revision ID: a7d20c9e4f16
Revises: c41f8e2d7a93
Create Date: 2026-12-12 17:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a7d20c9e4f16'
down_revision: Union[str, None] = 'c41f8e2d7a93'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Messages from before this migration keep an empty feedback: the AI's comment was never stored
    op.add_column('dialogue_messages', sa.Column('feedback', sa.Text(), server_default='', nullable=False))
    op.add_column('dialogue_messages', sa.Column('correctly_used', sa.JSON(), server_default=sa.text("'[]'"), nullable=False))
    op.add_column('dialogue_messages', sa.Column('practice', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table('placement_skills',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('category', sa.String(length=30), nullable=False),
    sa.Column('correct', sa.SmallInteger(), nullable=False),
    sa.Column('total', sa.SmallInteger(), nullable=False),
    sa.Column('taken_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("category IN ('present_simple', 'past_simple', 'question_formation', 'prepositions', 'vocabulary_usage')", name='ck_placement_skills_category'),
    sa.CheckConstraint('total > 0 AND correct BETWEEN 0 AND total', name='ck_placement_skills_correct'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'category', name='uq_placement_skills_user_category')
    )


def downgrade() -> None:
    op.drop_table('placement_skills')
    op.drop_column('dialogue_messages', 'practice')
    op.drop_column('dialogue_messages', 'correctly_used')
    op.drop_column('dialogue_messages', 'feedback')
