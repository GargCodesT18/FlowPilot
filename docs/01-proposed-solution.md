# 01 — Proposed Solution and Product Scope

**Status:** Reference design / implementation plan; not a deployed feature claim.  
**Depends on:** [`00-vision-and-problem.md`](00-vision-and-problem.md)

## 1. Solution overview

FlowPilot is a controlled workflow system with a natural-language interface. The model chooses **what to propose**; deterministic services decide **whether it is valid**; a human decides **whether to authorize**; and an adapter performs **only the authorized operation**.

```mermaid
flowchart TD
    User[User request] --> Planner[LLM: structured intent and tool proposal]
    Planner --> Validation[Typed validation + deterministic money rules]
    Validation --> Proposal[(Canonical proposal + revision)]
    Proposal --> Approval{Human approval?}
    Approval -->|Reject / expire| Stop[Terminal safe status]
    Approval -->|Approve exact proposal| Auth[Execution policy + idempotency]
    Auth --> Adapter[Tool adapter]
    Adapter --> Provider[Mock now; PayPal sandbox later]
    Provider --> Reconcile[Verify result and persist evidence]
    Reconcile --> UX[Display truthful status]
```

## 2. Key capabilities and their boundaries

| Capability | Initial implementation | Later implementation | Important boundary |
| --- | --- | --- | --- |
| Natural language | OpenAI function calling in opt-in notebook | LLM planner behind FastAPI | LLM cannot execute tools directly |
| Financial correctness | Pydantic + `Decimal` | Expanded invoice/tax rules | No model-provided authoritative totals |
| Tool execution | Allowlisted mock draft tool | PayPal sandbox adapter | Environment switch does not bypass approval |
| Human approval | Notebook review / persisted approval | Authenticated UI approval | Notebook confirmation is not production authorization |
| Workflow | Explicit Python services | LangGraph interrupts, checkpoints | Checkpoints do not guarantee remote exactly-once effects |
| Persistence | Local SQLite for teaching | PostgreSQL for platform | Durable, transaction-backed transitions |
| Frontend | Notebook walkthrough | Next.js chat and workflow canvas | UI is presentation, not execution authority |
| Observability | Sanitized test/evidence report | Structured logs, metrics, traces | Never log secrets or unnecessary financial PII |

## 3. Example workflows

### W1 — Create a draft

User: “Prepare an invoice for Rahul for $200 with a 10% discount.”

1. `create_invoice_draft` proposal: `customer_name=Rahul`, `amount=200.00`, `currency=USD`, `discount_percent=10`.
2. Deterministic calculation: `discount=20.00`, `total=180.00`.
3. Store proposal and digest; display preview.
4. User approves identical digest; mock executor produces `MOCK_DRAFT_CREATED` in early phase.
5. After PayPal phase, sandbox API returns provider invoice ID and verifiable draft status.

**Critical distinction:** draft creation != sending != payment.

### W2 — Reject or amend

User rejects the proposed invoice. The proposal becomes terminally `REJECTED`; no action fires. If the user changes amount, treat it as a **new revision/proposal** requiring another explicit review. Never silently mutate an approved payload.

### W3 — Ambiguous request

User: “Invoice Rahul for 200.” Missing required currency under a strict contract. Ask for clarification or reject. Do not infer currency or recipient email from thin air.

### W4 — Retry / network uncertainty

A timeout after an external provider call can leave the outcome unknown. Record `UNKNOWN_PENDING_RECONCILIATION` until provider lookup resolves it; do not automatically replay a potentially non-idempotent request.

## 4. Minimal viable product vs future work

### MVP scope

- One clear use case: invoice draft preparation, review, approval, sandbox creation.
- Transparent workflow trace and user-visible outcome.
- Exact amount/discount validation; no tax calculations without validated rules.
- Authentication and per-user ownership once the web API is exposed.
- Negative test coverage for invalid input, replay, prompt injection, and provider errors.

### Post-MVP opportunities

- A distinct **send invoice** workflow with another explicit approval, if required.
- Payment-status reconciliation from PayPal provider data/webhooks, verified independently.
- Templates, reminder drafts, invoice search, dashboards, multi-user organizations, accounting integrations.

Do not implement these prematurely.

## 5. Technology selection rationale

| Layer | Primary choice | Why | Alternative / deferral |
| --- | --- | --- | --- |
| Experimentation | JupyterLab + nbclient | Inspect steps; reproducible educational evidence | Avoid core logic in notebooks |
| Runtime | Python 3.11 in Conda | Reproducible, compatible Python tooling | Validate exact dependencies |
| LLM | OpenAI Python SDK / Responses function calling | First-class typed tool-call protocol | Provider adapter allows change later |
| Validation | Pydantic v2 | Explicit schemas at trust boundary | Standard dataclasses for internal pure domain |
| Orchestration | LangGraph (later phase) | State graph, approval interrupts, checkpoints | Plain Python in first module |
| Backend | FastAPI (later phase) | Typed API layer | Not required in first notebooks |
| Durable app data | PostgreSQL (platform) | Transactions and ownership filters | SQLite for early offline tests |
| Payment integration | PayPal Invoicing REST API sandbox | Challenge relevance / realistic API | Mock adapter first, no production credentials |
| UI | Next.js | Interactive dashboard/agent workflow | Implement only after stable contracts |
| Tests | pytest + nbclient | Deterministic checks and notebook execution | Opt-in API tests separate from CI |

**Avoid tool sprawl:** no vector DB, Redis, Kafka, multiple LLM orchestration frameworks, agent swarm, or microservice fleet until a measured need exists.

## 6. Major trade-offs

- **Notebook-first vs production code:** notebooks maximize learning and inspectability; extracting logic into `src/` protects reuse.
- **LLM flexibility vs correctness:** model handles natural language; validated deterministic services own money and execution.
- **Human approval vs latency:** adds friction but is essential for financial actions; make the UI clear and fast, not automatic.
- **SQLite vs Postgres:** SQLite simplifies notebooks; Postgres supports multi-user concurrency and durable service deployment. Migration must not change domain semantics.
- **Checkpoint persistence vs business idempotency:** workflow checkpoints track orchestration; independent business records protect side effects.

## 7. Dependencies and open questions

Before web deployment decide authentication provider, tenant ownership schema, what constitutes approval for a draft versus send, invoice recipient resolution strategy, and which fields can be transmitted to the LLM. Record answers in ADRs, not undocumented code changes.

## 8. Acceptance gates

1. Demo shows validated proposal and explicit human decision.
2. Reject path performs no side effect.
3. Mock mode cannot reach PayPal.
4. Duplicate execution attempts use same persisted result.
5. All displayed statuses correspond to recorded evidence.
6. Repo contains deterministic tests and reproducible notebooks.

Proceed to [`02-system-architecture.md`](02-system-architecture.md) for component and data-contract detail.
