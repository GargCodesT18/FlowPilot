# 02 — System Architecture and Trust Boundaries

**Status:** Target architecture, not implemented-system inventory.  
**Inputs:** [`00-vision-and-problem.md`](00-vision-and-problem.md), [`01-proposed-solution.md`](01-proposed-solution.md)

## 1. High-level topology

```mermaid
flowchart TB
    subgraph Interface["Interface layer"]
        NB["Jupyter notebooks — initial development"]
        UI["Next.js — later product UI"]
    end
    subgraph Backend["Application boundary — future FastAPI"]
        API["Authenticated HTTP endpoints"]
        POLICY["Authorization / approval policy"]
        SERVICE["Invoice domain + proposal service"]
    end
    subgraph Intelligence["AI and workflow"]
        LLM["LLM planner / tool-call proposal"]
        LG["LangGraph state machine — later"]
    end
    subgraph Adapters["Execution adapters"]
        MOCK["Mock invoice executor — first"]
        PAYPAL["PayPal Invoicing sandbox — later"]
    end
    DB[("SQLite first / PostgreSQL later")]
    NB --> SERVICE
    NB --> LLM
    UI --> API
    API --> POLICY
    POLICY --> SERVICE
    SERVICE --> LLM
    SERVICE --> LG
    LG --> POLICY
    SERVICE --> DB
    LG --> DB
    POLICY --> MOCK
    POLICY --> PAYPAL
    MOCK --> DB
    PAYPAL --> DB
```

**Interpretation:** the diagram describes incremental boundaries. In the first module notebooks call importable Python services directly; they do not require a FastAPI server or a running LangGraph graph.

## 2. Trust-boundary map

| Boundary | Untrusted entry | Mandatory enforcement |
| --- | --- | --- |
| Human → planner | Natural-language request | Bounded input; prompt injection is not authority |
| LLM → app | Tool name and arguments | Allowlist, parse failure, Pydantic validation, policy |
| App → financial domain | Proposed values | Decimal, range, currency, precision, deterministic totals |
| Approval → executor | Approval message | Reload canonical proposal, match digest, check state/authorization |
| Executor → provider | Outbound invoice request | Server-side credentials, idempotency, scoped permissions |
| Provider → app | API response/webhook | Verify origin, schema, signature where applicable, reconcile status |
| App → UI/logs | Operational output | Sanitization, correct status, no secrets or raw private payloads |

**Non-negotiable invariant:** there is no code path from model response directly to external side effects.

## 3. Process and module boundaries

### 3.1 Domain layer — deterministic financial rules

`src/flowpilot/domain/`: validated InvoiceDraft input, immutable proposal representation, amount rounding, discount calculation. No network, database, LLM, or UI code. Monetary values should use decimal strings at serialization boundaries.

### 3.2 Agent layer — interpretation only

`src/flowpilot/agents/`: provider client adapter, function-tool schema and proposal parsing. The agent may request a tool but cannot dispatch it. Strict schemas improve interoperability but do not remove the need for runtime validation.

### 3.3 Application services — orchestration and policy

`src/flowpilot/services/`: create proposal; store revision and digest; review/approve/reject; expire; check execution gate; persist result and audit. Owns the transaction boundary.

### 3.4 Workflow orchestration — LangGraph later

`src/flowpilot/orchestration/`: explicit state, nodes, conditional edges, interruption, checkpointing and resume. It coordinates services; it is not the authoritative payment ledger. Must survive process restart once a durable checkpointer is introduced.

### 3.5 Adapter boundary — mock vs PayPal

`src/flowpilot/integrations/`: a narrow interface for creating invoice drafts. Mock returns clearly labeled synthetic IDs. PayPal sandbox adapter is added in a later milestone; production mode remains disabled by default.

### 3.6 Persistence

- First milestone: local SQLite proposals, approvals, mock results with unique keys.
- Platform milestone: PostgreSQL with migrations, tenant boundaries, transactions, execution records and audit trails.
- Separate graph checkpoint storage from source-of-truth approval/execution records even when the same database server hosts both.

## 4. Core data model

```text
InvoiceDraftInput
  customer_name: string
  amount: Decimal
  currency: USD (MVP)
  discount_percent: Decimal
  description?: string

InvoiceProposal
  proposal_id: UUID/opaque ID
  request_id: opaque correlation ID
  canonical_payload: normalized JSON
  payload_digest: SHA-256 of canonical payload
  status: PROPOSED | APPROVED | REJECTED | EXPIRED
  expires_at: timestamp

ExecutionRecord
  execution_id: opaque ID
  proposal_id: unique foreign key for mock-draft creation
  execution_mode: MOCK | PAYPAL_SANDBOX
  status: MOCK_DRAFT_CREATED | PROVIDER_DRAFT_CREATED | UNKNOWN | FAILED
  provider_invoice_id?: string
  timestamps and safe error code
```

**Canonicalization:** stable field order, explicit decimal strings and formatting, versioned canonical schema and digest algorithm. Hashes are identity fingerprints, not authentication proofs. Approval authentication is a separate concern.

## 5. State machine and invariants

```mermaid
stateDiagram-v2
    [*] --> PROPOSED
    PROPOSED --> APPROVED: explicit verified approval
    PROPOSED --> REJECTED: explicit rejection
    PROPOSED --> EXPIRED: deadline
    APPROVED --> EXECUTING: atomic execution claim
    EXECUTING --> MOCK_DRAFT_CREATED: local mock success
    EXECUTING --> PROVIDER_DRAFT_CREATED: sandbox verified success (later)
    EXECUTING --> UNKNOWN: ambiguous provider outcome (later)
    EXECUTING --> FAILED: definitive error
    UNKNOWN --> PROVIDER_DRAFT_CREATED: reconciliation confirms draft
    UNKNOWN --> FAILED: reconciliation confirms absence/failure
```

- Never execute `PROPOSED`, `REJECTED` or `EXPIRED` proposals.
- Never change the invoice payload of an approved proposal.
- Never treat execution success as evidence of **sent** or **paid** status.
- Duplicate approval must not create a second `ExecutionRecord` for the same operation.
- An expired proposal needs a new review flow, not a secret override.

## 6. Sequence — create and approve draft

```mermaid
sequenceDiagram
    actor User
    participant Notebook as Notebook/UI
    participant Planner as LLM Planner
    participant Service as App/Domain Service
    participant Store as Proposal Store
    participant Tool as Mock/PayPal Adapter
    User->>Notebook: Prepare draft invoice
    Notebook->>Planner: Request structured tool proposal
    Planner-->>Notebook: Tool name + arguments (untrusted)
    Notebook->>Service: Validate + calculate + create proposal
    Service->>Store: Persist canonical payload and digest
    Service-->>Notebook: Exact preview and proposal ID
    Notebook-->>User: Review details
    User->>Notebook: Approve or reject
    Notebook->>Service: Decision + proposal ID + digest
    Service->>Store: Reload, validate state, claim execution
    alt approved and valid
        Service->>Tool: Authorized operation (mock first)
        Tool-->>Service: Provider/mock evidence
        Service->>Store: Record result and status
        Service-->>Notebook: Verified result
    else invalid, rejected or expired
        Service-->>Notebook: No execution; safe outcome
    end
    Notebook-->>User: Display truthful status
```

## 7. API boundary — later development

Do **not** implement FastAPI in first notebook milestone. Before backend work, design OpenAPI/Pydantic contracts for:

| Operation | Semantics | Safety requirement |
| --- | --- | --- |
| Submit draft request | Creates proposal, not invoice | Auth, input bound, rate limit |
| Read proposal | Canonical financial preview and state | Tenant/owner authorization |
| Approve/reject | Records explicit decision | Digest/revision and authenticated user |
| Execute authorized draft | Idempotently starts action | Only approved state; unique key |
| Read execution | Verified mock/provider status | Owner authorization, redaction |
| Receive PayPal webhook | Reconciles provider events | Signature verification + replay defense |

Specify endpoint paths and response codes in `06-data-model-and-apis.md` once service implementation begins. Never claim API behavior without tests.

## 8. Security posture

- LLM prompts contain only data essential to interpreting the current request.
- Server-side token and secrets handling; never store keys in notebook output or client bundles.
- No `eval`, arbitrary `exec`, dynamically imported tool name, model-chosen URL, or shell/SQL execution.
- Mock and sandbox environments are explicit; prod adapters cannot be enabled by a prompt.
- Log structured event IDs and safe state transitions, not raw credentials or full customer records.
- Use bounded retries/timeouts, budgets and provider error classification.
- Protect multi-user data with authenticated authorization and tenant-scoped queries before UI launch.

## 9. Operational qualities and proof strategy

| Concern | Planned implementation | Evidence |
| --- | --- | --- |
| Correctness | Pure domain functions | Unit tests, boundary-value table |
| Reliability | Durable proposals, checkpoints, retry control | Restart + replay tests |
| Privacy | Data minimization and redacted output | Prompt/log/secret audit |
| Observability | Event IDs, workflow transitions, durations | Sanitized trace with IDs |
| Security | Approval policy in backend, allowlisted tools | Negative authorization tests |
| Performance | Measure per-stage latency | Repeatable timing report, not speculative SLO |
| Maintainability | Importable modules and notebooks | Clean kernel execution and pytest |

## 10. Suggested repository topology

```text
FlowPilot/
├── AGENTS.md
├── environment.yml
├── pyproject.toml
├── .env.example
├── docs/
│   ├── README.md
│   ├── 00-vision-and-problem.md
│   ├── 01-proposed-solution.md
│   ├── 02-system-architecture.md
│   └── ...
├── notebooks/
│   ├── 01-function-calling.ipynb
│   ├── 02-invoice-agent.ipynb
│   └── ...
├── src/flowpilot/
│   ├── domain/
│   ├── agents/
│   ├── services/
│   ├── tools/
│   ├── orchestration/
│   ├── integrations/
│   └── persistence/
├── tests/
├── backend/                 # Added in platform milestone
└── frontend/                # Added in platform milestone
```

## 11. Architecture Decision Records to create

- ADR-001: Notebook-first learning and reusable Python modules.
- ADR-002: LLM planner has no execution privilege.
- ADR-003: Decimal/Pydantic financial domain.
- ADR-004: Approval bound to canonical digest and persisted state.
- ADR-005: SQLite early, PostgreSQL platform; graph checkpoint vs business ledger.
- ADR-006: PayPal sandbox first and separate draft/send workflows.
- ADR-007: LangGraph introduced only after base tool boundary works.

## 12. Primary technical sources

Official references, to be checked for exact versions at build time:

- [OpenAI function calling](https://platform.openai.com/docs/guides/function-calling)
- [OpenAI Responses API](https://platform.openai.com/docs/api-reference/responses)
- [Official OpenAI Python SDK](https://github.com/openai/openai-python)
- [Pydantic](https://docs.pydantic.dev/latest/)
- [Python Decimal](https://docs.python.org/3/library/decimal.html)
- [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview)
- [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- [PayPal REST authentication](https://developer.paypal.com/api/rest/authentication/)
- [PayPal Invoicing API](https://developer.paypal.com/docs/api/invoicing/v2/)
- [FastAPI](https://fastapi.tiangolo.com/)
- [PostgreSQL](https://www.postgresql.org/docs/)
- [Jupyter](https://docs.jupyter.org/)

**Implement only the current accepted milestone**; these references describe the intended eventual stack.
