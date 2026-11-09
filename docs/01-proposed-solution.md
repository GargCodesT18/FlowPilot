# 01 — Proposed Solution, Scope and User Journeys

> **Status:** Product/engineering design · PayPilot v2.0  
> **Prerequisite:** [`00-vision-and-problem.md`](00-vision-and-problem.md)

## 1. Solution summary

PayPilot is an invoice-operations workspace with a natural-language entry point, a deterministic financial domain, explicit human control, provider-grounded state, and business analytics. Unlike a chatbot that says “invoice created,” PayPilot must prove which action it requested and which action PayPal completed.

```mermaid
flowchart LR
    A[User intent] --> B[LLM structured proposal]
    B --> C[Strict domain validation]
    C --> D[Canonical proposal and preview]
    D --> E{Authenticated approval?}
    E -- No --> F[Rejected / expired; no side effect]
    E -- Yes --> G[Server policy and unique operation]
    G --> H[PayPal Sandbox adapter]
    H --> I[Provider status reconciliation]
    I --> J[Audit timeline and analytics]
```

## 2. User journeys and acceptance examples

### J1. Create an invoice draft (P0)

User: “Create a $200 USD invoice for Rahul with a 10% discount.”

1. AI proposes `create_invoice_draft` with untrusted argument values.
2. Backend validates money, description, quantity/line-item semantics and customer details.
3. If recipient email or invoicer data required by PayPal is missing, application asks, or user selects a verified saved customer; never invent identifiers.
4. Compute `$180.00` using a deterministic, documented rounding rule.
5. Persist immutable proposal revision and digest; show review screen.
6. Authenticated user approves exactly the displayed revision.
7. Backend atomically claims a unique operation and invokes the sandbox adapter.
8. Store true provider invoice ID, safe response metadata, timestamp and status; show `DRAFT`, not `SENT`/`PAID`.

**Proof:** `pytest` unit cases + mocked API tests + live PayPal Sandbox create and fetch evidence.

### J2. Reject or edit (P0)

Rejecting, expiring, or changing amount/customer/currency must invalidate old approval and prevent execution. Edits create a new canonical proposal/revision requiring a new approval. Backend denies stale approval even if UI is bypassed.

### J3. Look up invoice (P1)

User: “Show the status of invoice INV2-...” Read only the authorized tenant's invoice; fetch from PayPal when stale, or label local cache with last-synced timestamp. The model cannot invent payment receipt.

### J4. View receivables dashboard (P1)

List invoices and display useful widgets using **AG Studio**: totals by provider status, open balances, overdue invoices and a transaction timeline. Use real permitted invoice records or explicitly labeled sample data. Any AI-driven dashboard editing must be **read-only with respect to PayPal operations**.

### J5. Send invoice (stretch P1)

A distinct `send_invoice` proposal and approval, with recipient and email side effect visibly disclosed. Do not send by default when creating a draft. Require a separate provider-status verification.

### J6. Unknown provider outcome (P0)

If an invoice create request times out after the request may have reached PayPal, persist `UNKNOWN_PENDING_RECONCILIATION`; do not mark failed or blindly retry. Reconcile using a stable local correlation, matching provider identifiers, and supported idempotency policies.

## 3. Features and constraints

| Capability | P0 | P1 | P2 / excluded | Non-negotiable control |
|---|---|---|---|---|
| LLM interpretation | Real tool call | More intents | Unbounded agent: excluded | Allowlisted tool names |
| Invoice math | USD, line item + percentage discount | Multiple items | Tax law automation: excluded | `Decimal` and fixed policy |
| Proposal | Immutable canonical payload | Revision history | None | Server-generated digest |
| Approval | Draft create | Separate send | Autonomous send: excluded | Authenticated exact revision |
| Provider | Create + retrieve draft | List, send | Refund/payout: excluded | Sandbox-only credentials |
| UI | Chat, proposal, result | AG Studio, timeline | Infinite workflow builder: excluded | No browser secrets |
| State | DB-backed operations | Webhook reconciliation | Advanced scheduler: optional | Distinguish local/provider state |

## 4. Interface decisions

- A natural-language request is **data**, not an authorization decision.
- AI outputs can include tool proposals but may not include trusted totals, identities, execution IDs or approval flags.
- Never infer missing currency under strict contracts. For demos, allow a visible selected `USD` only if the user confirms it before approval.
- User-provided customer name ≠ verified PayPal recipient email. Confirm exact recipient before draft creation/sending.
- All currency and amount values cross JSON boundaries as strings; API backend converts to `Decimal`.
- Every external operation is traced using correlation ID, operation ID and provider ID where available.

## 5. Product value proposition

**Speed:** prepare invoices via conversation. **Trust:** users inspect what will happen. **Reliability:** the ledger and PayPal, not chat text, determine outcome. **Visibility:** receivables dashboard gives immediate business context. **Differentiator:** an explainable AI interaction that is constrained by the same transactional rules as traditional financial software.

## 6. Explicit non-goals / non-claims

PayPilot does **not** automatically collect payments, guarantee delivery, certify tax compliance, independently hold funds or guarantee that an invoice was paid merely because it was sent. Simulated local records cannot be represented as PayPal provider evidence.

## 7. Cross-document acceptance gates

- All read/write permissions and API contracts: `06-data-model-and-apis.md`.
- Workflow and recovery behavior: `04-workflow-lifecycle.md`.
- PayPal adapter: `05-paypal-integration.md`.
- Security: `07-security-and-threat-model.md`.
- Analytics UI: `08-frontend-and-analytics.md`.
- Test evidence: `09-testing-and-evaluation.md`.

**Next:** [`02-system-architecture.md`](02-system-architecture.md).
