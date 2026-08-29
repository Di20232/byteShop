"""Configuracoes da aplicacao.

O banco padrao e PostgreSQL. Em desenvolvimento basta ter o Postgres local
rodando e a variavel DATABASE_URL apontando para ele (veja .env.example).
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _normalizar_url(url: str) -> str:
    """Aceita a URL no formato 'postgres://' usado por varias hospedagens."""
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "troque-esta-chave-em-producao")

    SQLALCHEMY_DATABASE_URI = _normalizar_url(
        os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://mercadinho:mercadinho@localhost:5432/mercadinho",
        )
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Alertas
    DIAS_ALERTA_VALIDADE = int(os.getenv("DIAS_ALERTA_VALIDADE", "3"))
    DIAS_SEM_GIRO = int(os.getenv("DIAS_SEM_GIRO", "2"))

    # Telegram (canal principal de alerta; sem token o sistema usa so o alerta interno)
    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_TIMEOUT = float(os.getenv("TELEGRAM_TIMEOUT", "5"))


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = _normalizar_url(
        os.getenv(
            "TEST_DATABASE_URL",
            "postgresql+psycopg://mercadinho:mercadinho@localhost:5432/mercadinho_test",
        )
    )
