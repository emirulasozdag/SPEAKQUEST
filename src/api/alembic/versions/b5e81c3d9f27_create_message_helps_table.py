"""create message helps table

Revision ID: b5e81c3d9f27
Revises: a7d20c9e4f16
Create Date: 2026-12-18 22:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b5e81c3d9f27'
down_revision: Union[str, None] = 'a7d20c9e4f16'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('message_helps',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('message_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('simpler', 'turkish')", name='ck_message_helps_kind'),
    sa.ForeignKeyConstraint(['message_id'], ['dialogue_messages.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('message_id', 'kind', name='uq_message_helps_message_kind')
    )
    op.create_index(op.f('ix_message_helps_message_id'), 'message_helps', ['message_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_message_helps_message_id'), table_name='message_helps')
    op.drop_table('message_helps')
