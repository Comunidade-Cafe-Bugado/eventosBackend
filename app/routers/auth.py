from fastapi import APIRouter, Depends, Path, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.limiter import limiter
from app.core.openapi import erros
from app.core.security import CurrentUser, get_current_user
from app.db.session import get_db
from app.schemas.auth import (
    AuthUser,
    LoginRequest,
    LoginResponse,
    OAuthCallbackRequest,
    OAuthStartResponse,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    UpdatePasswordRequest,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Entra com e-mail e senha",
    responses=erros(
        {
            401: "E-mail ou senha incorretos.",
            429: "Muitas tentativas seguidas do mesmo endereço: o limite é de 10 por minuto.",
        }
    ),
)
@limiter.limit("10/minute")
async def login(request: Request, data: LoginRequest, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    """Devolve o `access_token`, que as outras rotas pedem no cabeçalho `Authorization: Bearer`."""
    service = AuthService(db)
    return await service.login(data.email, data.password)


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=201,
    summary="Cria uma conta",
    responses=erros(
        {
            400: "A conta foi criada, mas o perfil não pôde ser salvo.",
            409: "Já existe uma conta com este e-mail.",
            429: "Muitas tentativas seguidas do mesmo endereço: o limite é de 5 por minuto.",
        }
    ),
)
@limiter.limit("5/minute")
async def register(
    request: Request, data: RegisterRequest, db: AsyncSession = Depends(get_db)
) -> RegisterResponse:
    """A conta nasce com o papel `participante`. Se o e-mail precisar de confirmação,
    `confirmacao_pendente` vem `true` e a resposta não traz token.
    """
    service = AuthService(db)
    return await service.register(data)


@router.get(
    "/oauth/{provider}",
    response_model=OAuthStartResponse,
    summary="Inicia o login com GitHub ou Google",
    responses=erros({503: "Indisponível no ambiente local."}),
)
async def oauth_start(
    provider: str = Path(description="`github` ou `google`.", examples=["github"]),
    db: AsyncSession = Depends(get_db),
) -> OAuthStartResponse:
    """Devolve o endereço para onde a pessoa deve ser levada. Não funciona no ambiente local."""
    service = AuthService(db)
    url = await service.start_oauth(provider)
    return OAuthStartResponse(url=url)


@router.post(
    "/oauth/callback",
    response_model=LoginResponse,
    summary="Conclui o login com GitHub ou Google",
    responses=erros({401: "Código inválido ou vencido."}),
)
async def oauth_callback(data: OAuthCallbackRequest, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    """Troca o código recebido pelo token da API. No primeiro acesso, cria a conta com o papel
    `participante`.
    """
    service = AuthService(db)
    return await service.oauth_callback(data)


@router.get("/me", response_model=AuthUser, summary="Mostra a conta logada")
async def get_me(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AuthUser:
    service = AuthService(db)
    return await service.get_me(current_user)


@router.post(
    "/update-password",
    status_code=204,
    summary="Troca a senha de quem está logado",
    responses=erros({401: "Ou a senha atual está incorreta."}),
)
async def update_password(
    data: UpdatePasswordRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Pede a senha atual para confirmar."""
    service = AuthService(db)
    await service.update_password(current_user, data.senha_atual, data.nova_senha)


@router.post(
    "/reset-password",
    status_code=204,
    summary="Envia o e-mail de troca de senha",
    responses=erros({429: "Muitas tentativas seguidas do mesmo endereço: o limite é de 5 por minuto."}),
)
@limiter.limit("5/minute")
async def reset_password(
    request: Request, data: ResetPasswordRequest, db: AsyncSession = Depends(get_db)
) -> None:
    """Responde `204` mesmo que o e-mail não tenha conta, para não revelar quem está cadastrado."""
    service = AuthService(db)
    await service.request_password_reset(data.email)
