from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from ..extensions import db
from ..models import ListaCompraSugerida
from ..services import alertas as svc_alertas
from ..services import estoque as svc_estoque

bp = Blueprint("compras", __name__, url_prefix="/compras")


def _dia() -> date:
    valor = request.args.get("dia")
    if valor:
        try:
            return date.fromisoformat(valor)
        except ValueError:
            pass
    return date.today()


@bp.route("/")
@login_required
def lista():
    dia = _dia()
    if not ListaCompraSugerida.query.filter_by(data_geracao=dia).first():
        svc_alertas.gerar_lista_compras(dia)

    itens = (
        ListaCompraSugerida.query.filter_by(data_geracao=dia)
        .join(ListaCompraSugerida.produto)
        .order_by(ListaCompraSugerida.atendido)
        .all()
    )
    return render_template(
        "compras/lista.html",
        itens=itens,
        dia=dia,
        motivo_pico=svc_estoque.motivo_do_pico(dia),
    )


@bp.route("/gerar", methods=["POST"])
@login_required
def gerar():
    dia = _dia()
    itens = svc_alertas.gerar_lista_compras(dia)
    flash(
        f"Lista pronta: {len(itens)} produto(s) para comprar."
        if itens
        else "Não precisa comprar nada agora.",
        "success",
    )
    return redirect(url_for("compras.lista", dia=dia.isoformat()))


@bp.route("/<int:item_id>/marcar", methods=["POST"])
@login_required
def marcar(item_id: int):
    item = db.get_or_404(ListaCompraSugerida, item_id)
    item.atendido = not item.atendido
    db.session.commit()
    return redirect(url_for("compras.lista", dia=item.data_geracao.isoformat()))
