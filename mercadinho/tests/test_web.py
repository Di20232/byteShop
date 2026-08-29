"""Rotas, permissoes por papel e renderizacao das telas."""

from decimal import Decimal

from app.extensions import db
from app.models import MOTIVO_ESTRAGADO, MovimentoEstoque
from app.services import estoque as svc_estoque
from tests.conftest import entrar


def test_visitante_e_mandado_para_o_login(cliente):
    resposta = cliente.get("/", follow_redirects=True)
    assert resposta.status_code == 200
    assert b"Entrar" in resposta.data


def test_login_com_senha_errada_avisa_em_portugues(cliente, dono):
    db.session.commit()
    resposta = cliente.post(
        "/login", data={"login": "joao", "senha": "errada"}, follow_redirects=True
    )
    assert "Usuário ou senha errados".encode() in resposta.data


def test_dono_ve_o_painel_com_o_semaforo(cliente, dono, cerveja):
    svc_estoque.registrar_entrada(cerveja, 10)
    db.session.commit()

    entrar(cliente, "joao")
    resposta = cliente.get("/")
    assert resposta.status_code == 200
    assert "Como está o estoque hoje".encode() in resposta.data
    assert b"Cerveja" in resposta.data


def test_repositor_nao_pode_lancar_entrada_de_mercadoria(cliente, repositor):
    db.session.commit()
    entrar(cliente, "carlos")
    assert cliente.get("/estoque/entrada").status_code == 403


def test_operador_pode_lancar_entrada(cliente, sobrinho, cerveja):
    db.session.commit()
    entrar(cliente, "lucas")

    resposta = cliente.post(
        "/estoque/entrada",
        data={"produto_id": cerveja.id, "quantidade": "24"},
        follow_redirects=True,
    )
    assert resposta.status_code == 200
    assert svc_estoque.estoque_atual(cerveja) == Decimal("24")


def test_repositor_registra_perda_com_motivo(cliente, repositor, contrafile):
    svc_estoque.registrar_entrada(contrafile, 5)
    db.session.commit()

    entrar(cliente, "carlos")
    resposta = cliente.post(
        "/estoque/perda",
        data={"produto_id": contrafile.id, "quantidade": "2", "motivo": MOTIVO_ESTRAGADO},
        follow_redirects=True,
    )
    assert resposta.status_code == 200

    perda = MovimentoEstoque.query.filter_by(tipo="perda").one()
    assert perda.motivo == MOTIVO_ESTRAGADO
    assert perda.valor_custo == Decimal("64.00")  # 2 kg x R$ 32,00
    assert svc_estoque.estoque_atual(contrafile) == Decimal("3")


def test_saida_maior_que_o_estoque_mostra_recado_e_nao_altera_nada(
    cliente, sobrinho, cerveja
):
    svc_estoque.registrar_entrada(cerveja, 3)
    db.session.commit()

    entrar(cliente, "lucas")
    resposta = cliente.post(
        "/estoque/saida",
        data={"produto_id": cerveja.id, "quantidade": "10"},
        follow_redirects=True,
    )
    assert "Só tem 3".encode() in resposta.data
    assert svc_estoque.estoque_atual(cerveja) == Decimal("3")


def test_so_o_dono_administra_pessoas_da_loja(cliente, sobrinho):
    db.session.commit()
    entrar(cliente, "lucas")
    assert cliente.get("/usuarios/").status_code == 403


def test_dono_cadastra_produto_pela_tela(cliente, dono, repositor):
    db.session.commit()
    entrar(cliente, "joao")

    resposta = cliente.post(
        "/produtos/novo",
        data={
            "nome": "Carvao 3kg",
            "categoria": "nao_perecivel",
            "unidade_medida": "un",
            "limite_minimo": "5",
            "limite_minimo_fim_de_semana": "20",
            "essencial_fim_de_semana": "on",
            "preco_custo": "12,00",
            "responsavel_padrao_id": str(repositor.id),
        },
        follow_redirects=True,
    )
    assert resposta.status_code == 200
    assert b"cadastrado" in resposta.data

    from app.models import Produto

    carvao = Produto.query.filter_by(nome="Carvao 3kg").one()
    assert carvao.limite_minimo_fim_de_semana == Decimal("20")
    assert carvao.preco_custo == Decimal("12.00")
    assert carvao.responsavel_padrao_id == repositor.id


def test_repositor_so_enxerga_os_avisos_dele_na_tela(
    cliente, dono, repositor, sobrinho, cerveja, contrafile
):
    """Caso 5 pela interface: nada de aviso de area que nao e sua."""
    svc_estoque.registrar_entrada(cerveja, 1)      # responsavel: Lucas
    svc_estoque.registrar_entrada(contrafile, 0.5)  # responsavel: Carlos
    db.session.commit()

    from app.services import alertas as svc_alertas

    svc_alertas.verificar_alertas()

    entrar(cliente, "carlos")
    resposta = cliente.get("/alertas/")
    assert b"Contrafile" in resposta.data
    assert b"Cerveja" not in resposta.data


def test_lista_de_compras_e_gerada_pela_tela(cliente, dono, cerveja):
    svc_estoque.registrar_entrada(cerveja, 5)
    db.session.commit()

    entrar(cliente, "joao")
    resposta = cliente.post("/compras/gerar", follow_redirects=True)
    assert resposta.status_code == 200
    assert b"Cerveja" in resposta.data


def test_relatorio_de_perdas_soma_sem_o_usuario_fazer_conta(
    cliente, dono, contrafile
):
    svc_estoque.registrar_entrada(contrafile, 4)
    svc_estoque.registrar_perda(contrafile, 2, MOTIVO_ESTRAGADO)
    db.session.commit()

    entrar(cliente, "joao")
    resposta = cliente.get("/relatorios/perdas")
    assert resposta.status_code == 200
    assert "R$ 64,00".encode() in resposta.data


def test_resumo_geral_abre_para_a_demonstracao(cliente, dono, cerveja, contrafile):
    svc_estoque.registrar_entrada(cerveja, 5)
    db.session.commit()

    entrar(cliente, "joao")
    resposta = cliente.get("/resumo?dia=2026-09-11")
    assert resposta.status_code == 200
    assert "O que precisa comprar".encode() in resposta.data


def test_paginas_de_consulta_abrem_para_todos_os_papeis(cliente, repositor, contrafile):
    db.session.commit()
    entrar(cliente, "carlos")
    for caminho in ["/", "/alertas/", "/compras/", "/produtos/",
                    "/estoque/movimentos", "/estoque/validade",
                    "/relatorios/perdas", "/resumo"]:
        assert cliente.get(caminho).status_code == 200, caminho


def test_lista_de_compras_se_monta_sozinha_na_primeira_visita(cliente, dono, cerveja):
    """O usuário não precisa descobrir um botão: a lista já aparece pronta."""
    svc_estoque.registrar_entrada(cerveja, 5)
    db.session.commit()

    entrar(cliente, "joao")
    resposta = cliente.get("/compras/")
    assert resposta.status_code == 200
    assert b"Cerveja" in resposta.data

    from app.models import ListaCompraSugerida

    assert ListaCompraSugerida.query.count() == 1
