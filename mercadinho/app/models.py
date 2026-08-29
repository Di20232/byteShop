"""Modelo de dados do controle de estoque do Mercadinho do Seu Joao."""

from __future__ import annotations

from datetime import date, datetime

from flask_login import UserMixin
from sqlalchemy import CheckConstraint
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db, login_manager

# --- Vocabulario do dominio -------------------------------------------------

PAPEL_ADMIN = "admin"
PAPEL_OPERADOR = "operador"
PAPEL_REPOSITOR = "repositor"
PAPEIS = (PAPEL_ADMIN, PAPEL_OPERADOR, PAPEL_REPOSITOR)

PAPEIS_ROTULO = {
    PAPEL_ADMIN: "Dono (vê tudo)",
    PAPEL_OPERADOR: "Operador (lança compras)",
    PAPEL_REPOSITOR: "Repositor (baixa e reposição)",
}

CATEGORIA_PERECIVEL = "perecivel"
CATEGORIA_NAO_PERECIVEL = "nao_perecivel"
CATEGORIAS = (CATEGORIA_PERECIVEL, CATEGORIA_NAO_PERECIVEL)
CATEGORIAS_ROTULO = {
    CATEGORIA_PERECIVEL: "Estraga rápido (tem validade)",
    CATEGORIA_NAO_PERECIVEL: "Não estraga rápido",
}

TIPO_ENTRADA = "entrada"
TIPO_SAIDA = "saida"
TIPO_PERDA = "perda"
TIPOS_MOVIMENTO = (TIPO_ENTRADA, TIPO_SAIDA, TIPO_PERDA)
TIPOS_MOVIMENTO_ROTULO = {
    TIPO_ENTRADA: "Chegou mercadoria",
    TIPO_SAIDA: "Saiu / vendeu",
    TIPO_PERDA: "Perdeu",
}

MOTIVO_VENCIDO = "vencido"
MOTIVO_ESTRAGADO = "estragado"
MOTIVO_DANIFICADO = "danificado"
MOTIVOS_PERDA = (MOTIVO_VENCIDO, MOTIVO_ESTRAGADO, MOTIVO_DANIFICADO)
MOTIVOS_PERDA_ROTULO = {
    MOTIVO_VENCIDO: "Venceu",
    MOTIVO_ESTRAGADO: "Estragou",
    MOTIVO_DANIFICADO: "Quebrou / danificou",
}

ALERTA_LIMITE_MINIMO = "limite_minimo"
ALERTA_VALIDADE_PROXIMA = "validade_proxima"
ALERTA_RISCO_PERDA = "risco_perda"
TIPOS_ALERTA = (ALERTA_LIMITE_MINIMO, ALERTA_VALIDADE_PROXIMA, ALERTA_RISCO_PERDA)

ALERTA_PENDENTE = "pendente"
ALERTA_RESOLVIDO = "resolvido"

SITUACAO_OK = "ok"
SITUACAO_ATENCAO = "atencao"
SITUACAO_CRITICO = "critico"

SITUACAO_ROTULO = {
    SITUACAO_OK: "Tem bastante",
    SITUACAO_ATENCAO: "Tá baixando",
    SITUACAO_CRITICO: "Tá acabando",
}
SITUACAO_COR = {
    SITUACAO_OK: "success",
    SITUACAO_ATENCAO: "warning",
    SITUACAO_CRITICO: "danger",
}


# --- Entidades --------------------------------------------------------------


class Usuario(UserMixin, db.Model):
    __tablename__ = "usuario"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    login = db.Column(db.String(60), nullable=False, unique=True, index=True)
    senha_hash = db.Column(db.String(255), nullable=False)
    papel = db.Column(db.String(20), nullable=False, default=PAPEL_REPOSITOR)
    contato_telegram = db.Column(db.String(60))
    ativo = db.Column(db.Boolean, nullable=False, default=True)
    criado_em = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint(
            "papel in ('admin', 'operador', 'repositor')", name="ck_usuario_papel"
        ),
    )

    produtos_responsavel = db.relationship(
        "Produto",
        back_populates="responsavel_padrao",
        foreign_keys="Produto.responsavel_padrao_id",
    )

    def definir_senha(self, senha: str) -> None:
        self.senha_hash = generate_password_hash(senha)

    def conferir_senha(self, senha: str) -> bool:
        return check_password_hash(self.senha_hash, senha)

    @property
    def eh_admin(self) -> bool:
        return self.papel == PAPEL_ADMIN

    @property
    def papel_rotulo(self) -> str:
        return PAPEIS_ROTULO.get(self.papel, self.papel)

    def __repr__(self) -> str:
        return f"<Usuario {self.login} ({self.papel})>"


@login_manager.user_loader
def carregar_usuario(usuario_id: str):
    return db.session.get(Usuario, int(usuario_id))


class Produto(db.Model):
    __tablename__ = "produto"

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False, index=True)
    categoria = db.Column(db.String(20), nullable=False, default=CATEGORIA_NAO_PERECIVEL)
    unidade_medida = db.Column(db.String(20), nullable=False, default="un")

    # O limite minimo varia por produto e por dia: sexta, sabado e vespera de
    # feriado usam o limite de pico. Ver services/estoque.limite_vigente.
    limite_minimo = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    limite_minimo_fim_de_semana = db.Column(db.Numeric(12, 3))

    # "Nao pode faltar no fim de semana" (carne, carvao, cerveja).
    essencial_fim_de_semana = db.Column(db.Boolean, nullable=False, default=False)

    dias_alerta_validade = db.Column(db.Integer)
    preco_custo = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    preco_venda = db.Column(db.Numeric(12, 2), nullable=False, default=0)

    responsavel_padrao_id = db.Column(db.Integer, db.ForeignKey("usuario.id"))
    ativo = db.Column(db.Boolean, nullable=False, default=True)
    criado_em = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint(
            "categoria in ('perecivel', 'nao_perecivel')", name="ck_produto_categoria"
        ),
        CheckConstraint("limite_minimo >= 0", name="ck_produto_limite_minimo"),
    )

    responsavel_padrao = db.relationship(
        "Usuario",
        back_populates="produtos_responsavel",
        foreign_keys=[responsavel_padrao_id],
    )
    lotes = db.relationship(
        "LoteEstoque", back_populates="produto", cascade="all, delete-orphan"
    )
    movimentos = db.relationship(
        "MovimentoEstoque", back_populates="produto", cascade="all, delete-orphan"
    )
    alertas = db.relationship(
        "Alerta", back_populates="produto", cascade="all, delete-orphan"
    )

    @property
    def eh_perecivel(self) -> bool:
        return self.categoria == CATEGORIA_PERECIVEL

    @property
    def categoria_rotulo(self) -> str:
        return CATEGORIAS_ROTULO.get(self.categoria, self.categoria)

    def __repr__(self) -> str:
        return f"<Produto {self.nome}>"


class LoteEstoque(db.Model):
    """Uma remessa que entrou. `quantidade` e o saldo que ainda resta do lote."""

    __tablename__ = "lote_estoque"

    id = db.Column(db.Integer, primary_key=True)
    produto_id = db.Column(
        db.Integer, db.ForeignKey("produto.id"), nullable=False, index=True
    )
    quantidade = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    quantidade_inicial = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    data_entrada = db.Column(db.Date, nullable=False, default=date.today, index=True)
    data_validade = db.Column(db.Date, index=True)  # so perecivel
    origem_compra = db.Column(db.String(120))
    criado_em = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (CheckConstraint("quantidade >= 0", name="ck_lote_quantidade"),)

    produto = db.relationship("Produto", back_populates="lotes")

    def __repr__(self) -> str:
        return f"<Lote produto={self.produto_id} saldo={self.quantidade}>"


class MovimentoEstoque(db.Model):
    __tablename__ = "movimento_estoque"

    id = db.Column(db.Integer, primary_key=True)
    produto_id = db.Column(
        db.Integer, db.ForeignKey("produto.id"), nullable=False, index=True
    )
    tipo = db.Column(db.String(20), nullable=False, index=True)
    quantidade = db.Column(db.Numeric(12, 3), nullable=False)
    data_hora = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, index=True
    )
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuario.id"))
    lote_id = db.Column(db.Integer, db.ForeignKey("lote_estoque.id"))
    motivo = db.Column(db.String(30))  # so para perdas
    observacao = db.Column(db.String(255))
    valor_custo = db.Column(db.Numeric(12, 2), nullable=False, default=0)

    __table_args__ = (
        CheckConstraint("tipo in ('entrada', 'saida', 'perda')", name="ck_movimento_tipo"),
        CheckConstraint("quantidade > 0", name="ck_movimento_quantidade"),
    )

    produto = db.relationship("Produto", back_populates="movimentos")
    usuario = db.relationship("Usuario")
    lote = db.relationship("LoteEstoque")

    @property
    def tipo_rotulo(self) -> str:
        return TIPOS_MOVIMENTO_ROTULO.get(self.tipo, self.tipo)

    @property
    def motivo_rotulo(self) -> str:
        return MOTIVOS_PERDA_ROTULO.get(self.motivo, self.motivo or "")


class Alerta(db.Model):
    __tablename__ = "alerta"

    id = db.Column(db.Integer, primary_key=True)
    produto_id = db.Column(
        db.Integer, db.ForeignKey("produto.id"), nullable=False, index=True
    )
    tipo = db.Column(db.String(30), nullable=False, index=True)
    destinatario_id = db.Column(db.Integer, db.ForeignKey("usuario.id"), index=True)
    data_criacao = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    status = db.Column(
        db.String(20), nullable=False, default=ALERTA_PENDENTE, index=True
    )
    mensagem = db.Column(db.String(255), nullable=False, default="")
    enviado_telegram = db.Column(db.Boolean, nullable=False, default=False)
    resolvido_em = db.Column(db.DateTime)

    __table_args__ = (
        CheckConstraint("status in ('pendente', 'resolvido')", name="ck_alerta_status"),
    )

    produto = db.relationship("Produto", back_populates="alertas")
    destinatario = db.relationship("Usuario")


class ListaCompraSugerida(db.Model):
    __tablename__ = "lista_compra_sugerida"

    id = db.Column(db.Integer, primary_key=True)
    produto_id = db.Column(
        db.Integer, db.ForeignKey("produto.id"), nullable=False, index=True
    )
    quantidade_sugerida = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    data_geracao = db.Column(db.Date, nullable=False, default=date.today, index=True)
    justificativa = db.Column(db.String(255), nullable=False, default="")
    atendido = db.Column(db.Boolean, nullable=False, default=False)

    produto = db.relationship("Produto")


class DataEspecial(db.Model):
    """Feriado ou data comemorativa: o dia e a vespera usam o limite de pico."""

    __tablename__ = "data_especial"

    id = db.Column(db.Integer, primary_key=True)
    data = db.Column(db.Date, nullable=False, unique=True, index=True)
    descricao = db.Column(db.String(120), nullable=False, default="")
