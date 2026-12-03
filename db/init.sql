-- Esquema e semente compartilhados pelos três servidores (ADR 0002: um só dono do esquema).
-- A semente é determinística; os valores estão em docs/contrato-api.md.
CREATE TABLE itens (
    id             BIGSERIAL    PRIMARY KEY,
    nome           VARCHAR(255) NOT NULL,
    categoria      VARCHAR(50)  NOT NULL,
    preco_centavos BIGINT       NOT NULL,
    estoque        INTEGER      NOT NULL
);

INSERT INTO itens (id, nome, categoria, preco_centavos, estoque)
SELECT i,
       'item-' || lpad(i::text, 6, '0'),
       'cat-' || lpad((i % 20)::text, 2, '0'),
       (i * 7919) % 100000,
       (i * 31) % 500
FROM generate_series(1, 100000) AS i;

SELECT setval('itens_id_seq', (SELECT max(id) FROM itens));

CREATE INDEX itens_categoria_id ON itens (categoria, id);

ANALYZE itens;
