# 02 — FlowPilot architecture and trust boundaries

## Development sandbox data flow

```mermaid
flowchart LR
    UI --> API --> Planner --> Validation --> Proposal
    Proposal --> Review[Authenticated human decision] --> Claim[Atomic claim] --> Executor
    Claim --> Ledger[(Scoped PostgreSQL ledger)]
    PayPal --> Edge[Sandbox signature check] --> Inbox[(Private PostgreSQL receipts)]
    Inbox --> Worker[Python receipt sweep] --> Lookup[Verify matching unknown draft]
    Lookup --> Ledger
```

The hosted receiver and private Python worker share receipts. Only the approved claim path can create a draft. The local demo uses SQLite. See [verification boundaries](18-release-verification.md).

The editable task route uses a deterministic grammar in offline mode. In live mode the server extracts the internal description before model access, restricts the remaining vocabulary and verifies that the single returned tool agrees with the supplied recipient, USD amount and discount. Both modes validate the final proposal with Pydantic. The legacy fixed tool fixture remains available to the original notebooks.

The workflow list exposes ordered event pairs and a parallel array of recorded HTTP status codes or nulls. The client derives time intervals from event timestamps. A delayed reconciliation does not count as provider processing time. No request or response body is attached to the trace.

The operator can request a single targeted sandbox redelivery after explicit approval. PayPal accepts the request asynchronously. The Edge Function verifies the original notification with PayPal before committing a receipt. The Python sweep matches tenant, actor, operation and provider reference. A completed draft only needs a matching ledger record. An uncertain outcome requires independent provider verification. A receipt cannot authorize a draft or mark it paid.

The [current planner](17-phase4.md) receives one bounded synthetic request after authentication. An injected provider proposes one tool call. The server checks the original facts and passes only a validated invoice to the existing runner. The model has no payment or approval interface.

The [implemented Phase 3 architecture](16-phase3.md#architecture-and-trust-boundaries) uses one FastAPI worker, a same-origin TypeScript client and a persistent local disk alongside the hosted PostgreSQL ledger.

> **Status:** **Canonical target architecture**, not an audit of currently implemented code.  
> **Architecture style:** Modular monolith + external SaaS integrations; one financial planner, no agent swarm.  
> **Prior design:** FlowPilot notebook-first contracts preserved; advanced components authorized only by phase gates.

## 1. Architecture at a glance

```mermaid
flowchart TB
    USER[Freelancer / Business User] --> WEB[Next.js + TypeScript UI]
    subgraph Browser[Browser — untrusted client]
        WEB --> CHAT[Chat + proposal review + approvals]
        WEB --> DASH[AG Studio dashboard / analytics]
    end
    WEB -->|HTTPS / authenticated requests| API[FastAPI boundary]
    API --> AUTH[Identity, tenant scope, rate limits, approval policy]
    AUTH --> APP[Application/domain services]
    APP --> GRAPH[LangGraph orchestrator]
    GRAPH --> PLAN[OpenAI Responses planner — proposals only]
    PLAN --> VALID[Pydantic + Decimal validation]
    VALID --> PROPOSAL[Canonical immutable proposal]
    PROPOSAL --> GATE{Human authorization gate}
    GATE -->|No / stale| STOP[Safe terminal state]
    GATE -->|Verified approval| EXEC[Allowlisted execution service]
    EXEC --> PAYPAL[PayPal Sandbox Invoicing v2]
    EXEC --> DB[(PostgreSQL: app ledger + checkpoints)]
    GRAPH --> DB
    PAYPAL --> SYNC[Status reconciliation]
    PAYPAL -->|signed webhooks| HOOK[Verified webhook receiver]
    HOOK --> SYNC
    SYNC --> DB
    DB --> API
    API --> DASH
    DASH -->|bounded analytics agent requests| AI_PROXY[FastAPI server-side LLM proxy]
    AI_PROXY --> PLAN2[Read-only analytics / UI tooling]
    DEV[APIMatic + Postman + pytest + CI] -.-> EXEC
    HOST[Render deployment target] -.-> API
```

**Critical distinction:** the AG Studio Agent Framework may generate/edit dashboards; its tool permissions are **not** the financial planner's tool permissions. Analytics agent requests must not invoke payment tools. The frontend never holds an OpenAI or PayPal secret.

## 2. Seven authoritative boundaries

| Boundary | Trust model | Mandatory enforcement |
|---|---|---|
| Human → UI | Untrusted text and button actions | Input bounds; authorization checked again by server |
| UI → FastAPI | Untrusted client payload | Auth, tenant ownership, schema checks, CSRF protections if cookie auth, rate limits |
| LLM → application | Untrusted tool selection and args | Strict schemas, allowlist, no dynamic code or arbitrary URLs |
| App → finance domain | Proposed values | `Decimal`, currency bounds, canonical normalization, no model totals |
| Approval → executor | Replayable client decision | Reload DB proposal, digest/version match, expiry, identity, atomic operation claim |
| Executor → PayPal | Remote side effect / uncertain network | Server OAuth, eligible API scopes, recorded request IDs, retries only if supported |
| PayPal → application | External responses/events | Verify webhook authenticity, deduplicate, reconcile via GET, no unsupported state transitions |

There is **no code path** from raw model text to provider side effects. A graph checkpoint does not equal authorization and must not replace the operation ledger.

## 3. Technology selection and roles

| Layer | Choice | Scope/why |
|---|---|---|
| Exploration | Jupyter + nbclient | Executable educational experiments; no business logic only in notebooks |
| Business logic | Python 3.11 package `src/flowpilot/` **temporarily** | Reuse from notebooks into service; rename requires migration/tests |
| Planner | Official OpenAI Python SDK / Responses function calling | Natural-language → typed tool proposal only |
| Orchestrator | LangGraph | State machine, checkpoints, interrupt/resume |
| Domain | Pydantic v2 + `Decimal` | Validation, exact calculations, immutable canonical inputs |
| Backend | FastAPI | Authenticated API, event orchestration, server-side secrets |
| Persistence | SQLite for initial notebook only → PostgreSQL for hosted product | Concurrency, tenant scoping, operation ledger and durable checkpoints |
| Provider | PayPal Invoicing REST v2 **Sandbox only** | Create/read/list, later separately approved send and webhooks |
| Frontend | Next.js, TypeScript, accessible styling | Chat, proposal preview, approval, execution timeline |
| Analytics | AG Studio (trial/license subject to verification) | Widgets, invoice charts, read-only dataset |
| Dev tools | APIMatic Context Plugin, Postman | Source-grounded API context, collection/contract tests |
| Deployment | Render (proposed) | Hosted frontend/API and DB if budget permits; avoid extra workflow engine |
| Testing | pytest, nbclient, Playwright, GitHub Actions | Layered regression, end-to-end evidence, CI |

APIMatic/Postman are **development-time**, not transaction-processing services. Render Workflows, Zapier, Elastic, Bryntum, KERNEL, Astropods and Channel3 are **deferred**, with documented rationale in `13-architecture-decisions.md`.

## 4. Component responsibilities and ownership

| Component | Owns | Must not do |
|---|---|---|
| AI planner | Intent extraction, proposed tool call | Execute tools, mint approvals, invent recipient/status |
| Domain rules | Currency precision, discount, totals | Depend on LLM/UI/PayPal network |
| Proposal service | Canonical payload, version, digest | Modify an already approved proposal in place |
| Approval service | Verified decisions tied to identity/revision | Trust browser-supplied totals or approval booleans |
| LangGraph | Transition coordination and pause/resume | Become authoritative permission ledger |
| Executor | Idempotency claim, explicit allowlist, remote adapter | Accept arbitrary LLM tool names / URLs |
| PayPal adapter | OAuth, exact HTTP calls, response parsing | Expose tokens to browser/LLM; fake remote status |
| Reconciler | Provider status and webhook normalization | Assume a timeout means failure |
| Analytics service | Authorized read-only aggregates | Trigger send/create/record payment |
| AG Studio harness | UI report layout/filter/chart tool calls | Receive privileged server keys or write PayPal operations |

## 5. State and data architecture

**Application proposal state:** `PROPOSED → APPROVED / REJECTED / EXPIRED`; an approved proposal may atomically enter `EXECUTING`, then `PROVIDER_DRAFT_CREATED`, `UNKNOWN`, or `FAILED`. Keep raw provider invoice status in a **separate field** (`provider_status`) with a verified timestamp. Do not collapse *local execution* and *provider lifecycle* into one enum.

**Database:** users, customers, proposals, approval events, workflow instances, operations, provider invoices, webhook inbox, audit events, optional analytics projections. Unique constraint for logical operation key; tenant identity on all owned records. Checkpoint storage is logically separate from financial ledger even when sharing PostgreSQL server.

**External API:** never assume exactly-once. Prefer local transaction/atomic claim and provider-supported idempotency if specifically documented for the endpoint. After uncertain results, reconcile instead of unsafe replay.

## 6. End-to-end sequence

```mermaid
sequenceDiagram
    actor User
    participant UI as Next.js
    participant API as FastAPI / Policy
    participant AI as OpenAI planner
    participant WF as LangGraph + Domain
    participant DB as PostgreSQL
    participant PP as PayPal Sandbox
    User->>UI: Prepare invoice
    UI->>API: authenticated request
    API->>AI: bounded intent + allowed tool schema
    AI-->>API: proposed tool name + arguments
    API->>WF: strict validation, Decimal calculation
    WF->>DB: canonical payload, digest, status PROPOSED
    WF-->>UI: exact invoice preview
    User->>UI: approve shown revision
    UI->>API: proposal ID + digest + decision
    API->>DB: identity/owner/expiry check + atomic claim
    API->>PP: create sandbox draft, with supported idempotency
    PP-->>API: provider ID / response / or ambiguous timeout
    API->>DB: persist verified result or UNKNOWN
    API-->>UI: safe status and audit timeline
    opt status read or reconciliation
      API->>PP: GET invoice by verified ID
      PP-->>API: actual status
      API->>DB: update provider status / timestamp
    end
```

## 7. Analytics boundary: AG Studio

- Data flows `PayPal → normalized application records → authenticated read-only analytics API → AG Studio`.
- AG Studio sees **only scoped, sanitized invoice projections** (`invoice_id`, `status`, `currency`, amount as safely parsed numeric for charts, dates, non-sensitive customer alias). Omit customer email unless necessary.
- For AG Studio AI tools, route provider requests through **server-side LLM proxy** with authorization and quotas; do not use public demo examples that embed API keys in browser.
- Dashboard edits (widget/filter/layout) are UI actions and **not approvals** to send or create invoices.
- If AG Studio license expires, fall back to a plain read-only table; judges should still have functional core app.

## 8. Nonfunctional targets

- *Security:* reject bypass, cross-tenant access, stale digest, prompt injection, webhook spoofing.
- *Reliability:* bounded timeouts, deterministic state transitions, explicit unknown state, verified reconciliation.
- *Correctness:* 100% of defined money fixtures, not all possible finance outcomes.
- *Usability:* readable previews, accessible status badges, no hidden financial actions.
- *Maintainability:* strict module ownership, typed contracts, no duplicated domain logic.
- *Observability:* correlation IDs and sanitized events with source-of-truth status.

## 9. Repository topology

```text
PayPilot/
├── AGENTS.md
├── README.md
├── LICENSE                  # chosen open-source license; review before publishing
├── docs/                    # architecture, phase specs, security, evidence, resources
├── notebooks/               # reproducible experiments (not production authority)
├── src/flowpilot/            # legacy package path until approved rename
│   ├── agents/              # proposal-only LLM adapter
│   ├── domain/              # pure calculations / Pydantic contracts
│   ├── services/            # proposal, approval, execution, reconciliation
│   ├── orchestration/       # LangGraph and checkpointer
│   ├── integrations/        # PayPal / mock adapters
│   ├── persistence/         # repositories, ORM, migrations
│   └── observability/       # redacted event instrumentation
├── backend/                 # FastAPI app / routers / auth
├── frontend/                # Next.js + AG Studio
├── tests/                   # unit, integration, adversarial
├── scripts/                 # local verification / demo seeding
└── .github/workflows/       # CI checks, no secrets in pull request logs
```

## 10. Design freeze and cross-references

- Feature priority: `01-proposed-solution.md`.
- First safe tool slice: `03-agent-tool-execution.md` (**mock-only for that milestone**).
- Orchestration/PayPal/API/security/front-end specs: `04` through `08`.
- Acceptance and implementation evidence: `09-testing-and-evaluation.md`.
- Sponsor scope, demo deadline and delivery: `11-hackathon-submission.md`.
- Recorded tradeoffs: `13-architecture-decisions.md`.

## 11. Primary authoritative sources

- [PayPal Invoicing v2 REST API](https://developer.paypal.com/api/invoicing/v2/)
- [PayPal 2026 Invoicing quickstart](https://developer.paypal.com/api/invoicing/)
- [OpenAI Function Calling](https://developers.openai.com/api/docs/guides/function-calling)
- [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [AG Studio Agent Framework](https://www.ag-grid.com/studio/react/ai/)
- [FastAPI](https://fastapi.tiangolo.com/) · [PostgreSQL](https://www.postgresql.org/docs/) · [OWASP LLM Top 10](https://genai.owasp.org/llm-top-10/)
