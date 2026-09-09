from datetime import date

from flask import Blueprint, render_template, request
from flask_login import login_required

from ..services.relatorios import primeiro_dia_do_mes, relatorio_perdas

bp = Blueprint("relatorios", __name__, url_prefix="/relatorios")


def _periodo() -> tuple[date, date]:
    hoje = date.today()
    inicio, fim = primeiro_dia_do_mes(hoje), hoje
    try:
        if request.args.get("inicio"):
            inicio = date.fromisoformat(request.args["inicio"])
        if request.args.get("fim"):
            fim = date.fromisoformat(request.args["fim"])
    except ValueError:
        pass
    if inicio > fim:
        inicio, fim = fim, inicio
    return inicio, fim


@bp.route("/perdas")
@login_required
def perdas():
    inicio, fim = _periodo()
    return render_template("relatorios/perdas.html", perdas=relatorio_perdas(inicio, fim))
