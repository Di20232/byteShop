"""Os cinco casos de uso combinados com o cliente na entrevista (secao 6)."""

from datetime import date, timedelta
from decimal import Decimal

from app.extensions import db
from app.models import (
    ALERTA_LIMITE_MINIMO,
    ALERTA_RISCO_PERDA,
    MOTIVO_VENCIDO,
    SITUACAO_CRITICO,
    SITUACAO_OK,
    Alerta,
    DataEspecial,
)
from app.services import alertas as svc_alertas
from app.services import estoque as svc_estoque
from app.services.relatorios import relatorio_perdas
from tests.conftest import SEGUNDA, SEXTA, criar_produto, dias_atras


def test_caso1_contrafile_critico_na_sexta_tranquilo_na_segunda(app, contrafile):
    """Caso 1: o mesmo saldo muda de cor conforme o dia da semana."""
    svc_estoque.registrar_entrada(contrafile, 3, data_validade=date.today() + timedelta(days=6))
    svc_estoque.registrar_saida(contrafile, 1)
    db.session.commit()

    saldo = svc_estoque.estoque_atual(contrafile)
    assert saldo == Decimal("2")

    assert svc_estoque.situacao(contrafile, saldo, SEGUNDA) == SITUACAO_OK
    assert svc_estoque.situacao(contrafile, saldo, SEXTA) == SITUACAO_CRITICO

    novos = svc_alertas.verificar_alertas(SEXTA)
    assert any(alerta.tipo == ALERTA_LIMITE_MINIMO for alerta in novos)


def test_caso1_vespera_de_feriado_usa_limite_de_pico(app, contrafile):
    """Uma quarta comum vira dia de pico se a quinta for feriado."""
    quarta, quinta = date(2026, 9, 9), date(2026, 9, 10)
    assert not svc_estoque.eh_dia_de_pico(quarta)

    db.session.add(DataEspecial(data=quinta, descricao="Feriado da cidade"))
    db.session.commit()

    assert svc_estoque.eh_dia_de_pico(quarta)
    assert svc_estoque.limite_vigente(contrafile, quarta) == Decimal("8")
    assert "véspera" in svc_estoque.motivo_do_pico(quarta)


def test_caso2_carne_parada_dois_dias_gera_aviso_de_risco(app, contrafile):
    """Caso 2: perecivel parado no balcao ha 2 dias, ainda dentro da validade."""
    svc_estoque.registrar_entrada(
        contrafile,
        5,
        data_validade=date.today() + timedelta(days=10),
        data_entrada=dias_atras(2),
    )
    db.session.commit()

    parados = svc_estoque.lotes_sem_giro(2)
    assert [lote.produto.nome for lote, _ in parados] == ["Contrafile"]

    novos = svc_alertas.verificar_alertas()
    risco = [a for a in novos if a.tipo == ALERTA_RISCO_PERDA]
    assert len(risco) == 1
    assert "há 2 dia(s) sem sair" in risco[0].mensagem


def test_caso2_produto_com_saida_recente_nao_gera_risco(app, contrafile):
    svc_estoque.registrar_entrada(
        contrafile,
        5,
        data_validade=date.today() + timedelta(days=10),
        data_entrada=dias_atras(3),
    )
    svc_estoque.registrar_saida(contrafile, 1)  # saiu hoje
    db.session.commit()

    assert svc_estoque.lotes_sem_giro(2) == []


def test_caso3_lista_de_compras_da_sexta_traz_os_itens_do_fim_de_semana(
    app, contrafile, cerveja
):
    """Caso 3: na sexta o sistema aponta o que nao pode faltar no fim de semana."""
    carvao = criar_produto(
        "Carvao 3kg",
        limite_minimo=5,
        limite_minimo_fim_de_semana=20,
        essencial_fim_de_semana=True,
        preco_custo=12,
    )
    arroz = criar_produto("Arroz 5kg", limite_minimo=10, preco_custo=22)

    svc_estoque.registrar_entrada(contrafile, 2, data_validade=date.today() + timedelta(days=5))
    svc_estoque.registrar_entrada(cerveja, 60)
    svc_estoque.registrar_entrada(carvao, 6)
    svc_estoque.registrar_entrada(arroz, 40)  # bem acima do minimo
    db.session.commit()

    itens = svc_alertas.gerar_lista_compras(SEXTA)
    nomes = {item.produto.nome for item in itens}

    assert {"Contrafile", "Cerveja lata 350ml", "Carvao 3kg"} <= nomes
    assert "Arroz 5kg" not in nomes  # tem de sobra, nao entra na lista

    for item in itens:
        assert item.quantidade_sugerida > 0
        assert item.justificativa  # o motivo aparece em portugues claro


def test_caso4_perda_por_vencimento_entra_no_relatorio_do_mes(app, contrafile):
    """Caso 4: o sistema faz a conta da perda sozinho."""
    svc_estoque.registrar_entrada(contrafile, 4, data_validade=date.today())
    db.session.commit()

    svc_estoque.registrar_perda(contrafile, 3, MOTIVO_VENCIDO)
    db.session.commit()

    hoje = date.today()
    relatorio = relatorio_perdas(hoje.replace(day=1), hoje)

    assert relatorio["total_quantidade"] == Decimal("3")
    assert relatorio["total_valor"] == Decimal("96.00")  # 3 kg x R$ 32,00
    assert relatorio["por_motivo"][0]["motivo"] == MOTIVO_VENCIDO
    assert relatorio["por_produto"][0]["produto"] == "Contrafile"

    assert svc_estoque.estoque_atual(contrafile) == Decimal("1")


def test_caso5_alerta_de_bebida_vai_so_para_o_responsavel(
    app, cerveja, sobrinho, repositor, dono
):
    """Caso 5: quem nao cuida da area nao recebe o aviso."""
    svc_estoque.registrar_entrada(cerveja, 10)  # abaixo do minimo de 48
    db.session.commit()

    svc_alertas.verificar_alertas(SEGUNDA)

    alerta = Alerta.query.filter_by(produto_id=cerveja.id).one()
    assert alerta.destinatario_id == sobrinho.id

    assert svc_alertas.alertas_do_usuario(sobrinho) == [alerta]
    assert svc_alertas.alertas_do_usuario(repositor) == []
    assert svc_alertas.alertas_do_usuario(dono) == [alerta]  # o dono ve tudo
