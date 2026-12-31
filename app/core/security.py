from dataclasses import dataclass
from functools import lru_cache

import jwt
import structlog
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.core.exceptions import UnauthorizedError

bearer_scheme = HTTPBearer(auto_error=False)

# O relogio do Supabase e o da API podem divergir. Sem folga, um token emitido "no futuro"
# por um segundo e recusado logo depois do login.
FOLGA_RELOGIO_SEGUNDOS = 10


@dataclass
class CurrentUser:
    id: str
    email: str | None = None


@lru_cache
def get_jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(settings.supabase_jwks_url)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    if credentials is None:
        raise UnauthorizedError("Token de autenticacao ausente")

    token = credentials.credentials
    try:
        signing_key = get_jwks_client().get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256"],
            audience="authenticated",
            leeway=FOLGA_RELOGIO_SEGUNDOS,
        )
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise UnauthorizedError("Token invalido ou expirado") from exc

    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedError("Token sem identificador de usuario")

    # A partir daqui, todo log da requisicao mostra quem esta logado.
    request.state.user_id = user_id
    structlog.contextvars.bind_contextvars(user_id=user_id)

    return CurrentUser(id=user_id, email=payload.get("email"))


async def get_optional_user(request: Request) -> CurrentUser | None:
    # Sem Depends(bearer_scheme): quase toda rota passa por aqui, e o Swagger poria o cadeado ate
    # nas publicas.
    credentials = await bearer_scheme(request)
    if credentials is None:
        return None
    try:
        return await get_current_user(request, credentials)
    except UnauthorizedError:
        return None
