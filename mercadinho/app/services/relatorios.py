"""Relatorios: o sistema faz a conta, o usuario so le o numero."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import func

from ..extensions import db
from ..models import (
    MOTIVOS_PERDA_ROTULO,
    SITUACAO_ATENCAO,
    SITUACAO_CRITICO,
    SITUACAO_OK,
    TIPO_PERDA,
    MovimentoEstoque,
    Produto,
)
from . import estoque as svc_estoque


def primeiro_dia_do_mes(dia: date | None = None) -> date:
    dia = dia or date.today()
    return dia.replace(day=1)


def relatorio_perdas(inicio: date, fim: date) -> dict:
    """Perdas do periodo somadas em unidades e em reais, por motivo e produto."""
    filtro = (
        MovimentoEstoque.tipo == TIPO_PERDA,
        func.date(MovimentoEstoque.data_hora) >= inicio,
        func.date(MovimentoEstoque.data_hora) <= fim,
    )

    total_valor, total_qtd = (
        db.session.query(
            func.coalesce(func.sum(MovimentoEstoque.valor_custo), 0),
            func.coalesce(func.sum(MovimentoEstoque.quantidade), 0),
        )
        .filter(*filtro)
        .one()
    )

    por_motivo = [
        {
            "motivo": motivo,
            "rotulo": MOTIVOS_PERDA_ROTULO.get(motivo, motivo or "Nao informado"),
            "quantidade": Decimal(quantidade),
            "valor": Decimal(valor),
        }
        for motivo, quantidade, valor in db.session.query(
            MovimentoEstoque.motivo,
            func.coalesce(func.sum(MovimentoEstoque.quantidade), 0),
            func.coalesce(func.sum(MovimentoEstoque.valor_custo), 0),
        )
        .filter(*filtro)
        .group_by(MovimentoEstoque.motivo)
        .all()
    ]

    por_produto = [
        {
            "produto": nome,
            "unidade": unidade,
            "quantidade": Decimal(quantidade),
            "valor": Decimal(valor),
        }
        for nome, unidade, quantidade, valor in db.session.query(
            Produto.nome,
            Produto.unidade_medida,
            func.coalesce(func.sum(MovimentoEstoque.quantidade), 0),
            func.coalesce(func.sum(MovimentoEstoque.valor_custo), 0),
        )
        .join(Produto, Produto.id == MovimentoEstoque.produto_id)
        .filter(*filtro)
        .group_by(Produto.id, Produto.nome, Produto.unidade_medida)
        .order_by(func.sum(MovimentoEstoque.valor_custo).desc())
        .all()
    ]

    return {
        "inicio": inicio,
        "fim": fim,
        "total_valor": Decimal(total_valor),
        "total_quantidade": Decimal(total_qtd),
        "por_motivo": sorted(por_motivo, key=lambda i: i["valor"], reverse=True),
        "por_produto": por_produto,
    }


def visao_do_estoque(dia: date | None = None) -> dict:
    """Linhas do semaforo + contagem por situacao, prontas para a tela.

    A visao de estoque e a mesma para todo mundo: quem passa pela gondola
    precisa enxergar a loja inteira. O que filtramos por papel sao os alertas.
    """
    dia = dia or date.today()
    saldos = svc_estoque.estoque_por_produto()

    linhas = []
    contagem = {SITUACAO_CRITICO: 0, SITUACAO_ATENCAO: 0, SITUACAO_OK: 0}

    for produto in Produto.query.filter_by(ativo=True).order_by(Produto.nome).all():
        saldo = saldos.get(produto.id, Decimal("0"))
        estado = svc_estoque.situacao(produto, saldo, dia)
        contagem[estado] += 1
        linhas.append(
            {
                "produto": produto,
                "saldo": saldo,
                "limite": svc_estoque.limite_vigente(produto, dia),
                "situacao": estado,
            }
        )

    ordem = {SITUACAO_CRITICO: 0, SITUACAO_ATENCAO: 1, SITUACAO_OK: 2}
    linhas.sort(key=lambda linha: (ordem[linha["situacao"]], linha["produto"].nome))

    return {
        "dia": dia,
        "linhas": linhas,
        "contagem": contagem,
        "dia_de_pico": svc_estoque.eh_dia_de_pico(dia),
        "motivo_pico": svc_estoque.motivo_do_pico(dia),
    }
