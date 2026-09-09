"""Telas de movimentacao: chegou mercadoria, saiu e perdeu."""

from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..decorators import papel_requerido
from ..extensions import db
from ..models import (
    MOTIVOS_PERDA,
    MOTIVOS_PERDA_ROTULO,
    PAPEL_OPERADOR,
    PAPEL_REPOSITOR,
    MovimentoEstoque,
    Produto,
)
from ..services import alertas as svc_alertas
from ..services import estoque as svc_estoque

bp = Blueprint("estoque", __name__, url_prefix="/estoque")


def _quantidade(valor):
    try:
        return Decimal((valor or "").replace(",", "."))
    except (InvalidOperation, AttributeError):
        return None


def _produtos_ativos():
    return Produto.query.filter_by(ativo=True).order_by(Produto.nome).all()


def _produto_do_form():
    produto_id = request.form.get("produto_id")
    if not produto_id or not produto_id.isdigit():
        return None
    return db.session.get(Produto, int(produto_id))


@bp.route("/entrada", methods=["GET", "POST"])
@papel_requerido(PAPEL_OPERADOR)
def entrada():
    if request.method == "POST":
        produto = _produto_do_form()
        quantidade = _quantidade(request.form.get("quantidade"))

        validade = None
        if request.form.get("data_validade"):
            try:
                validade = date.fromisoformat(request.form["data_validade"])
            except ValueError:
                validade = None

        if produto is None:
            flash("Escolha o produto.", "danger")
        elif quantidade is None or quantidade <= 0:
            flash("Diga quantos chegaram.", "danger")
        elif produto.eh_perecivel and validade is None:
            flash("Esse produto tem validade. Informe a data.", "danger")
        else:
            svc_estoque.registrar_entrada(
                produto,
                quantidade,
                usuario=current_user,
                data_validade=validade,
                origem_compra=(request.form.get("origem_compra") or "").strip() or None,
            )
            db.session.commit()
            svc_alertas.verificar_alertas()
            flash(f"Anotado: chegaram {quantidade:g} de {produto.nome}.", "success")
            return redirect(url_for("estoque.entrada"))

    return render_template("estoque/entrada.html", produtos=_produtos_ativos())


@bp.route("/saida", methods=["GET", "POST"])
@papel_requerido(PAPEL_OPERADOR, PAPEL_REPOSITOR)
def saida():
    if request.method == "POST":
        produto = _produto_do_form()
        quantidade = _quantidade(request.form.get("quantidade"))

        if produto is None:
            flash("Escolha o produto.", "danger")
        elif quantidade is None or quantidade <= 0:
            flash("Diga quantos saíram.", "danger")
        else:
            try:
                svc_estoque.registrar_saida(
                    produto,
                    quantidade,
                    usuario=current_user,
                    observacao=(request.form.get("observacao") or "").strip() or None,
                )
            except svc_estoque.EstoqueInsuficienteError as erro:
                db.session.rollback()
                flash(str(erro), "danger")
            else:
                db.session.commit()
                svc_alertas.verificar_alertas()
                flash(f"Anotado: saíram {quantidade:g} de {produto.nome}.", "success")
                return redirect(url_for("estoque.saida"))

    return render_template(
        "estoque/saida.html",
        produtos=_produtos_ativos(),
        saldos=svc_estoque.estoque_por_produto(),
    )


@bp.route("/perda", methods=["GET", "POST"])
@papel_requerido(PAPEL_OPERADOR, PAPEL_REPOSITOR)
def perda():
    if request.method == "POST":
        produto = _produto_do_form()
        quantidade = _quantidade(request.form.get("quantidade"))
        motivo = request.form.get("motivo")

        if produto is None:
            flash("Escolha o produto.", "danger")
        elif quantidade is None or quantidade <= 0:
            flash("Diga quantos se perderam.", "danger")
        elif motivo not in MOTIVOS_PERDA:
            flash("Diga o que aconteceu com o produto.", "danger")
        else:
            try:
                svc_estoque.registrar_perda(
                    produto,
                    quantidade,
                    motivo,
                    usuario=current_user,
                    observacao=(request.form.get("observacao") or "").strip() or None,
                )
            except svc_estoque.EstoqueInsuficienteError as erro:
                db.session.rollback()
                flash(str(erro), "danger")
            else:
                db.session.commit()
                svc_alertas.verificar_alertas()
                flash("Perda registrada. Ela já entra no relatório do mês.", "success")
                return redirect(url_for("estoque.perda"))

    return render_template(
        "estoque/perda.html",
        produtos=_produtos_ativos(),
        saldos=svc_estoque.estoque_por_produto(),
        motivos=MOTIVOS_PERDA,
        motivos_rotulo=MOTIVOS_PERDA_ROTULO,
    )


@bp.route("/movimentos")
@login_required
def movimentos():
    pagina = request.args.get("pagina", 1, type=int)
    consulta = db.select(MovimentoEstoque).order_by(MovimentoEstoque.data_hora.desc())
    paginacao = db.paginate(consulta, page=pagina, per_page=25, error_out=False)
    return render_template("estoque/movimentos.html", paginacao=paginacao)


@bp.route("/validade")
@login_required
def validade():
    return render_template(
        "estoque/validade.html",
        vencendo=svc_estoque.lotes_vencendo(
            current_app.config["DIAS_ALERTA_VALIDADE"]
        ),
        parados=svc_estoque.lotes_sem_giro(current_app.config["DIAS_SEM_GIRO"]),
    )
