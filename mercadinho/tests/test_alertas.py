"""Motor de alertas: nao repete, fecha sozinho e respeita o responsavel."""

from datetime import date, timedelta

from app.extensions import db
from app.models import (
    ALERTA_LIMITE_MINIMO,
    ALERTA_PENDENTE,
    ALERTA_RESOLVIDO,
    CATEGORIA_PERECIVEL,
    Alerta,
    ListaCompraSugerida,
)
from app.services import alertas as svc_alertas
from app.services import estoque as svc_estoque
from tests.conftest import SEGUNDA, criar_produto


def test_nao_cria_alerta_repetido_para_o_mesmo_problema(app, cerveja):
    svc_estoque.registrar_entrada(cerveja, 10)
    db.session.commit()

    assert len(svc_alertas.verificar_alertas(SEGUNDA)) == 1
    assert svc_alertas.verificar_alertas(SEGUNDA) == []  # rodou de novo, nao duplicou
    assert Alerta.query.filter_by(tipo=ALERTA_LIMITE_MINIMO).count() == 1


def test_alerta_se_resolve_sozinho_quando_o_estoque_e_reposto(app, cerveja):
    svc_estoque.registrar_entrada(cerveja, 10)
    db.session.commit()
    svc_alertas.verificar_alertas(SEGUNDA)

    svc_estoque.registrar_entrada(cerveja, 200)  # chegou a carga
    db.session.commit()
    svc_alertas.verificar_alertas(SEGUNDA)

    alerta = Alerta.query.filter_by(tipo=ALERTA_LIMITE_MINIMO).one()
    assert alerta.status == ALERTA_RESOLVIDO
    assert alerta.resolvido_em is not None


def test_alerta_de_validade_avisa_com_a_antecedencia_configurada(app, repositor):
    leite = criar_produto(
        "Leite",
        categoria=CATEGORIA_PERECIVEL,
        limite_minimo=1,
        responsavel_padrao=repositor,
    )
    svc_estoque.registrar_entrada(leite, 10, data_validade=date.today() + timedelta(days=2))
    db.session.commit()

    novos = svc_alertas.verificar_alertas()
    validade = [a for a in novos if a.tipo == "validade_proxima"]
    assert len(validade) == 1
    assert validade[0].destinatario_id == repositor.id
    assert "Olho na validade" in validade[0].mensagem


def test_produto_sem_responsavel_gera_alerta_sem_destinatario(app):
    """O aviso nao se perde: aparece no sistema para o dono resolver."""
    sal = criar_produto("Sal", limite_minimo=10)
    svc_estoque.registrar_entrada(sal, 1)
    db.session.commit()

    novos = svc_alertas.verificar_alertas(SEGUNDA)
    assert len(novos) == 1
    assert novos[0].destinatario_id is None
    assert novos[0].enviado_telegram is False


def test_mensagem_do_alerta_usa_linguagem_simples(app, cerveja):
    svc_estoque.registrar_entrada(cerveja, 10)
    db.session.commit()

    alerta = svc_alertas.verificar_alertas(SEGUNDA)[0]
    assert alerta.mensagem.startswith("Tá acabando")
    assert "threshold" not in alerta.mensagem.lower()


def test_gerar_lista_substitui_a_lista_do_mesmo_dia(app, cerveja):
    svc_estoque.registrar_entrada(cerveja, 10)
    db.session.commit()

    svc_alertas.gerar_lista_compras(SEGUNDA)
    svc_alertas.gerar_lista_compras(SEGUNDA)

    assert ListaCompraSugerida.query.filter_by(data_geracao=SEGUNDA).count() == 1


def test_lista_de_compras_fica_vazia_quando_esta_tudo_abastecido(app, cerveja):
    svc_estoque.registrar_entrada(cerveja, 500)
    db.session.commit()
    assert svc_alertas.gerar_lista_compras(SEGUNDA) == []


def test_telegram_desligado_nao_quebra_o_alerta(app, cerveja, sobrinho):
    """Sem token configurado o alerta continua valendo dentro do sistema."""
    assert app.config["TELEGRAM_BOT_TOKEN"] == ""
    svc_estoque.registrar_entrada(cerveja, 1)
    db.session.commit()

    alerta = svc_alertas.verificar_alertas(SEGUNDA)[0]
    assert alerta.status == ALERTA_PENDENTE
    assert alerta.enviado_telegram is False
    assert alerta.destinatario_id == sobrinho.id
