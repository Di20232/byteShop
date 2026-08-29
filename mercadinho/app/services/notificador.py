"""Envio de alertas pelo Telegram, com fallback para o alerta interno.

O bot e o canal principal combinado com o cliente. Se o token nao estiver
configurado, ou se o Telegram falhar, o alerta continua valendo dentro do
sistema - nunca deixamos a operacao quebrar por causa da notificacao.
"""

from __future__ import annotations

import logging

import requests
from flask import current_app

logger = logging.getLogger(__name__)

API_TELEGRAM = "https://api.telegram.org/bot{token}/sendMessage"


def telegram_configurado() -> bool:
    return bool(current_app.config.get("TELEGRAM_BOT_TOKEN"))


def enviar_telegram(chat_id: str, mensagem: str) -> bool:
    """Retorna True se a mensagem saiu. Nunca levanta excecao."""
    token = current_app.config.get("TELEGRAM_BOT_TOKEN")
    if not token or not chat_id:
        return False
    try:
        resposta = requests.post(
            API_TELEGRAM.format(token=token),
            json={"chat_id": chat_id, "text": mensagem},
            timeout=current_app.config.get("TELEGRAM_TIMEOUT", 5),
        )
        resposta.raise_for_status()
        return True
    except requests.RequestException as erro:
        logger.warning("Nao consegui enviar alerta pelo Telegram: %s", erro)
        return False


def notificar(alerta) -> bool:
    """Manda o alerta para o responsavel - e so para ele."""
    destinatario = alerta.destinatario
    if destinatario is None or not destinatario.contato_telegram:
        return False
    return enviar_telegram(destinatario.contato_telegram, alerta.mensagem)
