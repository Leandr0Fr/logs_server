"""
Siembra el usuario GOD desde GOD_USERNAME/GOD_PASSWORD (idempotente).

Se corre en el entrypoint, después de las migraciones y antes de la API:

    python -m src.seed
"""

import asyncio

from sqlmodel import select

from src.config.settings import settings
from src.database.engine import async_engine
from src.database.models import Credential, Role, User, UserRole
from src.database.session import async_session_factory
from src.enums.role import PlatformRole
from src.utils.security import hash_password


async def seed_god() -> None:
    """Crea el usuario GOD si no existe. Sin credenciales configuradas, no hace nada."""
    if not settings.GOD_USERNAME or not settings.GOD_PASSWORD:
        print("seed: GOD_USERNAME/GOD_PASSWORD sin configurar, no se siembra admin")
        return

    async with async_session_factory() as session:
        existing = (
            await session.exec(
                select(User).where(User.username == settings.GOD_USERNAME)
            )
        ).first()
        if existing is not None:
            print(f"seed: el usuario {settings.GOD_USERNAME!r} ya existe")
            return

        god_role = (
            await session.exec(
                select(Role).where(Role.name == PlatformRole.GOD.value)
            )
        ).first()
        if god_role is None:
            raise RuntimeError("Rol GOD no inicializado: correr las migraciones antes")

        user = User(username=settings.GOD_USERNAME)
        session.add(user)
        await session.flush()
        session.add(
            Credential(
                user_id=user.id,
                hashed_password=hash_password(settings.GOD_PASSWORD),
            )
        )
        session.add(UserRole(user_id=user.id, role_id=god_role.id))
        await session.commit()
        print(f"seed: usuario GOD {settings.GOD_USERNAME!r} creado")


async def main() -> None:
    """Punto de entrada: siembra y libera el engine."""
    try:
        await seed_god()
    finally:
        await async_engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
