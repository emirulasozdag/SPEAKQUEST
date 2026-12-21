"""add A1 and B2 levels

The three level CHECK constraints accept A1, A2, B1 and B2 (#113). Existing rows keep their values.
Downgrading is refused while any profile or quest still uses A1 or B2, because the old constraints
would reject those rows.

Revision ID: c8a4f1e6b2d0
Revises: b5e81c3d9f27
Create Date: 2026-12-21 15:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c8a4f1e6b2d0'
down_revision: Union[str, None] = 'b5e81c3d9f27'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_LEVELS = "('A2', 'B1')"
NEW_LEVELS = "('A1', 'A2', 'B1', 'B2')"
# (table, column, constraint name)
LEVEL_COLUMNS = (
    ('player_profiles', 'english_level', 'ck_player_profiles_english_level'),
    ('quest_templates', 'min_level', 'ck_quest_templates_min_level'),
    ('quest_templates', 'max_level', 'ck_quest_templates_max_level'),
)


def _replace_constraints(levels: str) -> None:
    for table, column, name in LEVEL_COLUMNS:
        op.drop_constraint(name, table, type_='check')
        op.create_check_constraint(name, table, f"{column} IN {levels}")


def upgrade() -> None:
    _replace_constraints(NEW_LEVELS)


def downgrade() -> None:
    connection = op.get_bind()
    for table, column, _ in LEVEL_COLUMNS:
        count = connection.execute(
            sa.text(f"SELECT COUNT(*) FROM {table} WHERE {column} NOT IN {OLD_LEVELS}")
        ).scalar_one()
        if count:
            raise RuntimeError(
                f"Cannot downgrade: {count} row(s) in {table}.{column} use A1 or B2. "
                "Change them to A2 or B1 first."
            )
    _replace_constraints(OLD_LEVELS)
