"""create reading_answers table

Revision ID: c5d2f7a81e36
Revises: a9c4e7d15b38
Create Date: 2026-12-22 22:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c5d2f7a81e36'
down_revision: Union[str, None] = 'a9c4e7d15b38'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('reading_answers',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('text_id', sa.String(length=40), nullable=False),
    sa.Column('question_id', sa.String(length=20), nullable=False),
    sa.Column('answer', sa.String(length=300), nullable=False),
    sa.Column('correct', sa.Boolean(), nullable=False),
    sa.Column('answered_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'text_id', 'question_id', name='uq_reading_answers_user_question'),
    )


def downgrade() -> None:
    op.drop_table('reading_answers')
