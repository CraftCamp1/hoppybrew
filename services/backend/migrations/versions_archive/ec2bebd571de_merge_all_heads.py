"""merge_all_heads

Revision ID: ec2bebd571de
Revises: 5d291532a520, add_beerxml_fields, add_recipe_editor_features, add_workflow_history
Create Date: 2025-12-15 11:12:27.428077

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ec2bebd571de'
down_revision: Union[str, None] = ('5d291532a520', 'add_beerxml_fields', 'add_recipe_editor_features', 'add_workflow_history')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
