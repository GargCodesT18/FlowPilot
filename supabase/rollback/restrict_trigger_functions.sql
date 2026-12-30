-- Restricted to the reviewed instance. Restores prior default effective grants.
BEGIN;
ALTER FUNCTION paypilot.paypilot_deny_mutation() RESET search_path;
GRANT EXECUTE ON FUNCTION public.rls_auto_enable() TO PUBLIC;
COMMIT;
