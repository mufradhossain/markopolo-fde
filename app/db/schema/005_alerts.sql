-- One open alert per problem. The monitor finds the same problem again every half minute.
ALTER TABLE alerts ADD COLUMN resolved_by text;
CREATE UNIQUE INDEX alerts_one_open ON alerts (tenant, kind, coalesce(request_id, 0))
    WHERE resolved_at IS NULL;
CREATE INDEX decisions_by_time ON decisions (tenant, decided_at);
