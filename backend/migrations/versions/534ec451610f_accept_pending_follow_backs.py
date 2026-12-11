"""accept pending follow backs

Revision ID: 534ec451610f
Revises: bbd6a9441e74
Create Date: 2026-12-11 22:37:57.392213

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '534ec451610f'
down_revision: Union[str, Sequence[str], None] = 'bbd6a9441e74'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
