import time

import jwt
import pytest
from fastapi import Request
from fastapi.security import HTTPAuthorizationCredentials

from app.core.exceptions import UnauthorizedError
from app.core.security import get_current_user
from tests.conftest import TEST_PRIVATE_KEY


def _credenciais(emitido_em: int, expira_em: int) -> HTTPAuthorizationCredentials:
    agora = int(time.time())
    payload = {"sub": "u-1", "aud": "authenticated", "iat": agora + emitido_em, "exp": agora + expira_em}
    token = jwt.encode(payload, TEST_PRIVATE_KEY, algorithm="ES256")
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


async def test_aceita_token_com_relogios_um_pouco_diferentes():
    assert (
        await get_current_user(Request({"type": "http"}), _credenciais(emitido_em=5, expira_em=3600))
    ).id == "u-1"


@pytest.mark.parametrize(("emitido_em", "expira_em"), [(60, 3600), (-3600, -60)])
async def test_recusa_token_do_futuro_ou_expirado(emitido_em: int, expira_em: int):
    with pytest.raises(UnauthorizedError):
        await get_current_user(Request({"type": "http"}), _credenciais(emitido_em, expira_em))
