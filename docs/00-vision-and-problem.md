# 00 — Vision and Problem Statement

**Project:** FlowPilot AI — financial workflow copilot for freelancers and small businesses  
**Status:** Proposed product; architectural goals are not measured results.

## 1. Core mission

> Make routine financial administration easier without giving an LLM unchecked authority to perform consequential financial actions.

A business owner should be able to write a request like **“Prepare an invoice for Rahul for $200 with a 10% discount”**, review the exact calculated outcome, approve it, and see a truthful record of what actually happened. The AI **proposes** the action; deterministic services validate and calculate; the owner authorizes; the integration performs and verifies the operation.

## 2. Target users and jobs to be done

- **Freelancers:** create and track invoices without navigating multiple forms.
- **Small-business operators:** prepare repetitive financial paperwork and see operational status clearly.
- **Developers and reviewers:** inspect workflow state, approval history, failures, and sandbox evidence.

This is a workflow assistant, **not** a bookkeeper of record, tax adviser, investment adviser, money transmitter, or autonomous payment engine.

## 3. Four concrete user problems

### A. Repetitive manual entry
Invoice details are often scattered across chat/messages and forms. Manual transcription costs time and invites amount or recipient mistakes.

### B. Unreliable natural-language interpretation
An LLM can misunderstand currency, discounts, customer identity, and action verbs such as **draft**, **send**, and **mark paid**. A plausible sentence is not proof that the action happened.

### C. Unsafe automation
An agent that both plans and executes without a permission boundary could create or send a financial document with incorrect terms or to the wrong recipient.

### D. Poor operational traceability
If a request fails, retries, or is resumed, the user may not know whether an invoice is only proposed, created as a draft, sent, or actually paid.

## 4. FlowPilot's architectural guarantees

| Intended guarantee | Enforcement mechanism | Verification requirement |
| --- | --- | --- |
| **G1 — Correct financial calculations** | Strict input schemas, `Decimal`, deterministic domain services | Test currency, rounding, bounds, discounts, invalid numerics |
| **G2 — Controlled side effects** | Explicit approval bound to canonical payload and server-side authorization | Negative tests show unapproved actions cannot execute |
| **G3 — No invented completion state** | Tool results + PayPal sandbox reconciliation, explicit status mapping | Draft never reported as sent; sent never reported as paid |
| **G4 — Safe retry and resume** | Durable workflow state, idempotency, execution records | Repeated or concurrent resumes do not duplicate local operations |
| **G5 — Privacy-conscious implementation** | Data minimization, secret isolation, redacted traces, synthetic fixtures | Repo and log scans; review model inputs and storage boundaries |

These are **design targets**, not statements that the current system already satisfies them. No absolute “zero leakage” or “exactly once external calls” claim is made.

## 5. Core use case and non-goals

**Initial end-to-end use case**
1. User requests draft invoice creation in natural language.
2. Agent proposes a structured `create_invoice_draft` tool call.
3. Python validates values, computes financial totals and persists an immutable proposal.
4. User reviews a preview and expressly approves.
5. For the initial notebook phase, a **mock** tool creates a synthetic invoice record.
6. Later, PayPal **sandbox** API performs a real sandbox draft operation with a separately authorized send action.
7. UI displays a status verified against the executor/provider, not invented by the model.

**Explicit non-goals for MVP:** real-money movement, autonomous payments, financial advice, automated sending without an explicit approval, multi-currency conversion, tax-law compliance claims, complex accounting reconciliation, or production financial account access.

## 6. Measurable success criteria

- **Correctness:** 100% pass rate for specified domain invariant tests and known adversarial cases (test-scope claim, not universal guarantee).
- **Authorization:** all consequential actions require a recorded approved proposal with identical canonical digest.
- **Reproducibility:** notebook examples work top-to-bottom in a clean Conda kernel without private information; live-provider tests are opt-in.
- **Honest state:** every displayed action status links to stored execution/provider evidence.
- **Recovery:** a deliberately interrupted workflow resumes safely without duplicating mock records; later sandbox retry semantics are verified separately.
- **Latency:** instrument individual stages before setting numeric service-level targets; optimize based on actual data rather than unsupported promises.

## 7. Product principle

**Model proposes → domain validates → human approves → authorized tool executes → platform verifies → audit records.**

This order is the heart of FlowPilot. Any subsystem design that permits a model or notebook cell to bypass approval contradicts the mission.

## 8. Dependencies and decisions

Read next: [`01-proposed-solution.md`](01-proposed-solution.md) and [`02-system-architecture.md`](02-system-architecture.md). Provider availability, API features, and package compatibility must be checked against official documentation at implementation time.
