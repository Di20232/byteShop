"""Regras de negocio do estoque: saldo, semaforo e movimentacoes.

Tudo que envolve "quanto tem" e "quanto deveria ter" mora aqui, para que as
telas nao precisem fazer conta e o usuario muito menos.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func

from ..extensions import db
from ..models import (
    CATEGORIA_PERECIVEL,
    SITUACAO_ATENCAO,
    SITUACAO_CRITICO,
    SITUACAO_OK,
    TIPO_ENTRADA,
    TIPO_PERDA,
    TIPO_SAIDA,
    DataEspecial,
    LoteEstoque,
    MovimentoEstoque,
    Produto,
)

# Acima do limite, mas ate 50% acima dele, o produto ja entra em "ta baixando".
MARGEM_ATENCAO = Decimal("1.5")


class EstoqueInsuficienteError(Exception):
    """Tentativa de baixar mais do que existe no estoque."""

    def __init__(self, produto: Produto, disponivel: Decimal, pedido: Decimal):
        self.produto = produto
        self.disponivel = disponivel
        self.pedido = pedido
        super().__init__(
            f"Só tem {disponivel:g} {produto.unidade_medida} de {produto.nome} "
            f"(você pediu {pedido:g})."
        )


def _dec(valor) -> Decimal:
    return valor if isinstance(valor, Decimal) else Decimal(str(valor or 0))


# --- Dia de pico e limite vigente -------------------------------------------


def eh_dia_de_pico(dia: date | None = None) -> bool:
    """Sexta, sabado, feriado ou vespera de feriado: a loja vende muito mais.

    Nesses dias o produto passa a usar `limite_minimo_fim_de_semana`, que e o
    que faz 2 unidades de contrafile serem criticas na sexta e tranquilas na
    segunda.
    """
    dia = dia or date.today()
    if dia.weekday() in (4, 5):  # sexta e sabado
        return True
    return (
        db.session.query(DataEspecial.id)
        .filter(DataEspecial.data.in_([dia, dia + timedelta(days=1)]))
        .first()
        is not None
    )


def motivo_do_pico(dia: date | None = None) -> str | None:
    """Explica em linguagem simples por que hoje o limite esta mais alto."""
    dia = dia or date.today()
    if dia.weekday() == 4:
        return "Hoje é sexta-feira, o movimento aumenta"
    if dia.weekday() == 5:
        return "Hoje é sábado, o movimento aumenta"
    hoje_especial = DataEspecial.query.filter_by(data=dia).first()
    if hoje_especial:
        return f"Hoje é {hoje_especial.descricao}"
    vespera = DataEspecial.query.filter_by(data=dia + timedelta(days=1)).first()
    if vespera:
        return f"Amanhã é {vespera.descricao}, hoje é véspera"
    return None


def limite_vigente(produto: Produto, dia: date | None = None) -> Decimal:
    """Limite minimo que vale para o produto no dia informado."""
    limite_pico = produto.limite_minimo_fim_de_semana
    if limite_pico is not None and eh_dia_de_pico(dia):
        return _dec(limite_pico)
    return _dec(produto.limite_minimo)


# --- Saldo e semaforo -------------------------------------------------------


def estoque_atual(produto: Produto) -> Decimal:
    """Soma o saldo de todos os lotes do produto."""
    total = (
        db.session.query(func.coalesce(func.sum(LoteEstoque.quantidade), 0))
        .filter(LoteEstoque.produto_id == produto.id)
        .scalar()
    )
    return _dec(total)


def estoque_por_produto() -> dict[int, Decimal]:
    """Saldo de todos os produtos de uma vez (evita consulta por linha)."""
    linhas = (
        db.session.query(
            LoteEstoque.produto_id, func.coalesce(func.sum(LoteEstoque.quantidade), 0)
        )
        .group_by(LoteEstoque.produto_id)
        .all()
    )
    return {produto_id: _dec(total) for produto_id, total in linhas}


def situacao(produto: Produto, saldo: Decimal, dia: date | None = None) -> str:
    """Semaforo do produto: ok / atencao / critico."""
    limite = limite_vigente(produto, dia)
    if limite <= 0:
        return SITUACAO_OK if saldo > 0 else SITUACAO_CRITICO
    if saldo <= limite:
        return SITUACAO_CRITICO
    if saldo <= limite * MARGEM_ATENCAO:
        return SITUACAO_ATENCAO
    return SITUACAO_OK


def quantidade_sugerida(produto: Produto, saldo: Decimal, dia: date | None = None) -> Decimal:
    """Quanto comprar: repor ate o dobro do limite, nunca menos de 1 unidade."""
    limite = limite_vigente(produto, dia)
    alvo = limite * 2 if limite > 0 else saldo + 1
    return max(alvo - saldo, Decimal("1"))


# --- Movimentacoes ----------------------------------------------------------


def registrar_entrada(
    produto: Produto,
    quantidade,
    usuario=None,
    data_validade: date | None = None,
    origem_compra: str | None = None,
    data_entrada: date | None = None,
    observacao: str | None = None,
) -> LoteEstoque:
    """Chegou mercadoria: cria um lote e registra o movimento de entrada."""
    quantidade = _dec(quantidade)
    if quantidade <= 0:
        raise ValueError("A quantidade precisa ser maior que zero.")

    lote = LoteEstoque(
        produto=produto,
        quantidade=quantidade,
        quantidade_inicial=quantidade,
        data_entrada=data_entrada or date.today(),
        data_validade=data_validade if produto.eh_perecivel else None,
        origem_compra=origem_compra,
    )
    db.session.add(lote)
    db.session.flush()

    db.session.add(
        MovimentoEstoque(
            produto=produto,
            tipo=TIPO_ENTRADA,
            quantidade=quantidade,
            usuario=usuario,
            lote=lote,
            observacao=observacao,
            valor_custo=_dec(produto.preco_custo) * quantidade,
        )
    )
    return lote


def _lotes_para_consumo(produto: Produto) -> list[LoteEstoque]:
    """FIFO com prioridade para o que vence antes (evita perda por validade)."""
    lotes = [lote for lote in produto.lotes if _dec(lote.quantidade) > 0]
    return sorted(
        lotes,
        key=lambda lote: (
            lote.data_validade is None,
            lote.data_validade or date.max,
            lote.data_entrada,
            lote.id or 0,
        ),
    )


def _baixar(
    produto: Produto,
    quantidade,
    tipo: str,
    usuario=None,
    motivo: str | None = None,
    observacao: str | None = None,
) -> list[MovimentoEstoque]:
    quantidade = _dec(quantidade)
    if quantidade <= 0:
        raise ValueError("A quantidade precisa ser maior que zero.")

    disponivel = estoque_atual(produto)
    if quantidade > disponivel:
        raise EstoqueInsuficienteError(produto, disponivel, quantidade)

    custo_unitario = _dec(produto.preco_custo)
    restante = quantidade
    movimentos: list[MovimentoEstoque] = []

    for lote in _lotes_para_consumo(produto):
        if restante <= 0:
            break
        usado = min(_dec(lote.quantidade), restante)
        lote.quantidade = _dec(lote.quantidade) - usado
        restante -= usado
        movimento = MovimentoEstoque(
            produto=produto,
            tipo=tipo,
            quantidade=usado,
            usuario=usuario,
            lote=lote,
            motivo=motivo,
            observacao=observacao,
            valor_custo=custo_unitario * usado,
        )
        db.session.add(movimento)
        movimentos.append(movimento)

    return movimentos


def registrar_saida(produto, quantidade, usuario=None, observacao=None):
    """Vendeu ou saiu da gondola."""
    return _baixar(produto, quantidade, TIPO_SAIDA, usuario, observacao=observacao)


def registrar_perda(produto, quantidade, motivo, usuario=None, observacao=None):
    """Perdeu: venceu, estragou ou quebrou. O motivo alimenta o relatorio."""
    if not motivo:
        raise ValueError("Diga o que aconteceu com o produto.")
    return _baixar(
        produto, quantidade, TIPO_PERDA, usuario, motivo=motivo, observacao=observacao
    )


# --- Validade e giro --------------------------------------------------------


def dias_alerta_validade(produto: Produto, padrao: int) -> int:
    return produto.dias_alerta_validade or padrao


def lotes_vencendo(padrao_dias: int, dia: date | None = None) -> list[tuple[LoteEstoque, int]]:
    """Lotes com saldo cuja validade cai dentro da janela de alerta.

    Retorna pares (lote, dias_restantes); dias negativos = ja venceu.
    """
    dia = dia or date.today()
    lotes = (
        LoteEstoque.query.join(Produto)
        .filter(
            LoteEstoque.quantidade > 0,
            LoteEstoque.data_validade.isnot(None),
            Produto.ativo.is_(True),
        )
        .order_by(LoteEstoque.data_validade)
        .all()
    )
    resultado = []
    for lote in lotes:
        janela = dias_alerta_validade(lote.produto, padrao_dias)
        dias_restantes = (lote.data_validade - dia).days
        if dias_restantes <= janela:
            resultado.append((lote, dias_restantes))
    return resultado


def lotes_sem_giro(dias_parado: int, dia: date | None = None) -> list[tuple[LoteEstoque, int]]:
    """Perecivel que entrou ha X dias e nao teve nenhuma saida desde entao.

    E o caso da carne no balcao: ainda esta dentro da validade, mas parada.
    """
    dia = dia or date.today()
    corte = dia - timedelta(days=dias_parado)

    lotes = (
        LoteEstoque.query.join(Produto)
        .filter(
            LoteEstoque.quantidade > 0,
            LoteEstoque.data_entrada <= corte,
            Produto.ativo.is_(True),
            Produto.categoria == CATEGORIA_PERECIVEL,
        )
        .all()
    )

    resultado = []
    for lote in lotes:
        ultima_saida = (
            db.session.query(func.max(MovimentoEstoque.data_hora))
            .filter(
                MovimentoEstoque.produto_id == lote.produto_id,
                MovimentoEstoque.tipo == TIPO_SAIDA,
            )
            .scalar()
        )
        if ultima_saida is not None and ultima_saida.date() > corte:
            continue
        resultado.append((lote, (dia - lote.data_entrada).days))
    return sorted(resultado, key=lambda item: item[1], reverse=True)


def ultima_saida_em(produto: Produto) -> datetime | None:
    return (
        db.session.query(func.max(MovimentoEstoque.data_hora))
        .filter(
            MovimentoEstoque.produto_id == produto.id,
            MovimentoEstoque.tipo == TIPO_SAIDA,
        )
        .scalar()
    )
