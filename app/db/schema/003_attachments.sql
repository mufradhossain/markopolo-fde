-- Photos and voice notes a customer sent, and what a model made of them.

CREATE TABLE attachments (
    attachment_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant text NOT NULL,
    event_id text NOT NULL,
    customer text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('image', 'audio')),
    mime text NOT NULL,                 -- read from the bytes, not from what the sender said
    sha256 text NOT NULL,
    bytes bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant, event_id) REFERENCES events (tenant, event_id)
);
CREATE INDEX attachments_by_event ON attachments (tenant, event_id);

ALTER TABLE refund_requests
    ADD COLUMN photo_id bigint REFERENCES attachments (attachment_id),
    ADD COLUMN photo_check jsonb,       -- the model's opinion, for the approver
    ADD COLUMN photo_tries int NOT NULL DEFAULT 0;

GRANT SELECT, INSERT ON attachments TO svc;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO svc;
ALTER TABLE attachments ENABLE ROW LEVEL SECURITY;
CREATE POLICY customer_scope ON attachments TO svc USING (in_scope(tenant, customer));

-- A customer's message may not update a refund request (002_money.sql), and that stays so.
-- This is the one exception, and it can do one thing: put the customer's own photo on the
-- customer's own open request, and send that request to a person. It cannot approve.
CREATE FUNCTION photo_received(request bigint, photo bigint, opinion jsonb, enough boolean)
RETURNS text LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
    UPDATE refund_requests r
       SET photo_id = photo,
           photo_check = opinion,
           photo_tries = r.photo_tries + 1,
           state = CASE WHEN enough THEN 'pending_approval' ELSE r.state END,
           updated_at = now()
     WHERE r.request_id = request
       AND r.state IN ('awaiting_photo', 'pending_approval')
       AND in_scope(r.tenant, r.customer)
       AND EXISTS (SELECT 1 FROM attachments a
                    WHERE a.attachment_id = photo AND a.kind = 'image'
                      AND a.tenant = r.tenant AND a.customer = r.customer)
    RETURNING r.state
$$;
REVOKE ALL ON FUNCTION photo_received(bigint, bigint, jsonb, boolean) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION photo_received(bigint, bigint, jsonb, boolean) TO svc;
