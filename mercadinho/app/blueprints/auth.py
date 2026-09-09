from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..models import Usuario

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("painel.inicio"))

    if request.method == "POST":
        login_informado = (request.form.get("login") or "").strip().lower()
        senha = request.form.get("senha") or ""
        usuario = Usuario.query.filter_by(login=login_informado).first()

        if usuario is None or not usuario.conferir_senha(senha):
            flash("Usuário ou senha errados. Tente de novo.", "danger")
        elif not usuario.ativo:
            flash("Esse usuário está desativado. Fale com o dono.", "warning")
        else:
            login_user(usuario)
            return redirect(url_for("painel.inicio"))

    return render_template("auth/login.html")


@bp.route("/sair")
@login_required
def sair():
    logout_user()
    flash("Você saiu do sistema.", "info")
    return redirect(url_for("auth.login"))
