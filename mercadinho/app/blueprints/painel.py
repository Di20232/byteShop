from datetime import date

from flask import Blueprint, current_app, render_template, request
from flask_login import current_user, login_required

from ..services import alertas as svc_alertas
from ..services import estoque as svc_estoque
from ..services.relatorios import primeiro_dia_do_mes, relatorio_perdas, visao_do_estoque

bp = Blueprint("painel", __name__)


def dia_simulado() -> date:
    """Permite simular outra data (?dia=2026-09-04) na demonstracao da sexta."""
    valor = request.args.get("dia")
    if valor:
        try:
            return date.fromisoformat(valor)
        except ValueError:
            pass
    return date.today()


@bp.route("/")
@login_required
def inicio():
    dia = dia_simulado()
    return render_template(
        "painel/inicio.html",
        visao=visao_do_estoque(dia),
        alertas=svc_alertas.alertas_do_usuario(current_user)[:5],
    )


@bp.route("/resumo")
@login_required
def resumo():
    """Painel consolidado da demonstracao final (Modulo 4)."""
    dia = dia_simulado()
    svc_alertas.verificar_alertas(dia)
    return render_template(
        "painel/resumo.html",
        visao=visao_do_estoque(dia),
        vencendo=svc_estoque.lotes_vencendo(
            current_app.config["DIAS_ALERTA_VALIDADE"], dia
        ),
        parados=svc_estoque.lotes_sem_giro(current_app.config["DIAS_SEM_GIRO"], dia),
        lista=svc_alertas.gerar_lista_compras(dia),
        alertas=svc_alertas.alertas_do_usuario(current_user),
        perdas=relatorio_perdas(primeiro_dia_do_mes(dia), dia),
    )
