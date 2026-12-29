CREATE EXTENSION IF NOT EXISTS btree_gist;

-- Rates change over time. The exclusion constraint makes two overlapping rates
-- for the same chapter impossible, so an assessment always has one answer.
CREATE TABLE tariffs (
    chapter    char(2)   NOT NULL CHECK (chapter ~ '^[0-9]{2}$'),
    rate_bps   integer   NOT NULL CHECK (rate_bps BETWEEN 0 AND 10000),
    valid      daterange NOT NULL DEFAULT daterange(CURRENT_DATE, NULL),
    EXCLUDE USING gist (chapter WITH =, valid WITH &&)
);

CREATE TABLE restricted_chapters (
    chapter char(2) PRIMARY KEY,
    reason  text    NOT NULL
);

CREATE TABLE declarations (
    id              uuid        PRIMARY KEY,
    idempotency_key text        NOT NULL UNIQUE,
    request_hash    char(64)    NOT NULL,
    reference       text        NOT NULL,
    origin_country  char(2)     NOT NULL,
    status          text        NOT NULL DEFAULT 'RECEIVED'
                    CHECK (status IN ('RECEIVED', 'RELEASED', 'HELD', 'SEIZED')),
    channel         text        CHECK (channel IN ('GREEN', 'YELLOW', 'RED')),
    value_cents     bigint      NOT NULL CHECK (value_cents > 0),
    duty_cents      bigint      CHECK (duty_cents >= 0),
    vat_cents       bigint      CHECK (vat_cents >= 0),
    reasons         text[]      NOT NULL DEFAULT '{}',
    created_at      timestamptz NOT NULL DEFAULT now(),
    assessed_at     timestamptz,
    -- A declaration has either all of its assessment or none of it.
    CHECK ((status = 'RECEIVED') = (assessed_at IS NULL)),
    CHECK ((assessed_at IS NULL) = (channel IS NULL)),
    CHECK ((assessed_at IS NULL) = (duty_cents IS NULL)),
    CHECK ((assessed_at IS NULL) = (vat_cents IS NULL))
);
CREATE INDEX declarations_newest ON declarations (created_at DESC);
CREATE INDEX declarations_status_newest ON declarations (status, created_at DESC);

CREATE TABLE declaration_items (
    declaration_id   uuid     NOT NULL REFERENCES declarations ON DELETE CASCADE,
    position         smallint NOT NULL,
    hs_code          char(6)  NOT NULL,
    description      text     NOT NULL,
    quantity         integer  NOT NULL CHECK (quantity > 0),
    unit_value_cents bigint   NOT NULL CHECK (unit_value_cents > 0),
    PRIMARY KEY (declaration_id, position)
);

CREATE TABLE declaration_events (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    declaration_id uuid        NOT NULL REFERENCES declarations ON DELETE CASCADE,
    status         text        NOT NULL,
    note           text,
    at             timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX declaration_events_by_declaration ON declaration_events (declaration_id, id);

-- Transactional outbox: written in the same transaction as the declaration.
CREATE TABLE outbox (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    declaration_id uuid        NOT NULL REFERENCES declarations ON DELETE CASCADE,
    created_at     timestamptz NOT NULL DEFAULT now(),
    published_at   timestamptz
);
CREATE INDEX outbox_pending ON outbox (id) WHERE published_at IS NULL;
