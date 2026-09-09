from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import ALERTA_PENDENTE, ALERTA_RESOLVIDO, Alerta
from ..services import alertas as svc_alertas
from ..services.notificador import telegram_configurado

bp = Blueprint("alertas", __name__, url_prefix="/alertas")


@bp.route("/")
@login_required
def listar():
    mostrar_todos = request.args.get("todos") == "1"
    svc_alertas.verificar_alertas()
    return render_template(
        "alertas/listar.html",
        alertas=svc_alertas.alertas_do_usuario(
            current_user, apenas_pendentes=not mostrar_todos
        ),
        mostrar_todos=mostrar_todos,
        telegram_ativo=telegram_configurado(),
    )


@bp.route("/verificar", methods=["POST"])
@login_required
def verificar():
    novos = svc_alertas.verificar_alertas()
    if novos:
        flash(f"{len(novos)} aviso(s) novo(s).", "warning")
    else:
        flash("Nenhum aviso novo. Está tudo em ordem.", "success")
    return redirect(url_for("alertas.listar"))


@bp.route("/<int:alerta_id>/resolver", methods=["POST"])
@login_required
def resolver(alerta_id: int):
    alerta = db.get_or_404(Alerta, alerta_id)

    dono_do_alerta = alerta.destinatario_id == current_user.id
    if not (current_user.eh_admin or dono_do_alerta):
        flash("Esse aviso é de outra pessoa.", "warning")
        return redirect(url_for("alertas.listar"))

    if alerta.status == ALERTA_PENDENTE:
        alerta.status = ALERTA_RESOLVIDO
        alerta.resolvido_em = datetime.utcnow()
        db.session.commit()
        flash("Aviso marcado como resolvido.", "success")
    return redirect(url_for("alertas.listar"))
