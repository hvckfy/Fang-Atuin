-- Execute as database administrator on a fresh migrated database.
-- Provision fang_sync separately with a private SCRAM credential.
BEGIN;
CREATE SCHEMA sync_private;
REVOKE ALL ON SCHEMA sync_private FROM PUBLIC;
CREATE TABLE sync_private.sessions (
    digest bytea PRIMARY KEY CHECK (octet_length(digest)=32),
    user_id bigint NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    issued_at timestamptz NOT NULL DEFAULT current_timestamp,
    expires_at timestamptz NOT NULL DEFAULT current_timestamp + interval '30 days'
);
CREATE INDEX session_account ON sync_private.sessions(user_id,expires_at);
GRANT USAGE ON SCHEMA public,sync_private TO fang_sync;
GRANT SELECT, INSERT, DELETE ON sync_private.sessions TO fang_sync;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.users,public.store TO fang_sync;
GRANT SELECT, DELETE ON public.history TO fang_sync;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO fang_sync;
ALTER ROLE fang_sync SET statement_timeout='5s';
ALTER ROLE fang_sync SET idle_in_transaction_session_timeout='15s';
COMMIT;
