-- Emergency containment only, separately approved. Stop receiver and worker first.
-- Preserve the queue, deduplication keys and all financial evidence.
BEGIN;
ALTER ROLE flowpilot_ingress NOLOGIN;
REVOKE USAGE ON SCHEMA flowpilot_hooks FROM flowpilot_ingress, flowpilot_worker;
REVOKE SELECT ON flowpilot_hooks.route FROM flowpilot_ingress;
REVOKE INSERT (tenant,actor,event_id,kind,operation,invoice_id) ON flowpilot_hooks.receipts FROM flowpilot_ingress;
REVOKE SELECT, UPDATE (processed_at,outcome) ON flowpilot_hooks.receipts FROM flowpilot_worker;
COMMIT;
