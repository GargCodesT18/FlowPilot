# 13 — Architecture Decision Records (ADRs) and Open Questions

> **Status:** Proposed and previously agreed choices. Update individual decisions when implementation diverges.  
> **Notation:** `ACCEPTED` = design direction; **not** verified code.

## ADR-001 — Modular monolith, not microservices

**Status:** ACCEPTED. **Decision:** FastAPI services, domain, LangGraph and PayPal adapter live within a modular Python application; Next.js is separate frontend. **Reason:** Faster build/debug under deadline, fewer security and deployment boundaries. **Tradeoff:** Independently scaling worker tasks is postponed.

## ADR-002 — One financial AI planner, not a multi-agent finance swarm

**Status:** ACCEPTED. **Decision:** OpenAI planner proposes typed operations; LangGraph manages deterministic states. **Reason:** Multiple finance agents raise coordination, cost and attack surface without a demonstrated need. **Note:** AG Studio has a separate **UI analytics agent framework** for dashboard editing; it must never share financial-write authority.

## ADR-003 — Financial correctness is application-owned

**Status:** ACCEPTED. **Decision:** Pydantic v2 and `Decimal`; money in JSON strings; USD MVP. **Reason:** Model-generated totals and float arithmetic are not reliable financial truth. **Tradeoff:** More explicit validation and clarification.

## ADR-004 — Exact immutable human approval

**Status:** ACCEPTED. **Decision:** Canonical payload version and digest; authenticated user; expiry; unique operation; server policy rechecks on every execution. **Reason:** Prevent confused-deputy, stale approval and tampering. **Tradeoff:** Extra review step.

## ADR-005 — LangGraph checkpoints ≠ payment ledger

**Status:** ACCEPTED. **Decision:** Checkpointer persists orchestration; PostgreSQL business tables own proposal, approval, operation, provider proof and audit. **Reason:** Interrupt/resume alone cannot guarantee remote exactly-once side effects.

## ADR-006 — PayPal Invoicing v2, sandbox only

**Status:** ACCEPTED. **Decision:** Create + GET invoice first; list and separate approved send later. **Reason:** Focused meaningful PayPal + AI demonstration. **Constraint:** Verify provider-specific idempotency and required fields; exclude real-money operations.

## ADR-007 — Notebook-first education, reusable module code

**Status:** ACCEPTED. **Decision:** Notebook examples import `src/flowpilot/` modules, which are usable from backend. **Reason:** Preserve experiment inspectability and reliable tests. **Note:** Rename Python package only as verified, intentional migration.

## ADR-008 — AG Studio, not generic chart proliferation

**Status:** ACCEPTED P1. **Decision:** Embedded receivables dashboard fed by authorized backend; optionally enable Studio Agent Framework through secure proxy. **Reason:** Better user understanding plus a relevant sponsor opportunity. **Constraint:** Do not block working invoice flow on trial/license or agent harness setup.

## ADR-009 — Supporting sponsor tools are not runtime dependencies

**Status:** ACCEPTED. **Decision:** APIMatic helps coding-agent API context; Postman tests/contracts; Render candidate for deploy. **Deferred:** Zapier, Elastic, Bryntum, Channel3, KERNEL, Astropods, Render Workflows. **Reason:** Avoid tool sprawl and duplicated orchestration. **Revisit:** only with measurable feature requirement.

## ADR-010 — Evidence-first public claims

**Status:** ACCEPTED. **Decision:** Every README, demo and submission feature claim must map to an actually passed test or observed provider event; distinguish MOCK, SANDBOX and PROPOSED. **Reason:** Trustworthy evaluation and maintainable engineering.

## ADR-011 — Identity and tenancy

**Status:** OPEN before public authenticated deployment. **Options:** standard auth provider or secure local demo accounts. **Must decide:** how actor→tenant membership, rate limits, CSRF/JWT verification and demo-account credentials are enforced. **Blocker:** do not expose write endpoints unauthenticated.

## ADR-012 — AG Studio licensing and judge access

**Status:** OPEN. **Must verify:** trial/license validity, license configuration and deploy availability through judging period. **Fallback:** conventional authorized invoice table without Studio agent.

## ADR-013 — Provider retry/idempotency

**Status:** OPEN per endpoint. **Must verify:** exact PayPal Invoicing methods supporting `PayPal-Request-Id`, response semantics, reconciliation lookups and any constraints. **Fallback:** fail safely into `UNKNOWN` and operator-controlled reconcile rather than unsafe duplicate create.

## ADR-014 — Database platform / hosting budget

**Status:** OPEN. **Must verify:** Render service/free credits/billing, persistent PostgreSQL plan and demo continuity. **Fallback:** reproducible local setup as accepted by hackathon with clear instructions.

## ADR-015 — License ownership

**Status:** OPEN owner confirmation. Hackathon requires a top-level open-source license. This package includes a candidate MIT license for review; confirm copyright/licensing choice with repository owner before publication.

## ADR-017 — Phase 3 identity and delivery

For this single-host sandbox, serve strict TypeScript and FastAPI from one origin. This changes ADR-001's Next.js choice to avoid a second runtime and separate credential boundary. Use ADR-012's HTML table fallback plus an optional on-demand Three.js breakdown. No analytics AI. ADR-011 uses short opaque sessions after Supabase JWT verification, server-configured membership and one restricted tenant login per deployment. Local demo sessions are simulated. [Limits and release gates](16-phase3.md).

## Decision change template

```text
ADR-XXX: <short title>
Date/Owner/Status:
Context:
Options considered:
Decision:
Consequences / security impact:
Tests / rollout and rollback:
Affected docs and code:
Official sources:
```

## ADR-016 — Single-host Phase 2 workflow

**Accepted for local testing.** Keep LangGraph checkpoints on trusted local storage and group one immutable proposal and one draft operation per workflow row. Preserve canonical JSON money strings for the Phase 1 digest and use Decimal for all calculations. Keep the audit append-only for the database worker. A claimed operation with missing evidence requires reconciliation. Never retry the create based on checkpoint state. Use Supabase with tenant-specific logins only after isolation testing. Revisit shared checkpoints, authenticated membership and provider onboarding before a hosted rollout.
