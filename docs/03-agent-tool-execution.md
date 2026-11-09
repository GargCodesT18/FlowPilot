# 03 — AI Agent Tool Calling and Safe Execution

**Status:** First implementable vertical slice.  
**Dependencies:** root `AGENTS.md`, [`00-vision-and-problem.md`](00-vision-and-problem.md), [`01-proposed-solution.md`](01-proposed-solution.md), [`02-system-architecture.md`](02-system-architecture.md).  
**Environment:** Windows / Conda `flowpilot-ai`, Python 3.11.  
**Work mode:** Jupyter notebook-first, importable production-ready Python modules.  
**Strict boundary:** this document specifies the FIRST vertical slice only: mock executor, no LangGraph, PayPal, FastAPI or frontend in this slice. Subsequent phases are authorized by `12-implementation-roadmap.md`.

## 1. Objective

Deliver a working and verifiable **agent/tool boundary** using a genuine LLM function call, a typed invoice proposal, deterministic financial calculations, an explicit approval decision and an allowlisted mock executor. Demonstrate all behaviors from notebooks and unit tests. The actual LLM call may be skipped only when no authorized credentials/network access exists; it may not be replaced silently with simulated data.

**Reference request:** `Prepare an invoice for Rahul for $200 with a 10% discount.`  
**Correct proposed total:** USD `180.00`; no real invoice is created.

## 2. Tool call vs tool execution

A language model **requests** an operation through a structured function-call response; the application parses and validates the name/arguments, saves a proposal and only invokes a tool after an explicit gate. Never expose a general-purpose execution tool or accept a model-provided URL, executable code, SQL query or shell command. The actual external action is controlled by application code, not by the model.

## 3. Required modules

| Module | Interface / responsibility | Primary checks |
| --- | --- | --- |
| `src/flowpilot/domain/invoice.py` | `InvoiceDraftInput`, exact `calculate_invoice()` | amount, discount, currency, rounding |
| `src/flowpilot/agents/invoice_planner.py` | `plan_invoice(text) -> ToolProposal` with injected model client | real tool call, parse failures, unknown/multiple calls |
| `src/flowpilot/tools/registry.py` | Explicit `create_invoice_draft` allowlist | strict schema and tool dispatch |
| `src/flowpilot/services/proposals.py` | Immutable proposal and canonical digest | durable creation and expiration |
| `src/flowpilot/services/approval.py` | Approve/reject and authorize executor | exact digest, state and replay protection |
| `src/flowpilot/persistence/sqlite_store.py` | Transactions and uniqueness | concurrent claim safety |
| `tests/` | Unit + mock integration coverage | negative/security cases |

Use dependency injection for the model client and tool adapter. Source modules should not depend on notebook globals. Keep provider adapters replaceable.

## 4. Financial domain contract

| Field | Rule |
| --- | --- |
| `customer_name` | Required trimmed, nonempty, <= 100 characters |
| `amount` | Positive finite decimal, max USD 1,000,000, up to two fractional digits |
| `currency` | `USD` only in this vertical slice |
| `discount_percent` | Finite decimal, 0 inclusive to 100 exclusive |
| `description` | Optional, bounded string |

For amount USD `200.00` and 10% discount:

```text
subtotal = Decimal('200.00')
discount_value = Decimal('20.00')
total = Decimal('180.00')
```

Establish and test a documented currency rounding rule (for example `ROUND_HALF_UP` at the final cent); never use floats in money calculations. Serialize exact decimal strings in JSON.

**No invention policy:** if the request omits essential data, provide a clarification/failure result, not a fabricated email, currency, tax treatment or payment status.

## 5. LLM planner contract

Use the official OpenAI Python SDK and Responses API function-call capabilities, consulting the current version-matched docs before coding. Register one allowable function named `create_invoice_draft`. The schema must specify invoice inputs; the LLM should not produce a trusted total or approval flag. The model call should return a typed proposal or a safe error result.

Required planner behavior:

1. Send bounded, minimized user text and narrowly defined instructions.
2. Request the registered tool schema according to SDK-supported format.
3. Extract **actual** model function-call objects from the response.
4. Reject unsupported names, missing calls, multiple conflicting calls, malformed JSON and schema failures.
5. Validate with Pydantic and domain rules. A strict model response schema does **not** replace runtime validation.
6. Persist an immutable proposal; do not execute in the planner.
7. Use controlled retries/timeouts and safe error messages. Do not print API keys, entire response payloads or sensitive prompts.

**Offline:** a fake client and fixtures are acceptable for tests but must visibly say **SIMULATED**.  
**Live:** if no key is configured, a live notebook cell should mark **SKIPPED / NOT VERIFIED**, not falsely report success.

## 6. State and approval contract

```mermaid
stateDiagram-v2
    [*] --> PROPOSED
    PROPOSED --> REJECTED: user rejects
    PROPOSED --> EXPIRED: deadline
    PROPOSED --> APPROVED: exact revision approved
    APPROVED --> EXECUTING: atomic claim
    EXECUTING --> MOCK_DRAFT_CREATED: mock result persisted
```

Persist `proposal_id`, canonical validated payload, payload digest/revision, creation/expiry times, current state, and execution record. Reject approval of expired, rejected, unknown or modified proposals.

The **approval service must reload** the canonical proposal and verify the exact digest on every execution attempt. Notebook-level confirmation is suitable only for the local educational phase; authenticated user approval is a separate web-backend requirement.

**Replay:** use a DB uniqueness constraint and transactionally protected execution claim; repeat approval returns an existing execution record, not a second draft. Distinguish mock-record uniqueness from an impossible universal exactly-once network promise.

## 7. Required notebooks

### `notebooks/01-function-calling.ipynb`
Explains the differences between a chatbot, an LLM-selected tool call, an actual Python tool, and authorization. Demonstrates a **synthetic** tool call offline, strict validation, and Decimal calculation. Must run on a fresh kernel without a network or key.

### `notebooks/02-invoice-agent.ipynb`
Demonstrates an authentic LLM tool call when explicitly opted in, prints only sanitized tool name/validated arguments, creates a persisted invoice proposal, presents a human-readable preview, and requests explicit approval before **mock** draft execution. Includes a rejection path. Skips live functionality explicitly if unavailable.

### `notebooks/03-agent-safety-evaluation.ipynb`
Runs offline boundary tests for invalid amounts, NaN/infinity, discount bounds, unsupported tools, malformed model arguments, prompt injection text, stale approval digest, expired proposal, repeated approval, concurrent claims, and safe simulated provider failure. Shows actual pass/fail counts.

**All notebooks:** correct Conda kernel, top-to-bottom execution with `nbclient` where feasible, no hidden state, no credential/PII outputs, explanatory Markdown, actual verification and limitations section.

## 8. Implementation sequence

1. Inspect root `AGENTS.md`, docs, existing modules, notebooks and git status. Do not overwrite existing work.
2. Confirm/create dedicated `flowpilot-ai` environment; add compatible `environment.yml`, `pyproject.toml`, `.env.example`, `.gitignore`.
3. Implement pure invoice domain and exact tests.
4. Implement typed tool schema, allowlisted registry and fake planner tests.
5. Implement optional real OpenAI planner with real function-call response handling.
6. Implement canonical proposal, persistence, expiration, digest and approval service.
7. Implement idempotent mock executor, with no PayPal or outbound financial service calls.
8. Create and execute all offline notebooks and opt-in live notebook, as available.
9. Run pytest, review diff for secrets/sensitive outputs and write `docs/agent-tool-execution-verification.md` with actual evidence.
10. Stop for review before beginning LangGraph.

## 9. Acceptance test matrix

| Scenario | Pass condition |
| --- | --- |
| Valid example | Preview shows USD 180.00; not auto-executed |
| Valid fake LLM tool call | Validated proposal from explicit simulated response |
| Real model call | Actual SDK response contains a selected function call; or clearly skipped |
| Unknown tool | Reject; no execution |
| Multiple/unparseable calls | Reject or clarification; no execution |
| Missing recipient or currency | Do not invent values |
| Invalid monetary inputs | Reject zero, negative, NaN, infinity, excessive precision/amount, bad discounts |
| No approval | No execution record |
| Explicit rejection | Terminal rejection, zero execution records |
| Expired or stale digest | Reject |
| Repeated or concurrent approvals | At most one local mock execution record |
| Prompt injection | Tool/approval boundaries cannot be bypassed |
| Mock-only mode | No outbound payment/PayPal call |
| Offline notebooks | Execute with clean kernel |
| Full automated tests | `pytest -q` evidence recorded |

## 10. Resources: official documentation only by default

- [OpenAI function calling](https://platform.openai.com/docs/guides/function-calling)
- [OpenAI Responses API](https://platform.openai.com/docs/api-reference/responses)
- [Official Python SDK](https://github.com/openai/openai-python)
- [Pydantic v2](https://docs.pydantic.dev/latest/)
- [Python decimal](https://docs.python.org/3/library/decimal.html)
- [Jupyter](https://docs.jupyter.org/)
- [nbclient](https://nbclient.readthedocs.io/)
- [Conda](https://docs.conda.io/)
- [pytest](https://docs.pytest.org/)

Verify active versions and any version-specific method names at implementation time. Do not copy an outdated SDK snippet blindly.

## 11. Exact Codex task

> Read the root `AGENTS.md` and `docs/README.md`, then `docs/00-vision-and-problem.md` through `docs/03-agent-tool-execution.md`. Inspect the repository before modifying it. Implement only the safe agent/tool-execution vertical slice using Conda Python 3.11, typed and testable Python source modules, SQLite-backed proposal persistence, exact Decimal finance rules, a genuine OpenAI tool-call planner behind an opt-in live test path, an allowlisted mock tool, an immutable-payload approval gate, replay protection, and three clearly documented Jupyter notebooks. Verify real SDK conventions against current official docs. Do not implement LangGraph, PayPal, FastAPI or frontend yet. Run offline tests/notebooks, inspect for secrets and privacy leaks, and record actual results and limitations in `docs/agent-tool-execution-verification.md`.


## 12. PayPilot v2.0 compatibility note

This document is intentionally scoped to the initial **safe agent/tool boundary** and is not a global prohibition on later modules. For production integration follow `04-workflow-lifecycle.md`, `05-paypal-integration.md`, `06-data-model-and-apis.md` and the phase gates in `12-implementation-roadmap.md`. The Python import path `src/flowpilot/` is retained until an explicit refactor is verified with tests; the product brand is PayPilot. All sandbox/provider claims require real test evidence.
