"""Cadastro de usuarios e datas especiais - so o dono mexe."""

from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..decorators import admin_requerido
from ..extensions import db
from ..models import PAPEIS, PAPEIS_ROTULO, DataEspecial, Usuario

bp = Blueprint("usuarios", __name__, url_prefix="/usuarios")


@bp.route("/")
@admin_requerido
def listar():
    return render_template(
        "usuarios/listar.html",
        usuarios=Usuario.query.order_by(Usuario.nome).all(),
        papeis_rotulo=PAPEIS_ROTULO,
    )


@bp.route("/novo", methods=["GET", "POST"])
@bp.route("/<int:usuario_id>/editar", methods=["GET", "POST"])
@admin_requerido
def editar(usuario_id: int | None = None):
    usuario = db.get_or_404(Usuario, usuario_id) if usuario_id else Usuario()

    if request.method == "POST":
        usuario.nome = (request.form.get("nome") or "").strip()
        login_informado = (request.form.get("login") or "").strip().lower()
        senha = request.form.get("senha") or ""
        papel = request.form.get("papel")

        erros = []
        if not usuario.nome:
            erros.append("Escreva o nome.")
        if not login_informado:
            erros.append("Escreva o usuário de acesso.")
        else:
            existente = Usuario.query.filter_by(login=login_informado).first()
            if existente is not None and existente.id != usuario.id:
                erros.append("Já existe alguém com esse usuário.")
        if papel not in PAPEIS:
            erros.append("Escolha o que a pessoa faz na loja.")
        if usuario.id is None and len(senha) < 4:
            erros.append("A senha precisa ter pelo menos 4 letras/números.")

        if erros:
            for erro in erros:
                flash(erro, "danger")
        else:
            usuario.login = login_informado
            usuario.papel = papel
            usuario.contato_telegram = (
                request.form.get("contato_telegram") or ""
            ).strip() or None
            usuario.ativo = request.form.get("ativo", "on") == "on"
            if senha:
                usuario.definir_senha(senha)
            db.session.add(usuario)
            db.session.commit()
            flash("Usuário salvo.", "success")
            return redirect(url_for("usuarios.listar"))

    return render_template(
        "usuarios/form.html", usuario=usuario, papeis=PAPEIS, papeis_rotulo=PAPEIS_ROTULO
    )


@bp.route("/datas-especiais", methods=["GET", "POST"])
@admin_requerido
def datas_especiais():
    if request.method == "POST":
        descricao = (request.form.get("descricao") or "").strip()
        try:
            dia = date.fromisoformat(request.form.get("data") or "")
        except ValueError:
            dia = None

        if dia is None:
            flash("Escolha a data.", "danger")
        elif not descricao:
            flash("Escreva o nome da data (ex: Dia das Mães).", "danger")
        elif DataEspecial.query.filter_by(data=dia).first():
            flash("Essa data já está cadastrada.", "warning")
        else:
            db.session.add(DataEspecial(data=dia, descricao=descricao))
            db.session.commit()
            flash("Data cadastrada. O sistema já considera a véspera.", "success")
        return redirect(url_for("usuarios.datas_especiais"))

    return render_template(
        "usuarios/datas_especiais.html",
        datas=DataEspecial.query.order_by(DataEspecial.data).all(),
    )


@bp.route("/datas-especiais/<int:data_id>/remover", methods=["POST"])
@admin_requerido
def remover_data(data_id: int):
    data_especial = db.get_or_404(DataEspecial, data_id)
    db.session.delete(data_especial)
    db.session.commit()
    flash("Data removida.", "info")
    return redirect(url_for("usuarios.datas_especiais"))
