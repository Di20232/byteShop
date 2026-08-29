# Mercadinho do Seu João — Controle de Estoque (MVP)

Sistema de controle de estoque para um mercado de bairro. Resolve os dois
problemas levantados na entrevista com o cliente:

1. **Faltar produto** (perda de venda, principalmente nos itens de margem alta);
2. **Sobrar produto e vencer** (dinheiro parado e mercadoria no lixo).

Tudo foi pensado para uso **no celular, andando pela loja**, com linguagem do
dia a dia ("Tá acabando o arroz") e **sem exigir conta nenhuma do usuário**.

## Stack

| Camada | Tecnologia |
|---|---|
| Backend | Python 3.11 + Flask + SQLAlchemy |
| Banco | **PostgreSQL** |
| Frontend | HTML5 + CSS + Bootstrap 5 + JavaScript (Jinja2, sem build) |
| Autenticação | Flask-Login com papéis (admin / operador / repositor) |
| Alertas | Bot do Telegram, com alerta interno como fallback |

O Bootstrap é servido pelo próprio sistema (`app/static/vendor/`), não por CDN:
a loja pode ficar sem internet boa e as telas continuam funcionando na rede local.

## Como rodar

### 1. Banco PostgreSQL

```bash
sudo -u postgres psql -c "CREATE USER mercadinho WITH PASSWORD 'mercadinho';"
sudo -u postgres psql -c "CREATE DATABASE mercadinho OWNER mercadinho;"
sudo -u postgres psql -c "CREATE DATABASE mercadinho_test OWNER mercadinho;"
```

### 2. Aplicação

```bash
cd mercadinho
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # ajuste DATABASE_URL e SECRET_KEY
python seed.py                     # cria as tabelas e popula a demonstração
python run.py
```

Aplicação em `http://localhost:5000`.

### Usuários criados pelo seed

| Login | Senha | Papel | Cuida de |
|---|---|---|---|
| `joao` | `joao123` | Dono (admin) | tudo |
| `maria` | `maria123` | Dona (admin) | tudo |
| `lucas` | `lucas123` | Operador | bebidas |
| `carlos` | `carlos123` | Repositor | açougue e frios |
| `ana` | `ana123` | Repositora | mercearia |

## Como o sistema decide as coisas

### Limite mínimo que muda de dia

O cliente foi claro: *2 unidades de contrafilé é crítico numa sexta e tranquilo
numa segunda*. Cada produto tem dois limites:

- `limite_minimo` — dia comum;
- `limite_minimo_fim_de_semana` — **sexta, sábado, feriado e véspera de feriado**.

Os feriados ficam em **Feriados e datas** (menu do dono). Cadastrou a data, o
sistema já trata a véspera como dia de pico sozinho.

### Semáforo

| Situação | Quando | Cor |
|---|---|---|
| Tá acabando | saldo **≤** limite do dia | vermelho |
| Tá baixando | saldo ≤ 1,5 × limite | amarelo |
| Tem bastante | acima disso | verde |

### Alertas — só para quem é da área

Cada produto tem um **responsável**. O alerta vai **apenas** para ele, no
Telegram (se configurado) e sempre dentro do sistema. Ninguém recebe aviso de
área que não é sua. O dono enxerga todos.

Três tipos de alerta:

- **Tá acabando** — cruzou o limite do dia;
- **Olho na validade** — vence dentro da janela (padrão 3 dias, ajustável por produto);
- **Parado no balcão** — perecível sem saída há X dias (padrão 2), antes de dar na vista.

Os alertas **não duplicam** e **se resolvem sozinhos** quando o problema acaba.

### Baixa de estoque

A saída consome primeiro o lote que **vence antes** (FIFO por validade), para o
mais velho não estragar na prateleira. O sistema recusa baixa maior que o saldo.

## Casos de uso da entrevista (critérios de aceitação)

Cada um tem teste automatizado em `tests/test_casos_de_uso.py`:

| # | Caso | Teste |
|---|---|---|
| 1 | Contrafilé com 2 kg: crítico na sexta, tranquilo na segunda | `test_caso1_contrafile_critico_na_sexta_tranquilo_na_segunda` |
| 1b | Véspera de feriado usa o limite de pico | `test_caso1_vespera_de_feriado_usa_limite_de_pico` |
| 2 | Carne parada 2 dias no balcão vira risco de perda | `test_caso2_carne_parada_dois_dias_gera_aviso_de_risco` |
| 3 | Sexta: carne, carvão e cerveja entram na lista de compras | `test_caso3_lista_de_compras_da_sexta_traz_os_itens_do_fim_de_semana` |
| 4 | Perda por vencimento entra sozinha no relatório do mês | `test_caso4_perda_por_vencimento_entra_no_relatorio_do_mes` |
| 5 | Aviso de bebida vai só para o sobrinho | `test_caso5_alerta_de_bebida_vai_so_para_o_responsavel` |

### Demonstrando o cenário de sexta-feira

O painel e o resumo aceitam uma data simulada, sem mexer no banco:

```
http://localhost:5000/           ?dia=2026-09-07   (segunda: contrafilé tranquilo)
http://localhost:5000/           ?dia=2026-09-11   (sexta:   contrafilé crítico)
http://localhost:5000/resumo     ?dia=2026-09-11   (painel consolidado da demo)
```

## Telas

| Rota | O que faz | Quem acessa |
|---|---|---|
| `/` | Painel com semáforo e avisos | todos |
| `/resumo` | Painel consolidado (Módulo 4) | todos |
| `/produtos/` | Cadastro de produtos e limites | admin/operador edita |
| `/estoque/entrada` | Chegou mercadoria (cria lote + validade) | admin/operador |
| `/estoque/saida` | Saiu / vendeu | todos menos visitante |
| `/estoque/perda` | Perdeu, com motivo | todos menos visitante |
| `/estoque/validade` | Vai vencer e parado no balcão | todos |
| `/alertas/` | Meus avisos (filtrados por responsável) | todos |
| `/compras/` | Lista de compras sugerida | todos |
| `/relatorios/perdas` | Quanto perdeu, em R$ e unidades | todos |
| `/usuarios/` | Pessoas da loja e feriados | só admin |

## Telegram

Crie um bot no `@BotFather`, coloque o token em `TELEGRAM_BOT_TOKEN` no `.env` e
preencha o **ID do chat** de cada pessoa no cadastro dela. Sem token, o sistema
continua funcionando normalmente — os avisos ficam só nas telas.

## Testes

```bash
pip install -r requirements-dev.txt
pytest -q          # 40 testes, rodando contra PostgreSQL
```

Os testes usam o banco `mercadinho_test` (`TEST_DATABASE_URL`), recriado a cada teste.

## Estrutura

```
mercadinho/
  app/
    models.py            entidades e vocabulário do domínio
    services/
      estoque.py         saldo, semáforo, limite do dia, entradas e baixas
      alertas.py         motor de alertas e lista de compras
      relatorios.py      perdas e visão consolidada
      notificador.py     envio pelo Telegram (com fallback)
    blueprints/          rotas por assunto
    templates/           telas Jinja2 + Bootstrap
    static/              CSS, JS e Bootstrap local
  seed.py                cria as tabelas e popula a demonstração
  tests/                 40 testes (casos de uso, estoque, alertas, telas)
```

## Fora do escopo deste MVP

Conforme combinado, **não** entram agora: previsão de demanda sazonal avançada,
integração com PDV, gestão de fornecedores, compras consignadas, fluxo de caixa
e reconhecimento de produto por foto.

## Próximos passos sugeridos

- Agendador (cron) para conferir os alertas de madrugada, além da conferência ao abrir a tela
- Migrações com Flask-Migrate no lugar do `create_all` do seed
- Histórico de vendas para sugerir a quantidade de compra pelo consumo real
