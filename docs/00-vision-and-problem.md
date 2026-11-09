# 00 — PayPilot: Vision and Problem Statement

> **Status:** Approved product direction / target capabilities, **not** an implementation claim  
> **Product:** PayPilot (formerly FlowPilot) · PayPal AI Hackathon 2026  
> **Document authority:** Problem, audience, scope, desired outcomes; engineering contracts are in `02`–`09`.

## 1. Mission

> **Turn ordinary-language financial administration into accurate, approval-controlled, verifiable PayPal workflows.**

A freelancer should be able to request: “Prepare an invoice for Rahul for $200 with a 10% discount,” review the exact financial terms, provide missing information, approve the specific operation, and see a truthful PayPal Sandbox outcome. The model proposes, deterministic code calculates, the authorized user approves, the backend executes, and the provider confirms.

PayPilot is **not** a payment processor, autonomous money mover, accounting or tax adviser, escrow service, or universal financial agent.

## 2. Audience and jobs to be done

| User | Primary job | Observable success |
|---|---|---|
| Freelancer / independent professional | Prepare and track customer invoices from plain language | An approved invoice draft appears in PayPal Sandbox with a recorded provider ID |
| Micro-business operator | Discover unpaid invoices and view receivables | Clear status views derived from verified provider records |
| Developer / judge | Understand how AI actions are bounded | Inspect reproducible tests, approval records and correlated execution events |

## 3. Problems

1. **Manual repetition:** Entering the same customer, item and amount information in multiple interfaces wastes effort.
2. **LLM uncertainty:** A model may invent a currency, payee, discount, tool argument or payment status.
3. **Excessive agency:** A chat instruction must never bypass financial validation, explicit approval or ownership checks.
4. **Ambiguous provider outcomes:** Network timeout does not prove that an invoice was—or was not—created.
5. **Poor visibility:** Users need an understandable record of proposed, approved, submitted and verified outcomes.

## 4. Product promise and design guarantees

| ID | Target invariant | Enforcement | Evidence needed |
|---|---|---|---|
| G1 | Financial totals are deterministic | `Decimal`, bounded currency/discount, documented rounding | Domain edge-case tests |
| G2 | No unapproved consequences | Immutable digest, signed-in approver, server policy, allowlisted executor | Rejection, tamper, expiry and replay tests |
| G3 | No invented external success | Real provider response/status, uncertainty and reconciliation | Sandbox logs and status lookups |
| G4 | Durable and replay-resistant | DB transactions, operation ledger, checkpointing, conditional retries | Restart/concurrency fault tests |
| G5 | Privacy-conscious | Scoped access, minimum model context, redacted logs | Secret scan and tenant access tests |
| G6 | Understandable UX | Proposal preview, timeline, actual invoice ID and status | End-to-end demonstration |

These are **acceptance goals**, not measured achievements. Do not claim absolute exactly-once distributed execution or universal safety.

## 5. Product flow

**Ask → Interpret → Validate → Review → Approve → Execute → Verify → Analyze.**

Example: amount `$200.00`, discount `10%` ⇒ domain-computed total `$180.00`. If the user omits recipient email or another PayPal-required field, the application asks instead of guessing. For the existing initial training module the result is **MOCK**, visibly labeled; the hackathon demo must demonstrate a real **SANDBOX** call.

## 6. MVP versus stretch scope

**P0 (must work):** real model-selected typed invoice proposal; exact calculations; immutable review and approval; a PayPal Sandbox draft `id`; verified status; safe failure paths; basic working UI; reproducible run instructions.

**P1 (improves hackathon entry):** invoice retrieval/listing, read-only receivables dashboard (AG Studio), workflow timeline, basic status reconciliation, separate approved send if implemented/tested.

**P2 (optional):** reminder drafts, approved sends, AI dashboard-editing, webhook push updates, deeper analytics.

**Explicitly excluded:** production transfers, captures, payouts, refunds, account aggregation, multi-currency conversion, financial advice, automated collections or direct LLM execution.

## 7. Success measures

- **Correctness:** all specified `Decimal` and validation tests pass; correct USD cents in the example.
- **Authorization:** every externally consequential execution links to a valid matching approval, verified server-side.
- **Provider evidence:** the actual sandbox draft ID and fetched invoice status are visible with timestamps.
- **Recovery:** a forced timeout/restart never causes a false success claim; unknown outcomes are reconciled.
- **Clarity:** a reviewer can distinguish `PROPOSED`, `APPROVED`, `DRAFT_CREATED`, `SENT`, and `PAID` when verified.
- **Reproducibility:** clean setup, tests, and a functional demo; offline mocks are conspicuously labeled.

## 8. Alignment with hackathon

The official challenge requires **meaningful PayPal Sandbox + AI integration** and a **working** prototype. Evaluation themes: technological implementation, design, potential impact, innovation, and presentation. We will focus on depth and evidence, not the number of sponsors integrated. See `11-hackathon-submission.md` and [official rules](https://paypalaihackathon.devpost.com/rules).

## 9. Guiding principle

**The model proposes; the application validates; the user authorizes; the executor performs; PayPal verifies; the ledger explains.**

**Next:** [`01-proposed-solution.md`](01-proposed-solution.md).
