from decimal import Decimal, InvalidOperation

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from ..decorators import papel_requerido
from ..extensions import db
from ..models import (
    CATEGORIA_PERECIVEL,
    CATEGORIAS,
    PAPEL_OPERADOR,
    Produto,
    Usuario,
)
from ..services import estoque as svc_estoque

bp = Blueprint("produtos", __name__, url_prefix="/produtos")


def _decimal(valor, padrao="0"):
    try:
        return Decimal((valor or padrao).replace(",", "."))
    except (InvalidOperation, AttributeError):
        return Decimal(padrao)


def _decimal_opcional(valor):
    if valor is None or not str(valor).strip():
        return None
    return _decimal(valor)


def _preencher(produto: Produto, form) -> list[str]:
    """Le o formulario e devolve a lista de erros encontrados."""
    erros = []

    produto.nome = (form.get("nome") or "").strip()
    if not produto.nome:
        erros.append("Escreva o nome do produto.")

    produto.categoria = form.get("categoria") or CATEGORIA_PERECIVEL
    if produto.categoria not in CATEGORIAS:
        erros.append("Escolha se o produto estraga rápido ou não.")

    produto.unidade_medida = (form.get("unidade_medida") or "un").strip() or "un"
    produto.limite_minimo = _decimal(form.get("limite_minimo"))
    if produto.limite_minimo < 0:
        erros.append("O mínimo não pode ser negativo.")

    produto.limite_minimo_fim_de_semana = _decimal_opcional(
        form.get("limite_minimo_fim_de_semana")
    )
    produto.essencial_fim_de_semana = form.get("essencial_fim_de_semana") == "on"

    dias = form.get("dias_alerta_validade")
    produto.dias_alerta_validade = int(dias) if dias and dias.isdigit() else None

    produto.preco_custo = _decimal(form.get("preco_custo"))
    produto.preco_venda = _decimal(form.get("preco_venda"))

    responsavel = form.get("responsavel_padrao_id")
    produto.responsavel_padrao_id = int(responsavel) if responsavel else None

    produto.ativo = form.get("ativo", "on") == "on"
    return erros


@bp.route("/")
@login_required
def listar():
    busca = (request.args.get("busca") or "").strip()
    consulta = Produto.query
    if busca:
        consulta = consulta.filter(Produto.nome.ilike(f"%{busca}%"))

    produtos = consulta.order_by(Produto.nome).all()
    saldos = svc_estoque.estoque_por_produto()
    return render_template(
        "produtos/listar.html", produtos=produtos, saldos=saldos, busca=busca
    )


@bp.route("/novo", methods=["GET", "POST"])
@papel_requerido(PAPEL_OPERADOR)
def novo():
    produto = Produto()
    if request.method == "POST":
        erros = _preencher(produto, request.form)
        if erros:
            for erro in erros:
                flash(erro, "danger")
        else:
            db.session.add(produto)
            db.session.commit()
            flash(f"Produto {produto.nome} cadastrado.", "success")
            return redirect(url_for("produtos.listar"))

    return render_template(
        "produtos/form.html", produto=produto, usuarios=_usuarios(), novo=True
    )


@bp.route("/<int:produto_id>/editar", methods=["GET", "POST"])
@papel_requerido(PAPEL_OPERADOR)
def editar(produto_id: int):
    produto = db.get_or_404(Produto, produto_id)
    if request.method == "POST":
        erros = _preencher(produto, request.form)
        if erros:
            for erro in erros:
                flash(erro, "danger")
        else:
            db.session.commit()
            flash("Produto atualizado.", "success")
            return redirect(url_for("produtos.listar"))

    return render_template(
        "produtos/form.html", produto=produto, usuarios=_usuarios(), novo=False
    )


def _usuarios():
    return Usuario.query.filter_by(ativo=True).order_by(Usuario.nome).all()
