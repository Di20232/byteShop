"""Regras de estoque: FIFO, saldo, semaforo e sugestao de compra."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import (
    CATEGORIA_PERECIVEL,
    SITUACAO_ATENCAO,
    SITUACAO_CRITICO,
    SITUACAO_OK,
)
from app.services import estoque as svc_estoque
from tests.conftest import SEGUNDA, SEXTA, criar_produto


def test_entrada_soma_no_saldo(app):
    arroz = criar_produto("Arroz", limite_minimo=10)
    svc_estoque.registrar_entrada(arroz, 20)
    svc_estoque.registrar_entrada(arroz, 5)
    db.session.commit()
    assert svc_estoque.estoque_atual(arroz) == Decimal("25")


def test_saida_consome_primeiro_o_lote_que_vence_antes(app):
    """FIFO por validade: evita que o mais velho estrague na prateleira."""
    leite = criar_produto("Leite", categoria=CATEGORIA_PERECIVEL, limite_minimo=5)
    hoje = date.today()
    tardio = svc_estoque.registrar_entrada(leite, 10, data_validade=hoje + timedelta(days=10))
    cedo = svc_estoque.registrar_entrada(leite, 6, data_validade=hoje + timedelta(days=2))
    db.session.commit()

    svc_estoque.registrar_saida(leite, 8)
    db.session.commit()

    assert cedo.quantidade == Decimal("0")   # o que vencia antes saiu inteiro
    assert tardio.quantidade == Decimal("8")
    assert svc_estoque.estoque_atual(leite) == Decimal("8")


def test_nao_deixa_baixar_mais_do_que_existe(app):
    arroz = criar_produto("Arroz", limite_minimo=1)
    svc_estoque.registrar_entrada(arroz, 3)
    db.session.commit()

    with pytest.raises(svc_estoque.EstoqueInsuficienteError) as erro:
        svc_estoque.registrar_saida(arroz, 5)

    assert "Só tem 3" in str(erro.value)
    assert svc_estoque.estoque_atual(arroz) == Decimal("3")


def test_entrada_com_quantidade_invalida_e_recusada(app):
    arroz = criar_produto("Arroz", limite_minimo=1)
    with pytest.raises(ValueError):
        svc_estoque.registrar_entrada(arroz, 0)


def test_semaforo_muda_conforme_o_saldo(app):
    arroz = criar_produto("Arroz", limite_minimo=10)
    assert svc_estoque.situacao(arroz, Decimal("10"), SEGUNDA) == SITUACAO_CRITICO
    assert svc_estoque.situacao(arroz, Decimal("14"), SEGUNDA) == SITUACAO_ATENCAO
    assert svc_estoque.situacao(arroz, Decimal("30"), SEGUNDA) == SITUACAO_OK


def test_produto_sem_limite_de_pico_usa_sempre_o_limite_normal(app):
    arroz = criar_produto("Arroz", limite_minimo=10)
    assert svc_estoque.limite_vigente(arroz, SEGUNDA) == Decimal("10")
    assert svc_estoque.limite_vigente(arroz, SEXTA) == Decimal("10")


def test_quantidade_sugerida_repoe_ate_o_dobro_do_limite(app):
    carvao = criar_produto(
        "Carvao", limite_minimo=5, limite_minimo_fim_de_semana=20
    )
    assert svc_estoque.quantidade_sugerida(carvao, Decimal("2"), SEGUNDA) == Decimal("8")
    assert svc_estoque.quantidade_sugerida(carvao, Decimal("2"), SEXTA) == Decimal("38")


def test_lote_de_produto_que_nao_estraga_ignora_validade(app):
    arroz = criar_produto("Arroz", limite_minimo=1)
    lote = svc_estoque.registrar_entrada(
        arroz, 10, data_validade=date.today() + timedelta(days=1)
    )
    db.session.commit()
    assert lote.data_validade is None


def test_lote_vencido_aparece_com_dias_negativos(app):
    leite = criar_produto("Leite", categoria=CATEGORIA_PERECIVEL, limite_minimo=1)
    svc_estoque.registrar_entrada(leite, 4, data_validade=date.today() - timedelta(days=1))
    db.session.commit()

    vencendo = svc_estoque.lotes_vencendo(3)
    assert len(vencendo) == 1
    assert vencendo[0][1] == -1


def test_janela_de_validade_do_produto_vence_a_do_sistema(app):
    leite = criar_produto(
        "Leite", categoria=CATEGORIA_PERECIVEL, limite_minimo=1, dias_alerta_validade=10
    )
    svc_estoque.registrar_entrada(leite, 4, data_validade=date.today() + timedelta(days=7))
    db.session.commit()

    assert len(svc_estoque.lotes_vencendo(3)) == 1  # padrao 3, mas o produto pede 10
