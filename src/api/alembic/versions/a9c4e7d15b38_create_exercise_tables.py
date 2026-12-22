"""create exercise_rounds and exercise_answers tables

Revision ID: a9c4e7d15b38
Revises: f1b6d83e5a27
Create Date: 2026-12-22 20:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a9c4e7d15b38'
down_revision: Union[str, None] = 'f1b6d83e5a27'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CATEGORIES = "('present_simple', 'past_simple', 'question_formation', 'prepositions', 'vocabulary_usage')"


def upgrade() -> None:
    op.create_table('exercise_rounds',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('category', sa.String(length=30), nullable=False),
    sa.Column('level', sa.String(length=2), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('exercise_ids', sa.JSON(), nullable=False),
    sa.Column('shuffle_key', sa.String(length=32), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('active', 'finished')", name='ck_exercise_rounds_status'),
    sa.CheckConstraint(f"category IN {CATEGORIES}", name='ck_exercise_rounds_category'),
    sa.CheckConstraint("level IN ('A1', 'A2', 'B1', 'B2')", name='ck_exercise_rounds_level'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('id', 'user_id', name='uq_exercise_rounds_id_user'),
    sqlite_autoincrement=True,
    )
    op.create_index('ix_exercise_rounds_user_id', 'exercise_rounds', ['user_id'], unique=False)
    op.create_index(
        'uq_exercise_rounds_one_active_per_user', 'exercise_rounds', ['user_id'], unique=True,
        postgresql_where=sa.text("status = 'active'"), sqlite_where=sa.text("status = 'active'"),
    )
    op.create_table('exercise_answers',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('round_id', sa.Integer(), nullable=False),
    sa.Column('exercise_id', sa.String(length=40), nullable=False),
    sa.Column('answer', sa.String(length=200), nullable=False),
    sa.Column('correct', sa.Boolean(), nullable=False),
    sa.Column('answered_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(
        ['round_id', 'user_id'], ['exercise_rounds.id', 'exercise_rounds.user_id'],
        name='fk_exercise_answers_round_user', ondelete='CASCADE',
    ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('round_id', 'exercise_id', name='uq_exercise_answers_round_exercise'),
    sqlite_autoincrement=True,
    )
    op.create_index(
        'ix_exercise_answers_user_exercise', 'exercise_answers', ['user_id', 'exercise_id'], unique=False
    )


def downgrade() -> None:
    op.drop_index('ix_exercise_answers_user_exercise', table_name='exercise_answers')
    op.drop_table('exercise_answers')
    op.drop_index('uq_exercise_rounds_one_active_per_user', table_name='exercise_rounds')
    op.drop_index('ix_exercise_rounds_user_id', table_name='exercise_rounds')
    op.drop_table('exercise_rounds')
