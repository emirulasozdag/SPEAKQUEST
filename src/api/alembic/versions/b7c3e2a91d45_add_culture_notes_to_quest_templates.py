"""add culture notes to quest templates

Revision ID: b7c3e2a91d45
Revises: 706b72ba4d39
Create Date: 2026-11-30 18:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7c3e2a91d45'
down_revision: Union[str, None] = '706b72ba4d39'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing rows get an empty list; the content seed fills the real notes right after
    op.add_column('quest_templates', sa.Column('culture_notes', sa.JSON(), nullable=False, server_default=sa.text("'[]'")))


def downgrade() -> None:
    op.drop_column('quest_templates', 'culture_notes')
