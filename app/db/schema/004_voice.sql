-- What was heard in a voice note, kept so that a retry does not pay to listen again.
ALTER TABLE attachments ADD COLUMN heard jsonb;
GRANT UPDATE (heard) ON attachments TO svc;
