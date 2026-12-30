from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Chave publica do ambiente local (docker/local/chaves.env). Nao abre nada fora do computador, e a API
# nao sobe com ela em preview nem em producao (app/core/ambiente.py).
CHAVE_LOCAL = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJpc3MiOiJhbWJpZW50ZS1sb2NhbCIsInJvbGUiOiJzZXJ2aWNlX3JvbGUiLCJpYXQiOjE3NjcyMjU2MDAsImV4cCI6MjA4Mjc1ODQwMH0."
    "gIIvk6PAEJBrEg9W3mYUdielePsNsVa0qQpmnQEgLL4"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Os padroes de Supabase e Database sao do ambiente local (docker-compose.yml): sem .env, a API
    # fala so com o proprio computador. 127.0.0.1, e nao localhost, que no Windows pode virar IPv6.
    SUPABASE_URL: str = "http://127.0.0.1:55421"
    SUPABASE_SERVICE_ROLE_KEY: str = CHAVE_LOCAL
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_STORAGE_BUCKET: str = "imagens"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@127.0.0.1:55422/postgres"

    @field_validator("DATABASE_URL", mode="after")
    @classmethod
    def _aceita_endereco_do_supabase(cls, value: str) -> str:
        """O Supabase entrega postgresql://, mas a API usa o driver asyncpg."""
        value = value.strip()
        for prefixo in ("postgresql://", "postgres://"):
            if value.startswith(prefixo):
                return "postgresql+asyncpg://" + value.removeprefix(prefixo)
        return value

    # GitHub
    GITHUB_TOKEN: str = ""
    GITHUB_REPO: str = "Comunidade-Cafe-Bugado/eventos"
    GITHUB_REPO_BACKEND: str = "Comunidade-Cafe-Bugado/eventosBackend"

    # Observability
    @field_validator("LOG_LEVEL", mode="before")
    @classmethod
    def _normaliza_log_level(cls, value: object) -> object:
        return (value.strip().upper() or None) if isinstance(value, str) else value

    @field_validator("LOG_FORMAT", mode="before")
    @classmethod
    def _normaliza_log_format(cls, value: object) -> object:
        return (value.strip().lower() or "auto") if isinstance(value, str) else value

    @field_validator("ENVIRONMENT", mode="before")
    @classmethod
    def _normaliza_environment(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    SENTRY_DSN: str = ""
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""
    OTEL_EXPORTER_OTLP_HEADERS: str = ""
    SERVICE_NAME: str = "backend-eventos"
    ENVIRONMENT: Literal["development", "preview", "production"] = Field(
        default="development",
        validation_alias=AliasChoices("ENVIRONMENT", "VERCEL_ENV"),
    )
    # Preenchido pela Vercel. Fica vazio localmente e em deploy feito fora do Git.
    COMMIT_SHA: str = Field(
        default="",
        validation_alias=AliasChoices("COMMIT_SHA", "VERCEL_GIT_COMMIT_SHA"),
    )
    # Vazio: DEBUG em development e INFO nos demais ambientes.
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] | None = None
    # auto: texto legivel em development e JSON nos demais ambientes.
    LOG_FORMAT: Literal["auto", "json", "console"] = "auto"
    # Mostra o SQL, com os parametros. So tem efeito em development.
    LOG_SQL: bool = False

    # OAuth
    OAUTH_REDIRECT_URL: str = ""

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:4200"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def cors_origin_regex(self) -> str | None:
        """Previews do painel, que ganham um endereco novo a cada deploy. Nunca vale em producao."""
        if self.ENVIRONMENT != "preview":
            return None
        return r"https://eventos-painel-admin-angular-[a-z0-9-]+-cafe-bugados-projects\.vercel\.app"

    @property
    def log_level(self) -> str:
        return self.LOG_LEVEL or ("DEBUG" if self.ENVIRONMENT == "development" else "INFO")

    @property
    def log_em_console(self) -> bool:
        if self.LOG_FORMAT == "auto":
            return self.ENVIRONMENT == "development"
        return self.LOG_FORMAT == "console"

    @property
    def app_version(self) -> str:
        """Versao exibida no /docs: o commit publicado, ou "dev" quando nao ha commit."""
        return self.COMMIT_SHA[:7] or "dev"

    @property
    def supabase_jwks_url(self) -> str:
        return f"{self.SUPABASE_URL}/auth/v1/.well-known/jwks.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
