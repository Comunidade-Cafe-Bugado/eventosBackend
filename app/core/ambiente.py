import re

from app.core.config import CHAVE_LOCAL, Settings


class ConfiguracaoInvalidaError(RuntimeError):
    """A API foi ligada em preview ou producao com configuracao de desenvolvimento."""


def endereco_local(url: str) -> bool:
    # Sem urlsplit: uma senha com "#" ou "[" no endereco do banco o confunde.
    destino = url.split("://", 1)[-1].rsplit("@", 1)[-1]
    host = re.split(r"[:/?#]", destino, maxsplit=1)[0].lower()
    return host in {"localhost", "127.0.0.1", "0.0.0.0"} or host.endswith(".localhost")


def variaveis_invalidas(config: Settings) -> list[str]:
    """Nomes das variaveis vazias ou ainda com valor local. Em development, qualquer valor serve."""
    if config.ENVIRONMENT == "development":
        return []

    invalidas = [
        nome
        for nome in ("DATABASE_URL", "SUPABASE_URL")
        if not (valor := getattr(config, nome).strip()) or endereco_local(valor)
    ]
    if config.SUPABASE_SERVICE_ROLE_KEY.strip() in ("", CHAVE_LOCAL):
        invalidas.append("SUPABASE_SERVICE_ROLE_KEY")

    if config.ENVIRONMENT == "production":
        if any(endereco_local(origem) for origem in config.cors_origins_list):
            invalidas.append("CORS_ORIGINS")
        if endereco_local(config.OAUTH_REDIRECT_URL):
            invalidas.append("OAUTH_REDIRECT_URL")
    return invalidas


def exige_configuracao_do_ambiente(config: Settings) -> None:
    """Impede a API de subir em preview ou producao com configuracao local.

    A mensagem mostra so os nomes: os valores podem ser secretos.
    """
    if invalidas := variaveis_invalidas(config):
        raise ConfiguracaoInvalidaError(
            f"A API nao sobe em {config.ENVIRONMENT}: variaveis vazias ou com valor local: "
            f"{', '.join(invalidas)}. Corrija na Vercel, em Settings > Environment Variables, "
            "e faca o redeploy."
        )
