"""init

Crea el esquema completo desde SQLModel.metadata y siembra los roles.

Revision ID: 97b1cc712fb4
Revises:
Create Date: 2026-03-01 23:52:19.571806

"""

from collections.abc import Sequence

from sqlmodel import SQLModel

from alembic import op

# Registra todos los modelos en SQLModel.metadata.
from src.database import models  # noqa: F401

# revision identifiers, used by Alembic.
revision: str = "97b1cc712fb4"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Crea todas las tablas e inserta los catálogos de roles."""
    SQLModel.metadata.create_all(op.get_bind())
    op.execute("INSERT INTO role (name) VALUES ('GOD'), ('DEV'), ('USER')")
    op.execute(
        "INSERT INTO projectrole (name) "
        "VALUES ('OWNER'), ('EDITOR'), ('WRITER'), ('READER')"
    )


def downgrade() -> None:
    """Elimina todas las tablas."""
    SQLModel.metadata.drop_all(op.get_bind())
