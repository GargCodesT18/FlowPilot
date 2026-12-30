BEGIN;

CREATE ROLE flowpilot_worker NOLOGIN NOBYPASSRLS;
CREATE SCHEMA flowpilot;
REVOKE ALL ON SCHEMA flowpilot FROM PUBLIC, anon, authenticated, service_role;
GRANT USAGE ON SCHEMA flowpilot TO flowpilot_worker;

-- Provision one non-owner login per tenant separately. Only the migration
-- owner can enroll a login. Session settings alone cannot switch tenants.
CREATE TABLE flowpilot.tenant_logins (
    login name PRIMARY KEY,
    tenant text NOT NULL
);
ALTER TABLE flowpilot.tenant_logins ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_login ON flowpilot.tenant_logins FOR SELECT TO flowpilot_worker
    USING (login = session_user);

CREATE TABLE flowpilot.workflows (
    id text PRIMARY KEY,
    tenant text NOT NULL,
    actor text NOT NULL,
    proposal text UNIQUE NOT NULL,
    payload text NOT NULL,
    created bigint NOT NULL,
    expires bigint NOT NULL CHECK (expires > created AND expires <= created + 86400),
    operation text UNIQUE NOT NULL,
    digest text NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
    status text NOT NULL CHECK (status IN (
        'PROPOSED','APPROVED','REJECTED','EXPIRED','EXECUTING','UNKNOWN',
        'FAILED','MOCK_DRAFT_CREATED','PROVIDER_DRAFT_CREATED')),
    provider_id text UNIQUE,
    provider_status text CHECK (provider_status = 'DRAFT'),
    UNIQUE (tenant,actor,id),
    CHECK ((status = 'PROVIDER_DRAFT_CREATED') = (provider_status IS NOT NULL)),
    CHECK (status NOT IN ('PROVIDER_DRAFT_CREATED','MOCK_DRAFT_CREATED') OR provider_id IS NOT NULL)
);

CREATE TABLE flowpilot.events (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workflow text NOT NULL,
    tenant text NOT NULL,
    actor text NOT NULL,
    event text NOT NULL CHECK (event IN (
        'PROPOSED','APPROVED','REJECTED','EXPIRED','EXECUTING','UNKNOWN',
        'FAILED','MOCK_DRAFT_CREATED','PROVIDER_DRAFT_CREATED')),
    digest text NOT NULL,
    recorded bigint NOT NULL,
    http_status smallint CHECK (http_status BETWEEN 100 AND 599),
    UNIQUE (workflow,event),
    FOREIGN KEY (tenant,actor,workflow) REFERENCES flowpilot.workflows (tenant,actor,id)
);

-- PostgreSQL applies USING to new rows too when WITH CHECK is omitted.
ALTER TABLE flowpilot.workflows ENABLE ROW LEVEL SECURITY;
ALTER TABLE flowpilot.workflows FORCE ROW LEVEL SECURITY;
CREATE POLICY scoped_workflows ON flowpilot.workflows TO flowpilot_worker USING (
    tenant = current_setting('flowpilot.tenant',true)
    AND actor = current_setting('flowpilot.actor',true)
    AND tenant IN (SELECT tenant FROM flowpilot.tenant_logins WHERE login = session_user)
);
ALTER TABLE flowpilot.events ENABLE ROW LEVEL SECURITY;
ALTER TABLE flowpilot.events FORCE ROW LEVEL SECURITY;
CREATE POLICY scoped_events ON flowpilot.events TO flowpilot_worker USING (
    tenant = current_setting('flowpilot.tenant',true)
    AND actor = current_setting('flowpilot.actor',true)
    AND tenant IN (SELECT tenant FROM flowpilot.tenant_logins WHERE login = session_user)
);

REVOKE ALL ON ALL TABLES IN SCHEMA flowpilot FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT ON flowpilot.tenant_logins TO flowpilot_worker;
GRANT SELECT, INSERT ON flowpilot.workflows, flowpilot.events TO flowpilot_worker;
GRANT UPDATE (status,provider_id,provider_status) ON flowpilot.workflows TO flowpilot_worker;

COMMIT;
