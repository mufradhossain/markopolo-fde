-- The whole schema in one file. app/db/__init__.py applies it at start-up, inside a
-- transaction, and records the file name in schema_migrations, so it runs exactly once
-- per database. A change to the schema is a new file, never an edit to this one.
--
-- Two roles, one login. The service logs in as the owner (the account Compose creates),
-- but every request connection switches itself to svc (see app/db/__init__.py). svc owns
-- nothing, so the row-level security policies below apply to it. A query that forgets
-- its brand or customer filter returns nothing instead of everything.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'svc') THEN
        CREATE ROLE svc NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
    END IF;
END
$$;

-- ---------------------------------------------------------------- bookkeeping
-- schema_migrations is created by the migration runner (app/db/__init__.py) before the
-- first file runs, so it is not created here.

CREATE TABLE tenants (
    tenant text PRIMARY KEY,
    name text NOT NULL
);

-- Immutable. A change to a policy is a new row with a later effective date.
CREATE TABLE policy_versions (
    tenant text NOT NULL REFERENCES tenants (tenant),
    version int NOT NULL CHECK (version >= 1),
    effective_on date NOT NULL,
    sha256 text NOT NULL,
    title text NOT NULL,
    text text NOT NULL,
    source text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant, version)
);

-- ------------------------------------------------------------------- customers
-- In every table below, `customer` is the sender's phone number, normalised one way
-- (+880, then ten digits), and the pair (tenant, customer) is who is talking. The same
-- order ID exists at several brands and the same person shops at several brands, so
-- neither the order ID nor the phone number alone identifies anything.

CREATE TABLE orders (
    tenant text NOT NULL REFERENCES tenants (tenant),
    order_id text NOT NULL,
    customer text NOT NULL,             -- '' when the export's number could not be read
    item text NOT NULL,
    qty int NOT NULL CHECK (qty > 0),
    total_bdt int NOT NULL,
    order_date date,                    -- NULL when the export's date could not be read
    status text NOT NULL DEFAULT '',    -- '' when the export left it blank
    payment text NOT NULL,
    flags text[] NOT NULL DEFAULT '{}', -- from the cleaning: status_unknown, quarantined, ...
    address text,                       -- set only by an allowed address change
    delivered_at timestamptz,           -- NULL until the client's export carries it
    source_line int NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant, order_id)
);

-- One row per load of the order export, so a restart can see whether the file changed.
CREATE TABLE order_loads (
    load_id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source text NOT NULL,
    sha256 text NOT NULL,
    orders int NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

-- Every inbound message, stored before anything else happens to it.
CREATE TABLE events (
    tenant text NOT NULL REFERENCES tenants (tenant),
    event_id text NOT NULL,
    customer text NOT NULL,
    seq int NOT NULL CHECK (seq >= 1),
    sent_at timestamptz,
    text text NOT NULL,
    content_sha256 text NOT NULL,       -- of sender, seq, sent_at and text together
    received_at timestamptz NOT NULL DEFAULT now(),
    redeliveries int NOT NULL DEFAULT 0,
    state text NOT NULL DEFAULT 'received'
        CHECK (state IN ('received', 'processing', 'decided')),
    decision_id bigint,
    decided_at timestamptz,
    PRIMARY KEY (tenant, event_id)
);
-- Not unique on (tenant, customer, seq) on purpose: a second event that claims a seq
-- already used is kept, so that what was done with it can be audited (app/core/events.py).
CREATE INDEX events_in_order ON events (tenant, customer, seq);
CREATE INDEX events_undecided ON events (received_at) WHERE decision_id IS NULL;

CREATE TABLE conversations (
    tenant text NOT NULL REFERENCES tenants (tenant),
    customer text NOT NULL,
    last_seq int NOT NULL DEFAULT 0,    -- the highest seq decided in order so far
    lease_token uuid,
    lease_until timestamptz,            -- a lease by time, so a dead process cannot hold it
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant, customer)
);

-- ----------------------------------------------------------------------- audit
-- One row per reply: who or what decided, from which inputs, when, and with what result.
CREATE TABLE decisions (
    decision_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant text NOT NULL REFERENCES tenants (tenant),
    customer text NOT NULL,
    event_id text,
    seq int,
    actor text NOT NULL,                -- rules | model:<id> | human:<id>
    outcome text NOT NULL,              -- answered | asked | acted | refused | handover | stale | duplicate_seq
    reason text NOT NULL,               -- a short code, such as cancel.shipped
    intent text,
    order_id text,
    policy_version int,
    policy_sha256 text,
    flags text[] NOT NULL DEFAULT '{}', -- gap_before, attack_detected, ...
    input_text text NOT NULL DEFAULT '',
    reply text,
    language text,
    details jsonb NOT NULL DEFAULT '{}',
    latency_ms int,
    decided_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX decisions_by_order ON decisions (tenant, order_id);
CREATE INDEX decisions_by_conversation ON decisions (tenant, customer, decision_id);

-- Every effect on an order or request has a row here, under a key the event reproduces
-- exactly. A replay would need the same key twice, which the primary key refuses.
CREATE TABLE actions (
    action_key text PRIMARY KEY,        -- <tenant>/<event_id>/<kind>
    decision_id bigint NOT NULL REFERENCES decisions (decision_id),
    tenant text NOT NULL REFERENCES tenants (tenant),
    customer text NOT NULL,
    order_id text,
    kind text NOT NULL,                 -- cancel | address_change | refund_request | handover
    params jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Created in phase 2; approvals and payouts are built on it in phase 4.
CREATE TABLE refund_requests (
    request_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant text NOT NULL REFERENCES tenants (tenant),
    customer text NOT NULL,
    order_id text NOT NULL,
    amount_bdt int NOT NULL CHECK (amount_bdt > 0),
    state text NOT NULL CHECK (state IN (
        'awaiting_photo', 'pending_approval', 'approved', 'processing', 'succeeded',
        'rejected', 'withdrawn', 'failed_retryable', 'failed_final', 'unknown'
    )),
    reason text NOT NULL,
    decision_id bigint NOT NULL REFERENCES decisions (decision_id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
-- One open request per order, and one successful refund per order ever.
CREATE UNIQUE INDEX refund_one_open_per_order ON refund_requests (tenant, order_id)
    WHERE state NOT IN ('succeeded', 'rejected', 'withdrawn', 'failed_final');
CREATE UNIQUE INDEX refund_one_success_per_order ON refund_requests (tenant, order_id)
    WHERE state = 'succeeded';

CREATE TABLE handovers (
    handover_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant text NOT NULL REFERENCES tenants (tenant),
    customer text NOT NULL,
    reason text NOT NULL,               -- customer_asked | cannot_decide | ...
    state text NOT NULL DEFAULT 'open' CHECK (state IN ('open', 'resolved')),
    context jsonb NOT NULL DEFAULT '{}',-- what the person needs: the open requests, the ask
    decision_id bigint NOT NULL REFERENCES decisions (decision_id),
    created_at timestamptz NOT NULL DEFAULT now(),
    resolved_at timestamptz
);
CREATE UNIQUE INDEX handover_one_open_per_conversation ON handovers (tenant, customer)
    WHERE state = 'open';

-- ---------------------------------------------------------------------- people
-- Approvers. Not customer data: no row-level security, only the grants below.
CREATE TABLE approvers (
    approver_id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text NOT NULL UNIQUE,
    name text NOT NULL,
    password_hash text,                 -- NULL: the account exists but cannot log in
    tenants text[] NOT NULL,
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    token_hash text PRIMARY KEY,        -- the cookie holds the token; only its hash is stored
    approver_id int NOT NULL REFERENCES approvers (approver_id),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL
);
CREATE INDEX sessions_by_approver ON sessions (approver_id);

-- ------------------------------------------------------------------ privileges

GRANT USAGE ON SCHEMA public TO svc;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO svc;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO svc;

-- svc reads what it needs and changes only what a request may change.
REVOKE INSERT, UPDATE, DELETE ON schema_migrations FROM svc;
REVOKE INSERT, UPDATE, DELETE ON tenants FROM svc;
REVOKE INSERT, UPDATE, DELETE ON policy_versions FROM svc;
REVOKE INSERT, UPDATE, DELETE ON order_loads FROM svc;
REVOKE UPDATE, DELETE ON orders FROM svc;             -- cancel and address change are UPDATEs
GRANT UPDATE (status, address, updated_at) ON orders TO svc;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON approvers FROM svc;
GRANT SELECT ON approvers TO svc;
REVOKE UPDATE ON sessions FROM svc;

-- --------------------------------------------------------- row-level security
-- True when the row is inside the scope the transaction set:
--   app.tenants   the brands, comma-separated, that may be read
--   app.customer  one customer's phone number, or empty
--   app.staff     'on' for the approver pages, which see a whole brand
-- A transaction that set none of these sees nothing: the default is to refuse.

CREATE FUNCTION in_scope(brand text, who text) RETURNS boolean
    LANGUAGE sql STABLE AS $$
    SELECT brand = ANY (string_to_array(nullif(current_setting('app.tenants', true), ''), ','))
       AND (
            current_setting('app.staff', true) = 'on'
            OR who = nullif(current_setting('app.customer', true), '')
       )
$$;

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['orders', 'events', 'conversations', 'decisions', 'actions',
                             'refund_requests', 'handovers']
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY customer_scope ON %I TO svc USING (in_scope(tenant, customer))', t);
    END LOOP;

    FOREACH t IN ARRAY ARRAY['tenants', 'policy_versions']
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'CREATE POLICY tenant_scope ON %I TO svc
             USING (tenant = ANY (string_to_array(nullif(current_setting(''app.tenants'', true), ''''), '','')))',
            t
        );
    END LOOP;
END
$$;
