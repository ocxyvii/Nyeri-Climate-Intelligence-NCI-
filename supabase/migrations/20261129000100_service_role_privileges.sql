-- ---------------------------------------------------------------------------
-- NCI 0013 — Service-role privileges
--
-- Supabase's service_role bypasses Row Level Security, but it still needs SQL
-- grants. Hosted Supabase normally supplies these through project default
-- privileges; a plain PostgreSQL bootstrap (scripts/verify-schema.sh) does not.
-- This migration makes both environments behave the same and covers tables
-- created by later migrations through ALTER DEFAULT PRIVILEGES.
--
-- The service_role key remains server-only. This does not grant anon or
-- authenticated anything new, and it does not disable RLS.
-- ---------------------------------------------------------------------------

begin;

grant usage on schema public to service_role;
grant select, insert, update, delete on all tables in schema public to service_role;
grant usage, select on all sequences in schema public to service_role;

alter default privileges in schema public
  grant select, insert, update, delete on tables to service_role;
alter default privileges in schema public
  grant usage, select on sequences to service_role;

commit;
