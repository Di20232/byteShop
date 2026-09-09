"""Cria as tabelas e popula o banco com o cenario da demonstracao.

Uso:  python seed.py
Os dados reproduzem os casos de uso levantados na entrevista com o cliente.
"""

from datetime import date, datetime, timedelta

from app import criar_app
from app.extensions import db
from app.models import (
    CATEGORIA_NAO_PERECIVEL,
    CATEGORIA_PERECIVEL,
    MOTIVO_DANIFICADO,
    MOTIVO_ESTRAGADO,
    MOTIVO_VENCIDO,
    PAPEL_ADMIN,
    PAPEL_OPERADOR,
    PAPEL_REPOSITOR,
    DataEspecial,
    Produto,
    Usuario,
)
from app.services import alertas as svc_alertas
from app.services import estoque as svc_estoque

USUARIOS = [
    # (nome, login, senha, papel, telegram)
    ("Seu João", "joao", "joao123", PAPEL_ADMIN, ""),
    ("Dona Maria", "maria", "maria123", PAPEL_ADMIN, ""),
    ("Sobrinho Lucas", "lucas", "lucas123", PAPEL_OPERADOR, ""),
    ("Repositor Carlos", "carlos", "carlos123", PAPEL_REPOSITOR, ""),
    ("Repositora Ana", "ana", "ana123", PAPEL_REPOSITOR, ""),
]

# nome, categoria, unidade, min, min_fds, essencial, custo, venda, responsavel
PRODUTOS = [
    ("Contrafilé", CATEGORIA_PERECIVEL, "kg", 1, 8, True, 32.00, 42.90, "carlos"),
    ("Linguiça toscana", CATEGORIA_PERECIVEL, "kg", 2, 5, True, 18.00, 24.90, "carlos"),
    ("Carne moída", CATEGORIA_PERECIVEL, "kg", 3, 6, True, 24.00, 32.90, "carlos"),
    ("Presunto fatiado", CATEGORIA_PERECIVEL, "kg", 1, 2, False, 26.00, 36.90, "carlos"),
    ("Leite integral 1L", CATEGORIA_PERECIVEL, "un", 12, 20, False, 4.20, 5.99, "ana"),
    ("Cerveja lata 350ml", CATEGORIA_NAO_PERECIVEL, "un", 48, 144, True, 2.90, 4.50, "lucas"),
    ("Refrigerante 2L", CATEGORIA_NAO_PERECIVEL, "un", 12, 30, True, 6.50, 9.90, "lucas"),
    ("Carvão 3kg", CATEGORIA_NAO_PERECIVEL, "un", 5, 20, True, 12.00, 19.90, "ana"),
    ("Arroz 5kg", CATEGORIA_NAO_PERECIVEL, "un", 10, 10, False, 22.00, 28.90, "ana"),
    ("Feijão 1kg", CATEGORIA_NAO_PERECIVEL, "un", 10, 10, False, 7.50, 10.90, "ana"),
    ("Óleo de soja 900ml", CATEGORIA_NAO_PERECIVEL, "un", 8, 8, False, 6.80, 9.50, "ana"),
    ("Papel higiênico 4un", CATEGORIA_NAO_PERECIVEL, "pct", 6, 6, False, 8.90, 13.90, "ana"),
]

# produto, quantidade, dias desde a entrada, dias ate vencer, origem
ENTRADAS = [
    ("Contrafilé", 3, 1, 6, "Frigorífico Boi Bom"),
    ("Linguiça toscana", 4, 3, 2, "Frigorífico Boi Bom"),
    # Carne moida parada ha 2 dias no balcao: e o caso 2 da entrevista.
    ("Carne moída", 5, 2, 5, "Frigorífico Boi Bom"),
    ("Presunto fatiado", 3, 4, 1, "Distribuidora Frios SP"),
    ("Leite integral 1L", 30, 2, 9, "Laticínios Vale Verde"),
    ("Cerveja lata 350ml", 60, 5, None, "Distribuidora Bebidas Sul"),
    ("Refrigerante 2L", 24, 5, None, "Distribuidora Bebidas Sul"),
    ("Carvão 3kg", 6, 10, None, "Atacado do Zé"),
    ("Arroz 5kg", 40, 12, None, "Atacado do Zé"),
    ("Feijão 1kg", 35, 12, None, "Atacado do Zé"),
    ("Óleo de soja 900ml", 25, 12, None, "Atacado do Zé"),
    ("Papel higiênico 4un", 20, 15, None, "Atacado do Zé"),
]


def _proxima_sexta(hoje: date) -> date:
    return hoje + timedelta(days=(4 - hoje.weekday()) % 7 or 7)


def povoar() -> None:
    app = criar_app()
    with app.app_context():
        db.drop_all()
        db.create_all()

        usuarios = {}
        for nome, login, senha, papel, telegram in USUARIOS:
            usuario = Usuario(
                nome=nome, login=login, papel=papel, contato_telegram=telegram or None
            )
            usuario.definir_senha(senha)
            db.session.add(usuario)
            usuarios[login] = usuario
        db.session.flush()

        produtos = {}
        for (
            nome,
            categoria,
            unidade,
            minimo,
            minimo_fds,
            essencial,
            custo,
            venda,
            responsavel,
        ) in PRODUTOS:
            produto = Produto(
                nome=nome,
                categoria=categoria,
                unidade_medida=unidade,
                limite_minimo=minimo,
                limite_minimo_fim_de_semana=minimo_fds,
                essencial_fim_de_semana=essencial,
                preco_custo=custo,
                preco_venda=venda,
                responsavel_padrao=usuarios[responsavel],
            )
            db.session.add(produto)
            produtos[nome] = produto
        db.session.flush()

        hoje = date.today()
        operador = usuarios["lucas"]

        for nome, quantidade, dias_atras, dias_validade, origem in ENTRADAS:
            produto = produtos[nome]
            entrada = hoje - timedelta(days=dias_atras)
            lote = svc_estoque.registrar_entrada(
                produto,
                quantidade,
                usuario=operador,
                data_validade=(
                    hoje + timedelta(days=dias_validade)
                    if dias_validade is not None
                    else None
                ),
                origem_compra=origem,
                data_entrada=entrada,
            )
            # Alinha a data do movimento com a data real da entrada.
            for movimento in produto.movimentos:
                if movimento.lote_id == lote.id:
                    movimento.data_hora = datetime.combine(
                        entrada, datetime.min.time()
                    ) + timedelta(hours=9)

        db.session.commit()

        # Algumas saidas recentes para os produtos que giram normalmente.
        for nome, quantidade in [
            ("Leite integral 1L", 6),
            ("Arroz 5kg", 4),
            ("Feijão 1kg", 3),
            ("Cerveja lata 350ml", 12),
            ("Contrafilé", 1),
        ]:
            svc_estoque.registrar_saida(produtos[nome], quantidade, usuario=operador)
        db.session.commit()

        # Perdas ja registradas, para o relatorio do mes nao nascer vazio.
        for nome, quantidade, motivo in [
            ("Leite integral 1L", 2, MOTIVO_VENCIDO),
            ("Presunto fatiado", 1, MOTIVO_ESTRAGADO),
            ("Papel higiênico 4un", 1, MOTIVO_DANIFICADO),
        ]:
            svc_estoque.registrar_perda(
                produtos[nome], quantidade, motivo, usuario=usuarios["carlos"]
            )
        db.session.commit()

        # Sexta-feira que vem entra como data de movimento para a demonstracao.
        db.session.add(
            DataEspecial(
                data=_proxima_sexta(hoje) + timedelta(days=2),
                descricao="Feriado de demonstração",
            )
        )
        db.session.commit()

        # Deixa os avisos e a lista de compras prontos para a demonstracao.
        svc_alertas.verificar_alertas()
        svc_alertas.gerar_lista_compras()

        print("Banco preenchido com sucesso.")
        print("Usuários criados (login / senha):")
        for nome, login, senha, papel, _ in USUARIOS:
            print(f"  {login} / {senha}  -> {nome} ({papel})")


if __name__ == "__main__":
    povoar()
