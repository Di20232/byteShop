from datetime import date, timedelta

import pytest

from app import criar_app
from app.config import TestConfig
from app.extensions import db as _db
from app.models import (
    CATEGORIA_NAO_PERECIVEL,
    CATEGORIA_PERECIVEL,
    PAPEL_ADMIN,
    PAPEL_OPERADOR,
    PAPEL_REPOSITOR,
    Produto,
    Usuario,
)


@pytest.fixture
def app():
    aplicacao = criar_app(TestConfig)
    with aplicacao.app_context():
        _db.drop_all()
        _db.create_all()
        yield aplicacao
        _db.session.remove()
        _db.drop_all()


@pytest.fixture
def db(app):
    return _db


@pytest.fixture
def cliente(app):
    return app.test_client()


def criar_usuario(nome, login, papel, senha="senha123", telegram=None):
    usuario = Usuario(nome=nome, login=login, papel=papel, contato_telegram=telegram)
    usuario.definir_senha(senha)
    _db.session.add(usuario)
    _db.session.flush()
    return usuario


@pytest.fixture
def dono(db):
    return criar_usuario("Seu Joao", "joao", PAPEL_ADMIN)


@pytest.fixture
def sobrinho(db):
    """Responsavel pelas bebidas."""
    return criar_usuario("Lucas", "lucas", PAPEL_OPERADOR, telegram="111")


@pytest.fixture
def repositor(db):
    """Responsavel pelo acougue."""
    return criar_usuario("Carlos", "carlos", PAPEL_REPOSITOR, telegram="222")


def criar_produto(nome, **kwargs):
    dados = {
        "categoria": CATEGORIA_NAO_PERECIVEL,
        "unidade_medida": "un",
        "limite_minimo": 1,
        "preco_custo": 10,
        "preco_venda": 15,
    }
    dados.update(kwargs)
    produto = Produto(nome=nome, **dados)
    _db.session.add(produto)
    _db.session.flush()
    return produto


@pytest.fixture
def contrafile(db, repositor):
    """2 kg na segunda e tranquilo; na sexta e critico."""
    return criar_produto(
        "Contrafile",
        categoria=CATEGORIA_PERECIVEL,
        unidade_medida="kg",
        limite_minimo=1,
        limite_minimo_fim_de_semana=8,
        essencial_fim_de_semana=True,
        preco_custo=32,
        responsavel_padrao=repositor,
    )


@pytest.fixture
def cerveja(db, sobrinho):
    return criar_produto(
        "Cerveja lata 350ml",
        limite_minimo=48,
        limite_minimo_fim_de_semana=144,
        essencial_fim_de_semana=True,
        preco_custo=3,
        responsavel_padrao=sobrinho,
    )


def entrar(cliente, login, senha="senha123"):
    return cliente.post(
        "/login", data={"login": login, "senha": senha}, follow_redirects=True
    )


# Datas fixas usadas nos testes (2026-09-07 e uma segunda-feira).
SEGUNDA = date(2026, 9, 7)
SEXTA = date(2026, 9, 11)


def dias_atras(dias: int) -> date:
    return date.today() - timedelta(days=dias)
