-- One sandbox app, one enrolled owner. No existing ledger objects are changed.
CREATE SCHEMA flowpilot_hooks;
REVOKE ALL ON SCHEMA flowpilot_hooks FROM PUBLIC, anon, authenticated, service_role;
CREATE ROLE flowpilot_ingress NOLOGIN NOINHERIT NOBYPASSRLS;
GRANT USAGE ON SCHEMA flowpilot_hooks TO flowpilot_ingress, flowpilot_worker;

CREATE TABLE flowpilot_hooks.route (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    tenant text NOT NULL,
    actor text NOT NULL
);
-- Fail closed if there is no unique original sandbox operator.
DO $$
DECLARE
    binding record;
BEGIN
    SELECT DISTINCT w.tenant, w.actor INTO STRICT binding
    FROM flowpilot.workflows w JOIN flowpilot.tenant_logins t USING (tenant)
    WHERE t.login='flowpilot_tenant_a' AND w.status='PROVIDER_DRAFT_CREATED';
    INSERT INTO flowpilot_hooks.route(tenant,actor) VALUES (binding.tenant,binding.actor);
END $$;

CREATE TABLE flowpilot_hooks.receipts (
    tenant text NOT NULL,
    actor text NOT NULL,
    event_id text NOT NULL CHECK (event_id ~ '^[A-Za-z0-9-]{1,100}$'),
    kind text NOT NULL CHECK (kind IN ('INVOICING.INVOICE.CREATED','INVOICING.INVOICE.UPDATED')),
    operation text NOT NULL CHECK (operation ~ '^[0-9a-f]{32}$'),
    invoice_id text NOT NULL CHECK (invoice_id ~ '^INV2-[A-Z0-9-]{19}$'),
    received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    processed_at timestamptz,
    outcome text CHECK (outcome IN ('confirmed','unmatched','closed')),
    CHECK ((processed_at IS NULL) = (outcome IS NULL)),
    PRIMARY KEY (tenant,actor,event_id)
);
CREATE INDEX pending_receipts ON flowpilot_hooks.receipts(tenant,actor,received_at)
    WHERE processed_at IS NULL;
REVOKE ALL ON ALL TABLES IN SCHEMA flowpilot_hooks FROM PUBLIC, anon, authenticated, service_role;
ALTER TABLE flowpilot_hooks.route ENABLE ROW LEVEL SECURITY;
ALTER TABLE flowpilot_hooks.route FORCE ROW LEVEL SECURITY;
ALTER TABLE flowpilot_hooks.receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE flowpilot_hooks.receipts FORCE ROW LEVEL SECURITY;

CREATE POLICY ingress_route ON flowpilot_hooks.route FOR SELECT TO flowpilot_ingress USING (current_user = 'flowpilot_ingress');
CREATE POLICY ingress_only ON flowpilot_hooks.receipts FOR INSERT TO flowpilot_ingress
    WITH CHECK ((tenant,actor) IN (SELECT tenant,actor FROM flowpilot_hooks.route));
GRANT SELECT ON flowpilot_hooks.route TO flowpilot_ingress;
GRANT INSERT (tenant,actor,event_id,kind,operation,invoice_id) ON flowpilot_hooks.receipts TO flowpilot_ingress;

CREATE POLICY process_own ON flowpilot_hooks.receipts TO flowpilot_worker USING (
    tenant = (SELECT current_setting('flowpilot.tenant',true))
    AND actor = (SELECT current_setting('flowpilot.actor',true))
    AND tenant IN (SELECT tenant FROM flowpilot.tenant_logins WHERE login=session_user)
);
GRANT SELECT, UPDATE (processed_at,outcome) ON flowpilot_hooks.receipts TO flowpilot_worker;

CREATE FUNCTION flowpilot_hooks.finish_once() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF OLD.processed_at IS NOT NULL OR NEW.outcome IS NULL THEN
        RAISE EXCEPTION 'Receipt already closed or missing outcome';
    END IF;
    NEW.processed_at := clock_timestamp();
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION flowpilot_hooks.finish_once() FROM PUBLIC, anon, authenticated, service_role;
CREATE TRIGGER immutable_result BEFORE UPDATE ON flowpilot_hooks.receipts
    FOR EACH ROW EXECUTE FUNCTION flowpilot_hooks.finish_once();
