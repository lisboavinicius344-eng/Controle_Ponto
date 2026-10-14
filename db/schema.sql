-- ============================================================
-- Ponto Miro - schema do banco de dados (PostgreSQL)
--
-- Script idempotente: pode ser executado quantas vezes for
-- preciso (CREATE ... IF NOT EXISTS). Aplicar com:
--     python scripts/init_db.py
-- ============================================================

-- ------------------------------------------------------------
-- USUARIOS
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS usuarios (
    id              SERIAL PRIMARY KEY,
    nome            TEXT        NOT NULL,
    email           TEXT        NOT NULL,
    senha           TEXT        NOT NULL,
    tipo            TEXT        NOT NULL,
    ativo           SMALLINT    NOT NULL DEFAULT 1,
    criado_em       TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em   TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS usuarios_email_key
    ON usuarios (LOWER(email));

CREATE INDEX IF NOT EXISTS usuarios_tipo_idx
    ON usuarios (tipo);

-- ------------------------------------------------------------
-- DADOS COMPLEMENTARES DO FUNCIONARIO
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS funcionarios_dados (
    id              SERIAL PRIMARY KEY,
    usuario_id      INTEGER     NOT NULL UNIQUE
                        REFERENCES usuarios (id) ON DELETE CASCADE,
    cpf             TEXT,
    cargo           TEXT,
    setor           TEXT,
    criado_em       TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em   TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ------------------------------------------------------------
-- JORNADAS (modelos de jornada)
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS jornadas (
    id                      SERIAL PRIMARY KEY,
    nome                    TEXT        NOT NULL,
    descricao               TEXT,
    carga_diaria_minutos    INTEGER     NOT NULL DEFAULT 0,
    ativo                   SMALLINT    NOT NULL DEFAULT 1,
    criado_em               TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em           TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ------------------------------------------------------------
-- DIAS / HORARIOS DA JORNADA (dia_semana: 1 = segunda ... 7 = domingo)
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS jornada_dias (
    id                  SERIAL PRIMARY KEY,
    jornada_id          INTEGER     NOT NULL
                            REFERENCES jornadas (id) ON DELETE CASCADE,
    dia_semana          SMALLINT    NOT NULL
                            CHECK (dia_semana BETWEEN 1 AND 7),
    hora_entrada        TIME        NOT NULL,
    hora_saida          TIME        NOT NULL,
    inicio_intervalo    TIME,
    fim_intervalo       TIME,
    ativo               SMALLINT    NOT NULL DEFAULT 1,
    criado_em           TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em       TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS jornada_dias_jornada_idx
    ON jornada_dias (jornada_id);

-- ------------------------------------------------------------
-- VINCULOS FUNCIONARIO <-> JORNADA (com vigencia)
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS usuario_jornadas (
    id              SERIAL PRIMARY KEY,
    usuario_id      INTEGER     NOT NULL
                        REFERENCES usuarios (id) ON DELETE CASCADE,
    jornada_id      INTEGER     NOT NULL
                        REFERENCES jornadas (id) ON DELETE CASCADE,
    data_inicio     DATE        NOT NULL,
    data_fim        DATE,
    criado_em       TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em   TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS usuario_jornadas_usuario_idx
    ON usuario_jornadas (usuario_id);

CREATE INDEX IF NOT EXISTS usuario_jornadas_jornada_idx
    ON usuario_jornadas (jornada_id);

-- ------------------------------------------------------------
-- VINCULOS RESPONSAVEL <-> FUNCIONARIO
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS responsavel_funcionario (
    id              SERIAL PRIMARY KEY,
    responsavel_id  INTEGER     NOT NULL
                        REFERENCES usuarios (id) ON DELETE CASCADE,
    funcionario_id  INTEGER     NOT NULL
                        REFERENCES usuarios (id) ON DELETE CASCADE,
    ativo           SMALLINT    NOT NULL DEFAULT 1,
    criado_em       TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em   TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS responsavel_funcionario_ativo_key
    ON responsavel_funcionario (responsavel_id, funcionario_id)
    WHERE ativo = 1;

CREATE INDEX IF NOT EXISTS responsavel_funcionario_funcionario_idx
    ON responsavel_funcionario (funcionario_id);

-- ------------------------------------------------------------
-- REGISTROS DE PONTO
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS registros_ponto (
    id              SERIAL PRIMARY KEY,
    usuario_id      INTEGER     NOT NULL
                        REFERENCES usuarios (id) ON DELETE CASCADE,
    tipo            TEXT        NOT NULL,
    registrado_em   TIMESTAMP   NOT NULL,
    observacao      TEXT,
    criado_em       TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS registros_ponto_usuario_data_idx
    ON registros_ponto (usuario_id, registrado_em);

-- ------------------------------------------------------------
-- JUSTIFICATIVAS
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS justificativas (
    id                  SERIAL PRIMARY KEY,
    usuario_id          INTEGER     NOT NULL
                            REFERENCES usuarios (id) ON DELETE CASCADE,
    data_referencia     DATE        NOT NULL,
    tipo                TEXT        NOT NULL,
    descricao           TEXT        NOT NULL,
    status              TEXT        NOT NULL DEFAULT 'pendente',
    observacao_analise  TEXT,
    analisado_por       INTEGER     REFERENCES usuarios (id),
    analisado_em        TIMESTAMP,
    criado_em           TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em       TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS justificativas_usuario_idx
    ON justificativas (usuario_id);

CREATE INDEX IF NOT EXISTS justificativas_status_idx
    ON justificativas (status);

-- ------------------------------------------------------------
-- RECUPERACAO DE SENHA
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS recuperacao_senha (
    id              SERIAL PRIMARY KEY,
    usuario_id      INTEGER     NOT NULL
                        REFERENCES usuarios (id) ON DELETE CASCADE,
    token           TEXT        NOT NULL,
    expira_em       TIMESTAMP   NOT NULL,
    usado           SMALLINT    NOT NULL DEFAULT 0,
    criado_em       TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS recuperacao_senha_token_key
    ON recuperacao_senha (token);

CREATE INDEX IF NOT EXISTS recuperacao_senha_usuario_idx
    ON recuperacao_senha (usuario_id);

-- ------------------------------------------------------------
-- AUDITORIA
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS auditoria (
    id                  SERIAL PRIMARY KEY,
    usuario_id          INTEGER     REFERENCES usuarios (id) ON DELETE SET NULL,
    acao                TEXT        NOT NULL,
    tabela              TEXT,
    registro_id         INTEGER,
    dados_anteriores    TEXT,
    dados_novos         TEXT,
    descricao           TEXT,
    criado_em           TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS auditoria_usuario_idx
    ON auditoria (usuario_id);

CREATE INDEX IF NOT EXISTS auditoria_criado_em_idx
    ON auditoria (criado_em DESC);
