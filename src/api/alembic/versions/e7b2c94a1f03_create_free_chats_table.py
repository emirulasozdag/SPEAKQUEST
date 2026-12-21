"""create free chats table and let messages belong to a free chat

Revision ID: e7b2c94a1f03
Revises: d3a9f61c2b84
Create Date: 2026-12-21 22:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e7b2c94a1f03'
down_revision: Union[str, None] = 'd3a9f61c2b84'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TOPICS = "('present_simple', 'past_simple', 'question_formation', 'prepositions', 'vocabulary_usage')"


def upgrade() -> None:
    op.create_table('free_chats',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('npc_id', sa.Integer(), nullable=False),
    sa.Column('topic', sa.String(length=30), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('player_messages', sa.Integer(), server_default='0', nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('active', 'finished')", name='ck_free_chats_status'),
    sa.CheckConstraint(f"topic IN {TOPICS}", name='ck_free_chats_topic'),
    sa.CheckConstraint('player_messages BETWEEN 0 AND 8', name='ck_free_chats_player_messages'),
    sa.ForeignKeyConstraint(['npc_id'], ['npcs.id']),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_free_chats_user_id', 'free_chats', ['user_id'], unique=False)
    op.create_index(
        'uq_free_chats_one_active_per_user', 'free_chats', ['user_id'], unique=True,
        postgresql_where=sa.text("status = 'active'"), sqlite_where=sa.text("status = 'active'"),
    )
    # Every message so far belongs to a quest: the new column is empty for all of them
    op.add_column('dialogue_messages', sa.Column('free_chat_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_dialogue_messages_free_chat_id'), 'dialogue_messages', ['free_chat_id'], unique=False)
    op.create_foreign_key(
        'fk_dialogue_messages_free_chat_id', 'dialogue_messages', 'free_chats', ['free_chat_id'], ['id'],
        ondelete='CASCADE',
    )
    op.alter_column('dialogue_messages', 'quest_progress_id', existing_type=sa.Integer(), nullable=True)
    op.create_check_constraint(
        'ck_dialogue_messages_one_conversation', 'dialogue_messages',
        '(quest_progress_id IS NULL) <> (free_chat_id IS NULL)',
    )


def downgrade() -> None:
    # Free chat messages have no quest to go back to; they go with their chats
    # (their corrections, skill observations and line help go with them: ON DELETE CASCADE)
    op.execute('DELETE FROM dialogue_messages WHERE free_chat_id IS NOT NULL')
    op.drop_constraint('ck_dialogue_messages_one_conversation', 'dialogue_messages', type_='check')
    op.alter_column('dialogue_messages', 'quest_progress_id', existing_type=sa.Integer(), nullable=False)
    op.drop_constraint('fk_dialogue_messages_free_chat_id', 'dialogue_messages', type_='foreignkey')
    op.drop_index(op.f('ix_dialogue_messages_free_chat_id'), table_name='dialogue_messages')
    op.drop_column('dialogue_messages', 'free_chat_id')
    op.drop_index('uq_free_chats_one_active_per_user', table_name='free_chats')
    op.drop_index('ix_free_chats_user_id', table_name='free_chats')
    op.drop_table('free_chats')
