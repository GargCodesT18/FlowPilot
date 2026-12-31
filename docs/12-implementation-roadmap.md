# FlowPilot implementation roadmap

Each phase preserves the earlier safety checks. The target architecture and historical hackathon notes describe future work. Use this sequence for implementation.

## 1. Completed foundation

The offline planner proposes one synthetic USD invoice. Pydantic validates the tool arguments, Python computes the total in Decimal, and the original SQLite ledger binds an explicit decision to an immutable proposal. See the [Phase 1 evidence](agent-tool-execution-verification.md). The optional existing OpenRouter path remains separate.

## 2. Workflow and provider integration

The [workflow runner](04-workflow-lifecycle.md) adds durable review interrupts, scoped transactions, restart recovery and one execution claim. SQLite and the mock executor are the defaults. Supabase PostgreSQL and PayPal sandbox draft creation are explicit backend choices.

**Local gate passed.** All 157 offline tests and four fresh-kernel notebooks passed. The suite covers restart, stale or unauthorized decisions, concurrent claims, scoped OAuth and recovery without a second create.

**External gate passed for the isolated sandbox.** [Independent logins, RLS, rollback and concurrent claims](04-workflow-lifecycle.md#live-phase-2-verification) passed. PayPal returned one [verified sandbox draft](05-paypal-integration.md#verified-sandbox-result) following a separately approved replacement for a rejected request. Production operations and Phase 3 remain outside this verification.

## 3. Full-stack application | local verification passed, hosted gates open

The [Phase 3 implementation and release checklist](16-phase3.md) covers the authenticated API, TypeScript workspace, mock workflow and sandbox verification boundary. Verify the hosted identity and tenant paths, signed webhook delivery, rollback and restore in an approved isolated environment before public use. Shared state is required before scaling.

Authenticate users and resolve membership server-side. Add the FastAPI boundary and a review UI showing exact recipient, amount, currency, discount, expiry, action and provider. Protect decisions against unauthorized access, CSRF and replay. Define retention, backup and recovery, deployment controls and shared checkpoints before scaling beyond one host. Verify the signed-in flow end to end with the mock planner.

## 4. Final AI integration | locally implemented, live acceptance open

See the [verification report](18-release-verification.md). Two-user development authentication and isolation passed. One operator-verified free model tool call passed after four historical 404s. Offline parsing remains the default. The operator corrected the receiver certificate and a fresh boot passed. PayPal subsequently reported HTTP 400. Receipt confirmation, hosted restoration and application deployment remain open.

Evaluate real model-selected calls against the deterministic fixtures after the signed-in application is safe. Minimize data sent to the model, enforce the tool allowlist, test ambiguous and malicious requests and measure reliability and cost. Keep approvals and provider execution in application code. Any send, money movement or production provider capability requires a separate decision.
