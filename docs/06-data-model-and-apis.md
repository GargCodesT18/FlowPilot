# 06 — Database Model, Application Contracts and HTTP API

## Hosted invoice notifications

POST /functions/v1/paypal-sandbox accepts PayPal Sandbox JSON up to 128 KiB with PayPal transmission proof. The [receiver](../supabase/functions/paypal-sandbox/handler.ts) accepts a five-minute clock window and checks the original event with PayPal. A 204 acknowledges a committed receipt, duplicate or verified irrelevant event. Malformed input returns 400, failed proof 403, wrong method 405, wrong type 415 and configuration or dependency failure 503. This endpoint has no session, approval or draft creation capability. See the [operator guide](18-release-verification.md).

Use the [implemented API v1 reference](16-phase3.md#api-v1) for the current application. Approval and execution resume in one HTTP call.

> **Status:** Contract-first specification. Endpoint paths are proposed internal PayPilot endpoints, **not** PayPal API paths.

## 1. Design rules

- PostgreSQL is the authoritative application store for proposals, approvals, execution claims, audit and owned invoice references.
- PayPal is authoritative for provider invoice status; cache sync timestamps must be exposed.
- Every owned row contains tenant identifier and permission checks. Never trust `tenant_id` supplied by the browser.
- Money: Python `Decimal`, database `NUMERIC` with currency-specific precision, JSON **strings** such as `"180.00"`.
- Distinct IDs: internal proposal UUID, workflow ID, logical operation ID, provider PayPal invoice ID, audit/event ID.

## 2. Entity relationship overview

```mermaid
erDiagram
    USERS ||--o{ CUSTOMERS : owns
    USERS ||--o{ INVOICE_PROPOSALS : creates
    INVOICE_PROPOSALS ||--o{ APPROVAL_EVENTS : receives
    INVOICE_PROPOSALS ||--o{ OPERATIONS : authorizes
    WORKFLOW_INSTANCES ||--o{ INVOICE_PROPOSALS : coordinates
    OPERATIONS ||--o| PROVIDER_INVOICES : creates
    PROVIDER_INVOICES ||--o{ WEBHOOK_EVENTS : receives
    OPERATIONS ||--o{ AUDIT_EVENTS : produces
```

For a multi-tenant version, these relations also require a `tenant_id` foreign key or scoped membership table; `users` alone are insufficient for team accounts.

## 3. Proposed tables / constraints

| Table | Key fields | Critical constraint |
|---|---|---|
| `users` | `id`, `auth_subject`, `created_at` | unique `auth_subject` |
| `tenants` / `memberships` | `tenant_id`, `user_id`, `role` | explicit user→tenant authorization |
| `customers` | `id`, `tenant_id`, `display_name`, `email` | scoped lookup; email confirmed before sending |
| `invoice_proposals` | `id`, `tenant_id`, `actor_id`, `schema_version`, `revision`, `canonical_payload`, `digest`, `status`, `expires_at` | no post-approval edits; unique revision per request |
| `approval_events` | `id`, `proposal_id`, `actor_id`, `digest`, `decision`, `decided_at` | owner check and immutable event |
| `workflow_instances` | `id`, `tenant_id`, `graph_thread_id`, `state`, `version` | stable thread reference |
| `operations` | `id`, `tenant_id`, `proposal_id`, `action`, `operation_key`, `status`, `attempt_count`, `provider_request_id` | unique `(tenant_id, operation_key)` |
| `provider_invoices` | `id`, `tenant_id`, `operation_id`, `provider_invoice_id`, `provider_status`, `last_verified_at` | unique provider invoice ID per provider/account |
| `webhook_events` | `id`, `provider_event_id`, `received_at`, `verified_at`, `processed_at`, `event_type` | unique provider event ID |
| `audit_events` | `id`, `tenant_id`, `correlation_id`, `event_type`, `safe_payload`, `created_at` | append-only behavior |

**Transactions:** approval claim and unique operation creation should commit in one DB transaction; the outbound PayPal call is outside that transaction. Never hold a long DB transaction open across HTTP calls.

## 4. Canonical domain contracts

```json
{
  "schema_version": 1,
  "tool_name": "create_invoice_draft",
  "customer_id": "verified-customer-reference",
  "customer_email": "customer@example.test",
  "currency": "USD",
  "lines": [
    {"description": "Design service", "quantity": "1", "unit_price": "200.00"}
  ],
  "discount_percent": "10.00",
  "subtotal": "200.00",
  "discount_amount": "20.00",
  "total": "180.00"
}
```

This is PayPilot's **internal** normalized representation, not a PayPal REST payload. The backend calculates totals and sets digest by stable versioned canonical serialization. Customer email is only shown here as synthetic data; minimize model-visible information by using verified customer ID when possible.

## 5. HTTP API endpoints (proposed)

| Method/path | Meaning | Auth/side effects | Important response |
|---|---|---|---|
| `POST /api/v1/assistant/interpret` | Parse request, create immutable proposal | Auth, rate limit, DB proposal only | Proposal ID, digest, status, preview |
| `GET /api/v1/proposals/{id}` | Read exact proposal | Owner/tenant | Revision, canonical display, expiry |
| `POST /api/v1/proposals/{id}/decision` | Approve/reject exact revision | Owner/tenant, digest match | Decision ID, state |
| `POST /api/v1/proposals/{id}/execute` | Initiate idempotent authorized action | Owner/tenant and atomic execution claim | Operation ID and safe status |
| `GET /api/v1/operations/{id}` | Read operation and provider verification | Owner/tenant | Local state, provider ID/status, verified_at |
| `GET /api/v1/invoices` | Authorized invoices and filters | Owner/tenant, read-only | Paginated normalized invoice summaries |
| `GET /api/v1/analytics/receivables` | Read-only aggregates for dashboard | Owner/tenant | Bounded numeric and status data |
| `POST /api/v1/analytics/agent` | AG Studio LLM backend proxy | Auth/rate limit, **UI analytics tools only** | Safe assistant/tool response |
| `POST /api/v1/webhooks/paypal` | Provider webhook ingress | Provider signature, event dedup | Ack and independent processing |
| `GET /api/v1/health` | Non-secret readiness | Public limited or internal | Status, no secrets |

**Never return** raw access tokens, customer addresses, full PayPal responses or internal stack traces to client. Use problem-like error objects with `code`, `message`, `correlation_id`, and safe validation details.

## 6. Status and failure semantics

- `400/422`: malformed input or invalid domain values.
- `401`: unauthenticated; `403`: authenticated but not authorized.
- `404`: unknown or inaccessible resource (avoid cross-tenant disclosure).
- `409`: conflict (stale digest, terminal decision or unsafe concurrent state).
- `429`: bounded rate limit.
- `202`: accepted operation still being processed, when async path used.
- `200/201`: explicit successful local resource / response; never equate this to PayPal payment receipt.
- `502/503`: external dependency failed or unavailable. If result uncertain, preserve operation `UNKNOWN` and expose safe status rather than return a fabricated failure.

## 7. Example side-effect-safe approval request

```json
{
  "decision": "APPROVE",
  "proposal_revision": 2,
  "payload_digest": "sha256-digest-from-proposal-preview"
}
```

This is a **client confirmation hint**; the backend must reload and compare stored canonical data and authenticate the user. Never trust a client-supplied `approved: true` to bypass policy.

## 8. Source references

- [PostgreSQL constraints/transactions](https://www.postgresql.org/docs/current/ddl-constraints.html)
- [SQLAlchemy ORM](https://docs.sqlalchemy.org/en/20/)
- [Alembic migrations](https://alembic.sqlalchemy.org/en/latest/)
- [FastAPI request body & dependency injection](https://fastapi.tiangolo.com/)
- [Pydantic v2](https://docs.pydantic.dev/latest/)
- [Python Decimal](https://docs.python.org/3/library/decimal.html)

**Gate:** Migration round-trip + rollback + cross-tenant authorization + stale-approval + concurrency tests pass before exposing write endpoints publicly.
