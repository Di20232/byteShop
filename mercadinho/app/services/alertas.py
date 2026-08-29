"""Geracao dos alertas e da lista de compras sugerida.

Regra do cliente: cada alerta vai SO para o responsavel daquele produto.
Ninguem recebe aviso de area que nao e dele.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from flask import current_app

from ..extensions import db
from ..models import (
    ALERTA_LIMITE_MINIMO,
    ALERTA_PENDENTE,
    ALERTA_RESOLVIDO,
    ALERTA_RISCO_PERDA,
    ALERTA_VALIDADE_PROXIMA,
    SITUACAO_CRITICO,
    Alerta,
    ListaCompraSugerida,
    Produto,
)
from . import estoque as svc_estoque
from .notificador import notificar


def _num(valor: Decimal) -> str:
    """Formata quantidade sem casas decimais inuteis (2.000 -> 2)."""
    return f"{Decimal(valor).normalize():f}".rstrip(".")


def _alerta_pendente(produto_id: int, tipo: str) -> Alerta | None:
    return Alerta.query.filter_by(
        produto_id=produto_id, tipo=tipo, status=ALERTA_PENDENTE
    ).first()


def _abrir_alerta(produto: Produto, tipo: str, mensagem: str) -> Alerta | None:
    """Cria o alerta se ainda nao houver um pendente do mesmo tipo."""
    existente = _alerta_pendente(produto.id, tipo)
    if existente is not None:
        existente.mensagem = mensagem  # mantem o texto atualizado
        return None

    alerta = Alerta(
        produto=produto,
        tipo=tipo,
        destinatario=produto.responsavel_padrao,
        mensagem=mensagem,
        status=ALERTA_PENDENTE,
    )
    db.session.add(alerta)
    db.session.flush()
    alerta.enviado_telegram = notificar(alerta)
    return alerta


def _fechar_alertas(produto_id: int, tipo: str) -> None:
    pendentes = Alerta.query.filter_by(
        produto_id=produto_id, tipo=tipo, status=ALERTA_PENDENTE
    ).all()
    for alerta in pendentes:
        alerta.status = ALERTA_RESOLVIDO
        alerta.resolvido_em = datetime.utcnow()


# --- Mensagens em linguagem do dia a dia ------------------------------------


def mensagem_falta(produto: Produto, saldo: Decimal, limite: Decimal, dia: date) -> str:
    texto = (
        f"Tá acabando: {produto.nome} — restam {_num(saldo)} "
        f"{produto.unidade_medida} (o mínimo é {_num(limite)})."
    )
    motivo = svc_estoque.motivo_do_pico(dia)
    if motivo:
        texto += f" {motivo}."
    return texto[:255]


def mensagem_validade(produto: Produto, dias_restantes: int, quantidade: Decimal) -> str:
    if dias_restantes < 0:
        quando = f"venceu há {abs(dias_restantes)} dia(s)"
    elif dias_restantes == 0:
        quando = "vence hoje"
    elif dias_restantes == 1:
        quando = "vence amanhã"
    else:
        quando = f"vence em {dias_restantes} dias"
    return (
        f"Olho na validade: {_num(quantidade)} {produto.unidade_medida} "
        f"de {produto.nome} {quando}."
    )[:255]


def mensagem_sem_giro(produto: Produto, dias: int, quantidade: Decimal) -> str:
    return (
        f"{produto.nome} está há {dias} dia(s) sem sair do balcão "
        f"({_num(quantidade)} {produto.unidade_medida}). Pode estragar antes de vender."
    )[:255]


# --- Motor de alertas -------------------------------------------------------


def verificar_alertas(dia: date | None = None) -> list[Alerta]:
    """Roda todas as regras e devolve os alertas novos criados agora."""
    dia = dia or date.today()
    novos: list[Alerta] = []

    produtos = Produto.query.filter_by(ativo=True).all()
    saldos = svc_estoque.estoque_por_produto()

    # 1) Estoque abaixo do limite do dia
    for produto in produtos:
        saldo = saldos.get(produto.id, Decimal("0"))
        limite = svc_estoque.limite_vigente(produto, dia)
        if svc_estoque.situacao(produto, saldo, dia) == SITUACAO_CRITICO:
            alerta = _abrir_alerta(
                produto, ALERTA_LIMITE_MINIMO, mensagem_falta(produto, saldo, limite, dia)
            )
            if alerta:
                novos.append(alerta)
        else:
            _fechar_alertas(produto.id, ALERTA_LIMITE_MINIMO)

    # 2) Validade chegando
    padrao_validade = current_app.config["DIAS_ALERTA_VALIDADE"]
    produtos_com_validade = set()
    for lote, dias_restantes in svc_estoque.lotes_vencendo(padrao_validade, dia):
        produtos_com_validade.add(lote.produto_id)
        alerta = _abrir_alerta(
            lote.produto,
            ALERTA_VALIDADE_PROXIMA,
            mensagem_validade(lote.produto, dias_restantes, lote.quantidade),
        )
        if alerta:
            novos.append(alerta)
    for produto in produtos:
        if produto.id not in produtos_com_validade:
            _fechar_alertas(produto.id, ALERTA_VALIDADE_PROXIMA)

    # 3) Perecivel parado (risco de perda antes de dar na vista)
    dias_sem_giro = current_app.config["DIAS_SEM_GIRO"]
    produtos_parados = set()
    for lote, dias in svc_estoque.lotes_sem_giro(dias_sem_giro, dia):
        produtos_parados.add(lote.produto_id)
        alerta = _abrir_alerta(
            lote.produto,
            ALERTA_RISCO_PERDA,
            mensagem_sem_giro(lote.produto, dias, lote.quantidade),
        )
        if alerta:
            novos.append(alerta)
    for produto in produtos:
        if produto.id not in produtos_parados:
            _fechar_alertas(produto.id, ALERTA_RISCO_PERDA)

    db.session.commit()
    return novos


def alertas_do_usuario(usuario, apenas_pendentes: bool = True):
    """Admin ve tudo; os demais veem so o que e responsabilidade deles."""
    consulta = Alerta.query
    if apenas_pendentes:
        consulta = consulta.filter_by(status=ALERTA_PENDENTE)
    if not usuario.eh_admin:
        consulta = consulta.filter_by(destinatario_id=usuario.id)
    return consulta.order_by(Alerta.data_criacao.desc()).all()


# --- Lista de compras -------------------------------------------------------


def gerar_lista_compras(dia: date | None = None) -> list[ListaCompraSugerida]:
    """Monta a lista do que precisa comprar, com o motivo em portugues claro."""
    dia = dia or date.today()

    ListaCompraSugerida.query.filter_by(data_geracao=dia).delete()

    saldos = svc_estoque.estoque_por_produto()
    pico = svc_estoque.eh_dia_de_pico(dia)
    motivo_pico = svc_estoque.motivo_do_pico(dia)
    itens: list[ListaCompraSugerida] = []

    for produto in Produto.query.filter_by(ativo=True).order_by(Produto.nome).all():
        saldo = saldos.get(produto.id, Decimal("0"))
        limite = svc_estoque.limite_vigente(produto, dia)
        estado = svc_estoque.situacao(produto, saldo, dia)

        justificativa = None
        if estado == SITUACAO_CRITICO:
            justificativa = (
                f"Abaixo do mínimo: tem {_num(saldo)} e o mínimo é {_num(limite)}"
            )
            if pico and motivo_pico:
                justificativa += f" ({motivo_pico})"
        elif produto.essencial_fim_de_semana and pico and saldo <= limite * 2:
            # Item que "nao pode faltar" no fim de semana: reforca antes de faltar.
            justificativa = "Não pode faltar no fim de semana"
            if motivo_pico:
                justificativa += f" ({motivo_pico})"

        if justificativa is None:
            continue

        item = ListaCompraSugerida(
            produto=produto,
            quantidade_sugerida=svc_estoque.quantidade_sugerida(produto, saldo, dia),
            data_geracao=dia,
            justificativa=justificativa[:255],
        )
        db.session.add(item)
        itens.append(item)

    db.session.commit()
    return itens
