# 05 — PayPal Sandbox Invoicing v2: Integration Contract

See [the deployed sandbox receiver](18-release-verification.md) for current routing and remaining delivery checks. No tunnel is needed.

> **Status:** Phase 2 supports a sandbox draft create and read-only verification. Other endpoints below are future design notes.
> **Security:** Sandbox only, backend credentials, no real-money processing.

## 1. Official sources and setup

- [PayPal Invoicing quickstart](https://developer.paypal.com/api/invoicing/) — provider onboarding and sample flow.
- [PayPal Invoices v2 reference](https://developer.paypal.com/api/invoicing/v2/) — authoritative endpoint schemas.
- [OAuth authentication](https://developer.paypal.com/api/rest/authentication/) — obtain access tokens server-side.
- [API requests / headers](https://developer.paypal.com/api/rest/requests/) — error handling and idempotency caveats.
- [Invoice webhooks](https://developer.paypal.com/api/invoicing/webhooks/) and [webhook signature verification](https://developer.paypal.com/api/rest/webhooks/rest/).
- [Invoicing reference](https://developer.paypal.com/invoicing/reference/) — updated fields, return states and search.

**Provisioning:** create test business/merchant and buyer in PayPal Developer Dashboard, ensure invoicing is available for that account, set `PAYPAL_MODE=sandbox`, and store client ID/secret and registered webhook ID in a local secret store/environment. The merchant identity and invoicer fields must be genuine sandbox config, never guessed by the LLM.

### Sandbox permission check

Before preparing a live proposal, run `PayPalSandbox.from_environment(enable_network=True, local=True).check_access()` only in an authorized sandbox session. This explicitly requests the Invoicing scope using the [OAuth client credentials flow](https://www.rfc-editor.org/rfc/rfc6749.html#section-4.4.2), without creating or listing invoices. A missing or unrelated grant stops the operation. The adapter accepts the service-wide Invoicing grant shown in the [OAuth example](https://developer.paypal.com/api/rest/authentication/) or the invoice read/write grant in the [Invoicing specification](https://github.com/paypal/paypal-rest-api-specifications/blob/main/openapi/invoicing_v2.json). The narrower invoice read grant is sufficient for reconciliation alone. The adapter checks again on the actual request.

In the isolated Phase 2 run, OAuth succeeded but the approved create returned HTTP 403. No provider ID was returned. The ledger recorded one claim and a terminal failure. Reopening and replaying the decision did not dispatch. A subsequent OAuth check found no Invoicing grant. After enabling Invoicing, the default token still lacked the grant. Explicitly requesting the service scope succeeded. Never reuse the failed decision.

### Verified sandbox result

A new immutable proposal received separate human approval. The sandbox returned 201 on create and 200 on GET. FlowPilot matched the returned ID, operation reference, merchant, sole recipient, single net item, USD 180.00 total and DRAFT state. The reviewed gross amount was USD 200 with a 10% discount. The ledger committed one execution claim and one verified provider result. A fresh process reopened that result and refused a duplicate decision with no dispatch. No invoice was sent and no payment was initiated. The sandbox draft remains in place. Provider IDs and contacts are omitted from this report.

## 2. Approved endpoints

| Action | Endpoint | Priority | Approval |
|---|---|---|---|
| Create draft | `POST /v2/invoicing/invoices` | P0 | Yes, exact proposal |
| Show invoice | `GET /v2/invoicing/invoices/{invoice_id}` | P0 | Read authorization only |
| List invoices | `GET /v2/invoicing/invoices` | P1 | Read authorization only |
| Search invoices | `POST /v2/invoicing/search-invoices` | Optional after checking official schema | Read authorization only |
| Send invoice | `POST /v2/invoicing/invoices/{invoice_id}/send` | P1 stretch | **Separate explicit approval** |
| Remind | `POST /v2/invoicing/invoices/{invoice_id}/remind` | P2 | Separate explicit approval |

**Do not implement** capture, payout, refund, record external payment or other money-sensitive actions under this MVP. A draft creation **does not** send a customer notification.

## 3. Boundary and adapter contract

Define an internal `InvoiceProvider` with methods `create_draft`, `get_invoice`, `list_invoices`, optionally `send_invoice`, returning typed provider DTOs or classified errors. Dependency-inject an explicit `MockInvoiceProvider` for offline tests and `PayPalSandboxInvoiceProvider` for sandbox. Never switch from mock to live based on user prompt or arbitrary model output.

Request building:

1. Load server-owned merchant details and confirmed recipient email from authorized records.
2. Map the canonical money calculation to PayPal's **actual** request schema (`invoicer`, `primary_recipients`, `items`, `detail`, taxes/discounts as supported).
3. Validate that PayPal provider-side invoice total matches application-approved total after creation; investigate provider-specific rounding/discount semantics before declaring equality.
4. Persist PayPal ID, redacted response evidence, request correlation, HTTP status and verification timestamp.

**Never paste example REST payloads from an outdated API version.** Inspect current Invoicing v2 reference and test a schema-accurate request in Postman before shipping.

## 4. OAuth and network rules

- Use `https://api-m.sandbox.paypal.com` in sandbox; never select the production host in this hackathon build.
- Authenticate from backend, cache OAuth access token with expiry, do not log its value; rotate/reacquire on expiration.
- Set bounded network connect/read timeouts; normalize 400/401/403/404/409/422/429/5xx without exposing raw sensitive response bodies to clients.
- Retries only for operations where retry semantics and headers are **documented for that exact endpoint**.
- `PayPal-Request-Id` may support request idempotency; **do not assume every Invoicing endpoint honors it**. Consult method-specific docs and preserve the same header for safe retries where applicable.

## 5. Idempotency and reconciliation

- Persist local unique `operation_key`, `proposal_id`, canonical digest and provider request IDs.
- Record `EXECUTING` before dispatch; on success set `PROVIDER_DRAFT_CREATED` with actual invoice ID.
- If timeout after send or unknown 5xx, set `UNKNOWN` and investigate provider resource instead of reissuing a fresh create blindly.
- Use actual API response/GET to determine `provider_status`; do not let LLM infer `PAID` from an email, invoice draft or local status.
- Ensure mock invoice IDs and real provider IDs are unambiguously distinct.

## 6. Webhooks (P1)

- Subscribe to available invoicing events relevant to supported actions.
- Preserve raw inbound request as required by verification process, validate origin/signature with PayPal's documented method and **registered webhook ID**, then schema-validate event fields.
- Verify **before** trusting data or mutating invoice state. Store event ID with unique constraint to deduplicate.
- Apply events idempotently; if event status/time conflicts, fetch authoritative PayPal invoice and reconcile.
- Acknowledge promptly after safe verified enqueue/persistence; process asynchronously if architecture supports it.
- Simulated webhook events may use a different testing validation path; do not claim real signature verification from simulator-only traffic.

## 7. Sandbox acceptance evidence

| Scenario | Required evidence |
|---|---|
| OAuth works | Successful redacted token acquisition log (never actual token) |
| Create draft | Provider-created ID + response status, amount, customer and correlation |
| Fetch draft | `GET` confirms same resource and a draft state |
| Unapproved | No outbound provider request |
| Duplicate approval | One logical operation record; no unexpected duplicate provider draft |
| Timeout | `UNKNOWN` and documented reconciliation behavior |
| Invalid inputs | Typed rejection without provider dispatch |
| Send (if included) | Separate approval; send response and subsequent verified provider status |
| Webhook (if included) | Real sandbox signature-verified event + dedup test |

Tests require **actual evidence logs and timestamps**, stored sanitized in `docs/evidence/` only after running; never fabricate screenshots or provider IDs.

## 8. Environment sample (names only)

```dotenv
PAYPAL_MODE=sandbox
PAYPAL_CLIENT_ID=replace-with-sandbox-client-id
PAYPAL_CLIENT_SECRET=replace-with-sandbox-secret
PAYPAL_WEBHOOK_ID=replace-with-registered-sandbox-webhook-id
```

Sample placeholders are not real credentials. Add actual `.env` to `.gitignore`; never put secrets in notebooks or frontend `NEXT_PUBLIC_*` variables.
