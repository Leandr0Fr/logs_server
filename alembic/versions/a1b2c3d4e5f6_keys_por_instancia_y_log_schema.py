"""keys por instancia y log_schema

- apikey pasa de app_id a instance_id: cada instancia (dev/production)
  tiene sus propias keys, y la ingesta resuelve la instancia desde la key.
- app.log_schema: estructura declarada del payload `data`.

Las keys existentes se borran (pre-lanzamiento, se regeneran en un click):
no hay forma de decidir a qué instancia pertenecía una key de app.

Revision ID: a1b2c3d4e5f6
Revises: 97b1cc712fb4
Create Date: 2026-08-29

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: str | Sequence[str] | None = "97b1cc712fb4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(table: str) -> set[str]:
    """Nombres de columnas actuales de la tabla."""
    inspector = sa.inspect(op.get_bind())
    return {col["name"] for col in inspector.get_columns(table)}


def upgrade() -> None:
    """Mueve las keys a la instancia y agrega app.log_schema.

    Defensiva: la migración init crea el esquema con metadata.create_all,
    así que una DB fresca ya nace con el modelo nuevo y acá no hay nada
    que hacer.
    """
    if "app_id" in _columns("apikey"):
        op.execute("DELETE FROM apikey")
        op.drop_column("apikey", "app_id")
        op.add_column(
            "apikey",
            sa.Column(
                "instance_id",
                sa.Integer,
                sa.ForeignKey("appinstance.id"),
                nullable=False,
            ),
        )
        op.create_index("ix_apikey_instance_id", "apikey", ["instance_id"])

    if "log_schema" not in _columns("app"):
        op.add_column("app", sa.Column("log_schema", JSONB, nullable=True))


def downgrade() -> None:
    """Vuelve las keys a nivel app (se borran) y quita log_schema."""
    op.execute("DELETE FROM apikey")
    op.drop_index("ix_apikey_instance_id", table_name="apikey")
    op.drop_column("apikey", "instance_id")
    op.add_column(
        "apikey",
        sa.Column("app_id", sa.Integer, sa.ForeignKey("app.id"), nullable=False),
    )
    op.create_index("ix_apikey_app_id", "apikey", ["app_id"])

    op.drop_column("app", "log_schema")
