"""Controle de acesso por papel."""

from functools import wraps

from flask import abort, flash, redirect, url_for
from flask_login import current_user

from .models import PAPEL_ADMIN


def papel_requerido(*papeis):
    """Libera a rota apenas para os papeis informados (admin sempre entra)."""

    def decorador(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                flash("Faça login para continuar.", "warning")
                return redirect(url_for("auth.login"))
            if current_user.papel != PAPEL_ADMIN and current_user.papel not in papeis:
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    return decorador


def admin_requerido(view):
    return papel_requerido(PAPEL_ADMIN)(view)
