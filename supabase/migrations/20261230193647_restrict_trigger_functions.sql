-- Existing Supabase installations may also have these legacy triggers.
DO $fix$
BEGIN
  IF to_regprocedure('paypilot.paypilot_deny_mutation()') IS NOT NULL THEN
    ALTER FUNCTION paypilot.paypilot_deny_mutation() SET search_path = pg_catalog;
  END IF;
  IF to_regprocedure('public.rls_auto_enable()') IS NOT NULL THEN
    REVOKE EXECUTE ON FUNCTION public.rls_auto_enable() FROM PUBLIC, anon, authenticated;
  END IF;
END
$fix$;
