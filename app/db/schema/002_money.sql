-- Approvals, payouts and their trail, alerts, and policy versions added by staff.

ALTER TABLE refund_requests
    ADD COLUMN decided_by text,             -- human:<approver id>
    ADD COLUMN decided_name text,
    ADD COLUMN decided_at timestamptz,
    ADD COLUMN decision_note text NOT NULL DEFAULT '',
    ADD COLUMN photo_seen boolean NOT NULL DEFAULT false,
    ADD COLUMN sends int NOT NULL DEFAULT 0,        -- payment calls that failed for certain
    ADD COLUMN next_at timestamptz,                 -- when the worker may look at it again
    ADD COLUMN unknown_since timestamptz,           -- a call went out and nobody saw the answer
    ADD COLUMN lease_token uuid,
    ADD COLUMN lease_until timestamptz,
    ADD COLUMN provider_refund_id text;
CREATE INDEX refund_due ON refund_requests (next_at)
    WHERE state IN ('approved', 'processing', 'failed_retryable', 'unknown');

-- Every call to the payment provider. 'send' rows are written before the call goes out,
-- so a process killed in the middle leaves proof that it may have been sent.
CREATE TABLE refund_attempts (
    attempt_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id bigint NOT NULL REFERENCES refund_requests (request_id),
    tenant text NOT NULL REFERENCES tenants (tenant),
    kind text NOT NULL CHECK (kind IN ('check', 'send')),
    result text NOT NULL DEFAULT 'started',
    http_status int,
    latency_ms int,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX attempts_by_request ON refund_attempts (request_id, attempt_id);

CREATE TABLE alerts (
    alert_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant text NOT NULL REFERENCES tenants (tenant),
    kind text NOT NULL,
    message text NOT NULL,
    request_id bigint REFERENCES refund_requests (request_id),
    created_at timestamptz NOT NULL DEFAULT now(),
    resolved_at timestamptz
);

ALTER TABLE policy_versions ADD COLUMN created_by text NOT NULL DEFAULT 'seed';

GRANT SELECT, INSERT, UPDATE ON refund_attempts, alerts TO svc;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO svc;
GRANT INSERT ON policy_versions TO svc;

-- A customer's message can open a request. It can never approve one, pay one or change
-- a policy: these need a staff scope, whatever the query says.
CREATE FUNCTION is_staff() RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT coalesce(current_setting('app.staff', true), '') = 'on'
$$;
CREATE POLICY staff_changes ON refund_requests AS RESTRICTIVE FOR UPDATE TO svc USING (is_staff());
CREATE POLICY staff_uploads ON policy_versions AS RESTRICTIVE FOR INSERT TO svc
    WITH CHECK (is_staff());
ALTER TABLE refund_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE alerts ENABLE ROW LEVEL SECURITY;
CREATE POLICY staff_scope ON refund_attempts TO svc USING (is_staff() AND in_scope(tenant, ''));
CREATE POLICY staff_scope ON alerts TO svc USING (is_staff() AND in_scope(tenant, ''));
