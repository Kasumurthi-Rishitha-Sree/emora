"""crisis alerts on by default for trusted contacts

Revision ID: 7c3e2a9d1b44
Revises: 610da619d0c4
Create Date: 2026-12-11 17:50:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "7c3e2a9d1b44"
down_revision: Union[str, Sequence[str], None] = "610da619d0c4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("trusted_contacts", schema=None) as batch_op:
        batch_op.alter_column("notify_on_crisis", existing_type=sa.Boolean(), server_default=sa.true(),
                              existing_nullable=False)
    op.execute(sa.text("UPDATE trusted_contacts SET notify_on_crisis = :t").bindparams(t=True))


def downgrade() -> None:
    with op.batch_alter_table("trusted_contacts", schema=None) as batch_op:
        batch_op.alter_column("notify_on_crisis", existing_type=sa.Boolean(), server_default=sa.false(),
                              existing_nullable=False)
