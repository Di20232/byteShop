"""Fabrica da aplicacao Flask do Mercadinho do Seu Joao."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from flask import Flask, render_template

from .config import Config
from .extensions import csrf, db, login_manager, migrate
from .models import SITUACAO_COR, SITUACAO_ROTULO


def formatar_quantidade(valor) -> str:
    """2.000 -> '2'; 1.500 -> '1,5'."""
    if valor is None:
        return "0"
    numero = Decimal(str(valor)).normalize()
    texto = f"{numero:f}"
    if "." in texto:
        texto = texto.rstrip("0").rstrip(".")
    return texto.replace(".", ",") or "0"


def formatar_reais(valor) -> str:
    numero = Decimal(str(valor or 0)).quantize(Decimal("0.01"))
    inteiro, centavos = f"{numero:.2f}".split(".")
    milhar = f"{int(inteiro):,}".replace(",", ".")
    return f"R$ {milhar},{centavos}"


def formatar_data(valor) -> str:
    return valor.strftime("%d/%m/%Y") if valor else "-"


def formatar_data_hora(valor) -> str:
    return valor.strftime("%d/%m/%Y %H:%M") if valor else "-"


def criar_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    login_manager.init_app(app)

    from .blueprints.alertas import bp as alertas_bp
    from .blueprints.auth import bp as auth_bp
    from .blueprints.compras import bp as compras_bp
    from .blueprints.estoque import bp as estoque_bp
    from .blueprints.painel import bp as painel_bp
    from .blueprints.produtos import bp as produtos_bp
    from .blueprints.relatorios import bp as relatorios_bp
    from .blueprints.usuarios import bp as usuarios_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(painel_bp)
    app.register_blueprint(produtos_bp)
    app.register_blueprint(estoque_bp)
    app.register_blueprint(alertas_bp)
    app.register_blueprint(compras_bp)
    app.register_blueprint(relatorios_bp)
    app.register_blueprint(usuarios_bp)

    app.jinja_env.filters["qtd"] = formatar_quantidade
    app.jinja_env.filters["reais"] = formatar_reais
    app.jinja_env.filters["data"] = formatar_data
    app.jinja_env.filters["data_hora"] = formatar_data_hora

    @app.context_processor
    def injetar_globais():
        return {
            "SITUACAO_ROTULO": SITUACAO_ROTULO,
            "SITUACAO_COR": SITUACAO_COR,
            "hoje": date.today(),
        }

    @app.errorhandler(403)
    def sem_permissao(_erro):
        return render_template("erros/403.html"), 403

    @app.errorhandler(404)
    def nao_encontrado(_erro):
        return render_template("erros/404.html"), 404

    @app.shell_context_processor
    def contexto_shell():
        from . import models

        return {"db": db, "models": models}

    return app
