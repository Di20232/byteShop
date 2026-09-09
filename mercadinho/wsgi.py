"""Entrada para producao: gunicorn wsgi:app"""

from app import criar_app

app = criar_app()
