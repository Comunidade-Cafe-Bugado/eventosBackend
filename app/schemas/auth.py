import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.rbac.roles import Role
from app.utils.validators import validar_idade_minima


class LoginRequest(BaseModel):
    email: str = Field(description="E-mail da conta.", examples=["pessoa@exemplo.com"])
    password: str


class RegisterRequest(BaseModel):
    nome: str
    sobrenome: str
    email: str = Field(description="E-mail da nova conta.", examples=["pessoa@exemplo.com"])
    senha: str = Field(description="No mínimo 6 caracteres.")
    confirma_senha: str = Field(description="Igual ao campo `senha`.")
    data_nascimento: date = Field(
        description="Formato AAAA-MM-DD. É preciso ter 18 anos ou mais.", examples=["1995-08-20"]
    )
    github: str = Field(description="Usuário do GitHub.")
    linkedin: str = Field(description="Endereço do perfil no LinkedIn.")

    @field_validator("email")
    @classmethod
    def email_valido(cls, v: str) -> str:
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Email invalido")
        return v.strip().lower()

    @model_validator(mode="after")
    def senhas_coincidem(self) -> "RegisterRequest":
        if self.senha != self.confirma_senha:
            raise ValueError("As senhas nao coincidem")
        return self

    @field_validator("senha")
    @classmethod
    def senha_minima(cls, v: str) -> str:
        if len(v) < 6:
            raise ValueError("A senha deve ter pelo menos 6 caracteres")
        return v

    @field_validator("data_nascimento")
    @classmethod
    def idade_minima(cls, v: date) -> date:
        validar_idade_minima(v)
        return v


class AuthUser(BaseModel):
    id: uuid.UUID
    email: str | None = None
    role: Role
    provider: str | None = Field(default=None, description="Como a conta entra: e-mail, GitHub ou Google.")


class LoginResponse(BaseModel):
    access_token: str = Field(description="Token para o cabeçalho `Authorization: Bearer`.")
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = Field(default=None, description="Validade do `access_token`, em segundos.")
    user: AuthUser


class RegisterResponse(BaseModel):
    confirmacao_pendente: bool = Field(
        default=False,
        description="`true` quando a pessoa ainda precisa confirmar o e-mail. Nesse caso, não vem token.",
    )
    mensagem: str | None = Field(default=None, description="Aviso para mostrar à pessoa.")
    access_token: str | None = Field(
        default=None, description="Token para o cabeçalho `Authorization: Bearer`."
    )
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = Field(default=None, description="Validade do `access_token`, em segundos.")
    user: AuthUser | None = None


class OAuthStartResponse(BaseModel):
    url: str = Field(description="Endereço para onde levar a pessoa.")


class OAuthCallbackRequest(BaseModel):
    code: str = Field(description="Código que o login externo devolveu no endereço de retorno.")
    provider: Literal["github", "google"]
    state: str | None = None


class UpdatePasswordRequest(BaseModel):
    senha_atual: str
    nova_senha: str = Field(description="No mínimo 6 caracteres.")

    @field_validator("nova_senha")
    @classmethod
    def senha_minima(cls, v: str) -> str:
        if len(v) < 6:
            raise ValueError("A senha deve ter pelo menos 6 caracteres")
        return v


class ResetPasswordRequest(BaseModel):
    email: str = Field(description="E-mail da conta.", examples=["pessoa@exemplo.com"])

    @field_validator("email")
    @classmethod
    def email_valido(cls, v: str) -> str:
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Email invalido")
        return v.strip().lower()
