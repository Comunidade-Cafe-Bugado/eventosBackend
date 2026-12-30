import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user_role import UserRole
from app.rbac.roles import Role


@pytest.mark.parametrize(
    "user_id", ["12345678-1234-4123-8123-123456789012", "12345678-1234-4e12-8123-123456789012"]
)
async def test_uuid_so_com_numeros_continua_sendo_texto(db_session: AsyncSession, user_id: str):
    db_session.add(UserRole(user_id=uuid.UUID(user_id), role=Role.ADMIN))
    await db_session.commit()
    db_session.expunge_all()

    assert (await db_session.execute(select(UserRole.user_id))).scalar_one() == uuid.UUID(user_id)
