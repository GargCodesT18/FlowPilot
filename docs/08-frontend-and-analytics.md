# 08 — Frontend, UX and AG Studio Analytics

The [current demo](../README.md) offers editable requests with an optional internal description and a reset control. Workflow filters update both the table and event picker. Inspect the selected path using mouse or arrow keys, with a 2D path for reduced motion or WebGL failure. Amber marks the longest positive recorded gap. Review time is distinct from execution. Unknown outcomes are labeled unconfirmed. The event schema contains no independent retry count, so the UI never infers retries from elapsed time. Refresh history to reload the scoped ledger.

The [current workspace](18-release-verification.md) uses TypeScript hash routes, an opt-in task assistant, exact draft totals, accessible date filters and an on-demand Three.js event path with a workflow selector, keyboard navigation, tilt and HTML alternatives. The proposed framework migration and AG Studio remain outside this build.

> **Status:** Product UX / frontend implementation specification. The UI cannot grant execution permission on its own.

## 1. Frontend stack and navigation

**Framework:** Next.js App Router, TypeScript, Tailwind CSS (proposed), accessible component primitives, AG Studio React for embedded analytics. Validate exact version and license terms before install; pin dependencies.

| Route/page | Purpose | Data source |
|---|---|---|
| `/` or `/dashboard` | Receivables overview, quick actions | Authorized backend analytics API |
| `/assistant` | Natural-language financial operations | Bounded backend OpenAI planner route |
| `/proposals/[id]` | Exact preview, approval/rejection, expiry | Canonical server proposal + revision |
| `/invoices` | Search/sort/filter provider invoices | Tenant-scoped backend invoice list |
| `/invoices/[id]` | Invoice details, provider status and timeline | Verified PayPal-derived records |
| `/activity` | Redacted chronological audit feed | Backend events |
| `/settings` | Sandbox status, demo identity | Backend config status **without secrets** |

## 2. Information architecture and components

- **AssistantPanel:** user prompt, pending/clarification, bounded and accessible input.
- **InvoiceProposalCard:** recipient email, currency, itemized lines, discount, final amount, expiry, immutable revision and digest (truncated only for display).
- **ApprovalControls:** one clearly labeled action per consequence: `Create PayPal sandbox draft`, `Send invoice (separate approval)`; reject, edit/revalidate, explicit button loading.
- **ExecutionTimeline:** `Requested → Proposed → Validated → Approved → Submitted → Verified`; differentiates `UNKNOWN` vs `FAILED`.
- **InvoiceDataGrid:** provider ID, customer alias, status, total, due date, last verified timestamp and filters.
- **ReceivablesDashboard (AG Studio):** total outstanding, status distribution, due-date buckets, invoice count; zero-row/empty/error states.
- **TrustBanner:** visually persistent “PayPal Sandbox / test data; no real money”.

## 3. Visual state behavior

| State | Required UX |
|---|---|
| Missing currency/email | Specific clarification, no hidden default |
| Pending approval | Exact immutable amounts and recipient; explicit action disclosure |
| Expired/stale proposal | Disable approval; regenerate proposal |
| Executing | Disable duplicate buttons; continue polling/streaming status |
| Provider draft created | Actual PayPal ID and draft label; never “paid” |
| Unknown outcome | Explicit “verification pending,” safe retry/reconciliation path |
| Error | Useful safe code and troubleshooting; no raw provider secrets |
| No invoices | Clear empty state, optional synthetic example labeled DEMO |

Use accessible contrast, labels and keyboard focus. Never hide an approval checkbox in chat or make a user think a read-only analysis is consent to send an email.

## 4. AG Studio integration

**Primary goal:** a polished embedded dashboard with at least three meaningful widgets using authorized normalized provider data. Sponsor guidance explicitly values Studio itself, custom widgets/theming and its Agent Framework—not only a plain grid.

```text
PayPal provider records (verified)
    -> FastAPI scoped invoice projection
    -> Next.js typed fetch
    -> AG Studio React data source
    -> filtered tables and dashboard widgets
```

**Suggested widgets:** Status donut/bar chart, outstanding by week, overdue count/amount tile, largest unpaid invoices table, verification freshness indicator. Use a coherent theme and let a user filter by status/date. Use currency labels and guard against mixing currencies.

### Optional AG Studio Agent Framework (P2)

The AG Studio Agent Framework contains built-in agents and chart/layout tools for **dashboard editing**. If enabled:

1. Integrate it through its current React SDK and registered AI module.
2. Route LLM requests to a **backend proxy** with auth, quotas and limited model context; never put OpenAI key in browser.
3. Restrict to read/visualization tools; keep it separate from PayPal invoice execution.
4. Only expose allowed datasets/columns; avoid PII and secrets in schema/tool results.
5. Record what dashboard operation was applied, not what the model merely proposed.

**Avoid copied examples calling OpenAI directly from the browser with an API key.** Official AG Studio guidance explicitly warns of this exposure.

## 5. TypeScript contracts and rendering principles

- Generate types from OpenAPI or define versioned runtime-checked DTOs; no `any` for invoice money/status.
- Monetary amounts travel as strings; convert for charting only in dedicated, currency-checked projection functions. Never use chart floats for financial posting calculations.
- Source-of-truth status is a backend-verified field with `last_verified_at`.
- Server routes should not leak internal errors to client components.
- Send/approve cannot be implemented as plain local-state toggles; actions call authenticated APIs.

## 6. React/Next.js and Three.js/GSAP implementation gates

- Clean navigation from chat to proposal to confirmation; rejects and expired states verified.
- No PayPal/OpenAI secrets in browser bundle or `NEXT_PUBLIC_*` variables.
- AG Studio trial/license evaluated for judge access through judging period.
- Charts display legitimate normalized data or are clearly labeled SAMPLE.
- Responsive and accessible main path; primary flow demonstrable on a desktop.

## 7. References

- [AG Studio React Quick Start](https://www.ag-grid.com/studio/react/quick-start/)
- [AG Studio Agent Framework](https://www.ag-grid.com/studio/react/ai/)
- [AG Studio Agent Quick Start](https://www.ag-grid.com/studio/react/ai-quickstart/)
- [AG Studio custom widgets](https://www.ag-grid.com/studio/react/custom-widgets/)
- [Next.js documentation](https://nextjs.org/docs)
- [TypeScript Handbook](https://www.typescriptlang.org/docs/handbook/intro.html)
- [WAI-ARIA Authoring Practices](https://www.w3.org/WAI/ARIA/apg/)
- [Three.js and GSAP based implementations](https://threejs.org/docs/ && https://gsap.com/docs/v3/)
