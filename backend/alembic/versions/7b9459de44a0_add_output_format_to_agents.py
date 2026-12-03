"""add output format to agents

Revision ID: 7b9459de44a0
Revises: 6ab64cb1ab3d
Create Date: 2026-11-14 09:47:33.266176

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7b9459de44a0'
down_revision: Union[str, Sequence[str], None] = '6ab64cb1ab3d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add output_format to agents."""

    op.add_column(
        "agents",
        sa.Column(
            "output_format",
            sa.String(length=10),
            nullable=False,
            server_default="text",
        ),
    )

    op.alter_column(
        "agents",
        "output_format",
        server_default=None,
    )


def downgrade() -> None:
    """Remove output_format from agents."""

    op.drop_column("agents", "output_format")