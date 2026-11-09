# 12 — Implementation Roadmap, Dependencies and Code-Agent Tasks

> **Status:** Proposed sprint plan. Deadline: **13 Nov 2026 01:30 IST** (official 12 Nov noon PST).  
> **Instruction:** Prioritize a real end-to-end PayPal Sandbox invoice draft before dashboard sophistication.

## 1. Dependency-driven roadmap

```mermaid
flowchart LR
    P0[Phase 0: audit existing repo] --> P1[Phase 1: safe tool boundary]
    P1 --> P2[Phase 2: LangGraph + approval durability]
    P2 --> P3[Phase 3: PayPal Sandbox adapter]
    P3 --> P4[Phase 4: FastAPI + auth + PostgreSQL]
    P4 --> P5[Phase 5: Next.js E2E app]
    P5 --> P6[Phase 6: AG Studio + polish]
    P6 --> P7[Phase 7: QA, deploy, video, submission]
```

Implementation may overlap after interfaces stabilize, but **acceptance gates** cannot be skipped. Root `AGENTS.md` governs each Codex/Claude/other coding-agent task.

## 2. Milestone plan and exit criteria

| Milestone | Deliverables | Gate |
|---|---|---|
| **M0 — Audit** | Inventory real repo, current tests, dependency versions, git status; docs reconcile to reality | No incorrect claims, no lost user changes |
| **M1 — Planner and domain** | Pydantic schema, `Decimal` calculation, OpenAI tool proposal, allowlisted mock executor, notebooks | All `03` mock tests including rejection/replay pass |
| **M2 — Durable graph** | LangGraph nodes, interrupt/resume, SQLite or PostgreSQL checkpoints, immutable approvals | Restart, stale digest, duplicate claim tests pass |
| **M3 — PayPal** | OAuth, create+GET, adapter DTO, safe unknown, Postman collection | Actual sandbox ID/GET logged safely |
| **M4 — Product API** | FastAPI auth, tenant filters, PostgreSQL migrations, audit ledger | API integration + unauthorized negative tests |
| **M5 — Core web** | Next.js chat, preview, approval, timeline, working sandbox action | Playwright E2E primary journey passes |
| **M6 — Analytics** | AG Studio dashboard with authorized actual invoice data | Analytics filters work; no browser keys |
| **M7 — Delivery** | CI, deployment or verified setup, README, LICENSE, submission materials, video | All submission checks green |

If remaining time is short, skip M6 stretch and focus M3–M5 + M7; an unverified dashboard does not compensate for a broken PayPal flow.

## 3. Implementation tasks by file/module

| Workstream | Suggested files | Tests |
|---|---|---|
| Domain | `src/flowpilot/domain/invoice.py`, `contracts.py` | `tests/unit/test_invoice_math.py` |
| Planner | `src/flowpilot/agents/invoice_planner.py` | `tests/agents/test_tool_selection.py` |
| Security policies | `src/flowpilot/services/approval.py`, `proposals.py` | `tests/services/test_approval_policy.py` |
| Workflow | `src/flowpilot/orchestration/invoice_graph.py` | `tests/workflow/test_resume.py` |
| Provider | `src/flowpilot/integrations/paypal.py`, `mock.py` | `tests/integrations/test_paypal_fake_http.py` |
| Data | `src/flowpilot/persistence/` + Alembic migrations | `tests/db/test_tenant_scoping.py` |
| API | `backend/app/main.py`, `routers/`, `auth/` | `tests/api/test_invoice_routes.py` |
| Frontend | `frontend/app/`, `components/`, `lib/api/` | `frontend/e2e/` |
| QA | `notebooks/`, `.github/workflows/` | test commands + evidence report |

Suggested names must be adapted to actual existing files; **never overwrite files without inspection**.

## 4. Agent task protocol (mandatory)

Each code-agent request should follow:

```text
TASK: <single vertical slice and milestone ID>
READ: AGENTS.md, docs/README.md, relevant specs, latest evidence report
INSPECT: git status, relevant source, current tests and installed versions
VERIFY: official SDK/API documents listed in docs/14-authoritative-resources.md
PLAN: changed files, interfaces, data flow, side effects, failure modes
IMPLEMENT: smallest coherent patch, reuse modules, no unrelated rewrites
TEST: unit + integration + negative/security cases, actual commands/results
REPORT: modified files, test output, sandbox/mock flags, limitations, risks
STOP: if required credentials or unsupported provider capability is missing
```

No change to money rules, approval policy, data model, provider side effects or root tooling without corresponding docs/ADR/test update. Use API schemas rather than model intuition.

## 5. Time-boxed priorities

**Priority order:** real PayPal Sandbox integration and authoritative response → approval safety and replay protection → functional UI → verified documentation + recording → AG Studio enhancement → optional reminders/webhooks.

**Stop rules:** (a) stop new feature work once primary demo breaks; (b) do not introduce new infrastructure to pursue a sponsor award near submission; (c) any feature not verified is explicitly labeled planned and removed from claims; (d) preserve a known-working commit before cosmetic enhancements.

## 6. Milestone-specific handoff prompts

### A. Real PayPal adapter

> Read `AGENTS.md`, `docs/02-system-architecture.md`, `docs/05-paypal-integration.md`, `docs/06-data-model-and-apis.md` and `docs/07-security-and-threat-model.md`. Audit existing invoice service and tests. Implement only a typed sandbox Invoicing v2 adapter and tests; use the official current endpoint/schema docs, secure OAuth, bounded timeouts and verified response handling. Never enable production mode. Honor existing immutable approvals and local idempotency; only retry if documented for the endpoint. Add fake HTTP tests for 4xx/5xx/timeout plus opt-in real sandbox create + GET. Record what was actually run; do not fabricate a PayPal invoice ID or claim success without provider evidence.

### B. Next.js user flow

> Read `AGENTS.md`, `docs/08-frontend-and-analytics.md`, `docs/06-data-model-and-apis.md` and actual backend OpenAPI. Build a minimal responsive Next.js flow for AI prompt → canonical proposal → exact amount/recipient preview → approve/reject → verified operation status. Avoid browser API keys and bypassable frontend-only approval. Add typed API client, loading/error/expiry states and Playwright tests; document what is mocked vs PayPal-backed.

### C. AG Studio dashboard

> Inspect the existing Next.js UI and authenticated invoice listing endpoint. Read `docs/08-frontend-and-analytics.md`, official AG Studio React/AI Agent Framework docs and license requirements. Implement a polished read-only receivables dashboard from scoped provider-verified records with status/due-date widgets, filtering and a clear freshness indicator. If enabling Studio Agent Framework, proxy LLM requests through authenticated backend, restrict to dashboard-only tools and avoid PII. Demonstrate real Studio functionality; if unavailable, disclose that and preserve the core flow.

### D. Verification and demo

> Audit the actual implementation against `docs/09-testing-and-evaluation.md` and `docs/11-hackathon-submission.md`. Run tests, capture redacted results and known limitations, validate public setup or hosted demo from a clean browser, and produce a truthful features/tools list. Write `docs/evidence/YYYY-MM-DD-verification.md`. Do not claim PayPal actions, deployment, license validity or AG Studio integration without checking evidence.

## 7. Source-of-truth precedence

1. Security/financial invariants in root `AGENTS.md` and `docs/02-system-architecture.md`.
2. Active, applicable module spec (`03`–`10`).
3. Current verified official provider/SDK documentation.
4. Actual implementation/tests and accepted ADRs (update docs where they differ).
5. Suggestions/blog posts only for context—not API authority.

**Gate:** Working, honest and reproducible core is more valuable than adding many partially implemented tools.
