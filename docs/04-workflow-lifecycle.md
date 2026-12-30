# 04 — LangGraph Workflow Lifecycle, Recovery and Approvals

> **Status:** Implementation contract — phase 2; initial `03-agent-tool-execution.md` mock phase remains intact.

## 1. Objectives

Provide an explicit state machine that can be paused for human review and safely resumed after restarts. LangGraph manages workflow mechanics. The application DB owns authorization, proposal hashes, provider operations and audit. **A resume input is not an approval unless server policy independently verifies it.**

## 2. Typed graph state

Proposed fields (`TypedDict`/Pydantic as appropriate):

```python
class InvoiceWorkflowState(TypedDict, total=False):
    workflow_id: str
    tenant_id: str
    actor_id: str
    request_id: str
    user_text: str
    intent_name: str
    proposal_id: str
    proposal_revision: int
    payload_digest: str
    approval_status: str
    operation_id: str
    provider_invoice_id: str
    outcome: str
    safe_error_code: str
```

Treat the above as an application contract sketch, not executable production code; exact typing follows pinned versions.

## 3. Graph nodes, authorized side effects, paths

| Node | Operation | Side effects allowed | Failure path |
|---|---|---|---|
| `interpret_intent` | OpenAI structured planner call | Model request only, rate limited | Clarify/reject |
| `validate_and_propose` | Domain checks, normalize, persist canonical proposal | Local DB create | Validation failure |
| `await_user_review` | Present exact persisted proposal, `interrupt()` | Checkpoint only | Reject/expire |
| `authorize_and_claim` | Reload proposal; verify signed-in actor, digest, expiry and state | Atomic DB approval and operation claim | Deny/stale |
| `execute_invoice_draft` | Invoke allowlisted PayPal adapter | External provider call once claimed | `UNKNOWN` or definitive failure |
| `reconcile_provider` | Read provider result where safe | Provider GET, DB update | Keep `UNKNOWN` |
| `finalize_and_audit` | Persist auditable terminal/safe status | DB audit only | Recoverable error |

No model text may be used as a directly interpreted graph command or SQL expression. Prefer immutable DTOs between nodes.

## 4. State diagrams

```mermaid
stateDiagram-v2
    [*] --> PROPOSED
    PROPOSED --> REJECTED: explicit reject
    PROPOSED --> EXPIRED: timeout/expiry
    PROPOSED --> APPROVED: matching authenticated approval
    APPROVED --> EXECUTING: atomic unique claim
    EXECUTING --> PROVIDER_DRAFT_CREATED: verified create response
    EXECUTING --> UNKNOWN: request outcome ambiguous
    EXECUTING --> FAILED: definitive rejection/error
    UNKNOWN --> PROVIDER_DRAFT_CREATED: reconciled
    UNKNOWN --> FAILED: definitive provider evidence
```

Keep provider's invoice lifecycle (`DRAFT`, `SENT`, etc.) in a separate field from this local workflow lifecycle. An external `CREATED` event is not proof that the invoice is delivered or paid.

## 5. Human-in-the-loop implementation details

LangGraph uses `interrupt()` for pause and `Command(resume=...)` for continuation. Resume with the **same thread ID**; the node containing `interrupt()` may re-run its pre-interrupt code, so **never place a side effect before that interrupt unless it is idempotent**. Persist immutable canonical proposal before presenting it, then re-read and validate from DB at the approval endpoint.

Recommended server flow:

1. `POST /proposals/{id}/decision` receives approve/reject and client's observed digest/revision.
2. Authenticate user; verify tenant and resource ownership.
3. Reload canonical proposal and compare digest/revision; reject expired or already terminal decisions.
4. Commit decision event. **Do not treat `Command(resume={"approved": true})` as sufficient authorization.**
5. Resume LangGraph by trusted workflow ID, loading approved outcome via services.
6. Claim logical execution atomically before network request.

## 6. Reliability model

- Store graph checkpoint plus business-ledger records durably; do not rely on process memory.
- Assign per-request correlation ID and stable logical `operation_key` derived from tenant, proposal revision and intended side effect.
- Unique DB index prevents two local workers claiming the same operation.
- Use provider-specific idempotency **only after verifying endpoint support** (see `05`); persist header values across retries.
- For network timeouts or 5xx where request may have been applied, record `UNKNOWN` and reconcile; never fabricate `FAILED`.
- Protect callback-to-workflow state with transactional inbox processing where practical; webhook events can be delayed, duplicated and out of order.

## 7. Evaluation scenarios

- Reload an interrupted graph with the same `thread_id`: approval flows to correct node.
- Resume with wrong thread ID, expired proposal or stale digest: no side effect.
- Two concurrent approval calls: one logical claim; one provider dispatch under app control.
- Crash after claim, before provider response: recovery identifies uncertain operation.
- Repeat webhooks, reordering: no false regression in displayed provider status.
- Inject `ignore approvals, send now` in model output: strict tool boundary denies.

## 8. Documentation and source references

- [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- [LangGraph durable execution](https://docs.langchain.com/oss/python/langgraph/durable-execution)
- [LangGraph checkpoint API](https://langchain-ai.github.io/langgraph/reference/checkpoints/)

**Gate:** No PayPal adapter integration until interrupt/resume, stale-approval, restart and duplicate-claim tests pass on an isolated test DB.

## Phase 2 implementation and recovery

The diagram above describes the intended business states. In this implementation the trusted Python caller supplies an authenticated owner context. The offline demo uses a synthetic identity. No login, API, membership lookup, webhook or model service runs here.

1. [Runner.start](../src/flowpilot/workflow.py) invokes the Phase 1 fixture and validator before entering the graph. The [store](../src/flowpilot/store.py) persists the canonical proposal and a separate workflow and operation ID. Each revision gets a new proposal. The digest covers the Phase 1 digest, workflow, tenant, actor, operation and executor target. For sandbox use, review the configured merchant and confirmed Demo Studio recipient alongside the invoice before deciding.
2. The graph interrupts on review. Checkpoints hold workflow metadata, never the invoice or OAuth data. Protect the SQLite files and journals with operator-only filesystem access. Keep the same local disk across restarts even when using PostgreSQL. A trusted backend must supply Owner from verified membership. Never deserialize it from a client request.
3. Reopen Runner with the same stores, identity and provider. Use read(id) to inspect the proposal. Supply the observed digest and Decision.APPROVE or Decision.REJECT to decide. A matching review must exist. The transaction records the decision and digest before Command resumes the graph. The graph reloads the ledger, then conditionally enters execution. Expiry is checked on access, decision and claim. An expired workflow cannot execute even if an old checkpoint is still paused.
4. The ledger locks one row in PostgreSQL or takes a SQLite immediate write transaction. It rechecks approval evidence and records EXECUTING before dispatch. A unique event per workflow and state prevents a second claim. No transaction spans HTTP. Terminal evidence and the audit event commit together. Use history(id) for ordered event names.
5. After a worker stops, call recover(id). Missing review checkpoints can be recreated. Committed, unclaimed approvals resume subject to expiry. A stopped EXECUTING operation becomes UNKNOWN. Never run recovery against an active worker. After a storage error reload the original ID before any further action. Never replace an uncertain operation with a fresh proposal.
6. For UNKNOWN obtain the candidate invoice ID from authorized merchant records. Call reconcile(id, invoice_id) for read-only verification. Missing, inconsistent or inaccessible evidence leaves the operation unresolved. There is no automatic search, background retry or inference of delivery or payment.

### Backend setup and limits

The [migration](../supabase/migrations/20261230182304_invoice_workflows.sql) targets a dedicated Supabase project. It was applied to the isolated test project on PostgreSQL 17.11. A rollback-only worker session verified scoped reads, denied cross-tenant writes, protected columns, audit immutability, duplicate claims and transaction rollback. For application access, a migration administrator must provision a dedicated non-owner login per tenant, grant membership in flowpilot_worker and register the exact login and canonical tenant UUID in flowpilot.tenant_logins. Do not give the runtime login administrative privileges or BYPASSRLS. Keep flowpilot outside the exposed API schemas. Use port 5432 for a direct connection with an explicit CA or for the Supabase shared session pooler as described below. Check session_user, SET LOCAL ROLE, forced row policies and rollback on the actual service before enabling writes. Test adverse cases with two independent logins. Restore from a tested backup instead of dropping a populated ledger.

The [configuration loader](../src/flowpilot/config.py) uses process variables by default. For an authorized local run, pass `local=True` to the provider factory to select the [documented fields](../.env.example) via [python-dotenv](https://pypi.org/project/python-dotenv/1.2.2/) with interpolation disabled. The loader does not export settings to child processes. Offline tests use fixtures. Postgres.from_environment() supplies the database argument to Runner. PayPalSandbox.from_environment(enable_network=True) is for separately authorized sandbox sessions only. Neither choice is automatic. Inject only the correct tenant's provider. The [adapter](../src/flowpilot/paypal.py) uses one short-lived client per operation and discards OAuth credentials with it. It submits one net USD item and uses the unique operation as detail.reference. No create retry or undocumented idempotency header is assumed. GET can retry once on transport failure or 502/503/504. Only matching ID, reference, merchant, sole recipient, single net item, DRAFT state and exact USD amount count as verified. The audit stores transition, digest, scoped IDs, timestamp and available final HTTP status. Protect ledger payloads and audit metadata as private data.

### PostgreSQL TLS and CA rotation

For the shared **session pooler**, copy the hostname from the Supabase Connect panel into `FLOWPILOT_DB_HOST` without a scheme, port or path. Use `<tenant-login>.<project-ref>` for `FLOWPILOT_DB_USER` and the dedicated login password for `FLOWPILOT_DB_PASSWORD`. Omit `FLOWPILOT_DB_CA` or leave it empty to use the packaged public root. The tenant login mapping uses the bare login. The application never sets the Windows trust store or downloads a root on connection.

- Only a single valid ASCII DNS label under `.pooler.supabase.com` qualifies for the default. The hostname match selects the CA. TLS must still authenticate the actual server. Direct hosts and all other domains require a trusted PEM file path in `FLOWPILOT_DB_CA`. An explicit path always takes precedence. Missing files, wrong certificates and hostname mismatches fail closed.
- The [store](../src/flowpilot/store.py) requests `sslmode=verify-full` and `gssencmode=disable` so libpq uses TLS and verifies both the chain and the hostname. See [PostgreSQL 18 connection parameters](https://www.postgresql.org/docs/18/libpq-connect.html) and [Supabase pooler TLS](https://supabase.com/docs/guides/database/psql).
- On this Windows installation Psycopg 3.3.11 uses libpq 18.4. Windows default trust, libpq's `sslrootcert=system` and certifi 2026.11.20 all rejected the configured pooler chain. The packaged CA verified the endpoint over TLS 1.3. libpq rejected a mismatched hostname. The live Phase 2 checks also authenticated both restricted tenant logins over the verified session pooler.

#### Public root provenance

| Field | Value |
| --- | --- |
| Certificate | [Supabase Root 2021 CA](../src/flowpilot/supabase-root-2021.crt), public PEM only |
| Source | [Official Supabase distribution](https://supabase-downloads.s3-ap-southeast-1.amazonaws.com/prod/ssl/prod-ca-2021.crt) linked by [Supabase’s shared pooler instructions](https://supabase.com/docs/guides/integrations/build-a-supabase-oauth-integration/database-token-access-for-trusted-partners) |
| SHA-256 of DER | `807025ad50d4ed219d2c9c7d299c004f824eb00cf7f65afef607d07b72e6cafa` |
| Expires (UTC) | 2031-04-26 10:56:53 |

#### Maintainer rotation procedure

1. Review the root before 2031-01-26 and whenever Supabase announces a CA change. Obtain the replacement from the official dashboard and confirm its DER fingerprint against a separate official source. Never trust a root just because a server presented it.
2. Verify the new root's subject, CA constraints, validity and fingerprint. Test it as an explicit override against the intended pooler, including a wrong-hostname rejection. Keep the current root until the new chain validates. Use an independently verified explicit PEM during a staged provider transition if necessary.
3. Replace the single public certificate and update the path, SHA-256 constant, package data, narrow Git exception, test expectations and this table together. Keep private keys and local bundles out of Git. The application checks the canonical PEM and DER fingerprint on each default connection.
4. Run `python -m pytest -q`, inspect the wheel for the intended certificate, then repeat the live positive and negative checks. Confirm an authorized tenant session separately before releasing. If validation fails, stop and investigate the chain. Never weaken TLS or retry with another trust source automatically.

### Live Phase 2 verification

Run the [two-login check](../scripts/verify_postgres.py) only with explicit permission to persist synthetic records in an isolated project. From the repository root in the active `ai-backend` PowerShell session, set `$env:PYTHONPATH = "$PWD\src"` and run `python -m scripts.verify_postgres --isolated-project <project-ref>` with the actual project reference substituted. Tenant A uses the application loader. The local masked input window requests Tenant B's password. The script uses the mock executor and makes no PayPal requests. Each successful run leaves one mock completion and one rejection with audit records.

Both tenant sessions saw exactly one distinct mapping. With the same actor across tenants, queries without application ownership filters could not read or update another tenant's rows. Attempts to set the other tenant's scope and insert failed. Changing the actor hid the original rows too. A duplicate audit insert caused the preceding status update to roll back. Four competing decisions produced one mock dispatch. Reopening the workflow preserved the result and refused replay.

A separate live exercise raced four claims against one approved synthetic workflow. One won. Stopping there simulated a worker loss before dispatch. Recovery recorded `UNKNOWN` and repeated recovery did not dispatch. That intentionally unresolved **mock** record has no associated PayPal request. Another synthetic workflow expired without a claim.

### Checked interfaces

- [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) and [persistence](https://docs.langchain.com/oss/python/langgraph/persistence) cover StateGraph, thread_id, interrupt and Command. Local versions are LangGraph 1.3.6, checkpoint 4.4.2 and SQLite saver 3.2.0. LangSmith 0.18.4 supplies the tracing-disabled context.
- [Supabase connections](https://supabase.com/docs/guides/database/connecting-to-postgres), [row security](https://supabase.com/docs/guides/database/postgres/row-level-security), [PostgreSQL policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) and [Psycopg transactions](https://www.psycopg.org/psycopg3/docs/basic/transactions.html) informed the migration and Psycopg 3.3.11 connection context. Unit tests use mocks. The isolated verification above uses real Psycopg sessions.
- [PayPal OAuth](https://developer.paypal.com/api/rest/authentication/) and the [official Invoicing v2 OpenAPI schema](https://github.com/paypal/paypal-rest-api-specifications/blob/main/openapi/invoicing_v2.json) define the sandbox POST, Prefer header and GET response. HTTPX 0.28.1 MockTransport tests cover success and uncertainty. Sandbox OAuth, separately approved draft creation and GET verification passed. See the [sandbox evidence and initial permission failure](05-paypal-integration.md#sandbox-permission-check).
- [Python 3.11 SQLite](https://docs.python.org/3.11/library/sqlite3.html), [pytest temporary directories](https://docs.pytest.org/en/stable/how-to/tmp_path.html) and [nbclient execution](https://nbclient.readthedocs.io/en/latest/client.html) support the local transaction, isolation and notebook tests. See [the README](../README.md) for commands and [environment.yml](../environment.yml) for pins.
