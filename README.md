<div align="center">

# FlowPilot

**Invoice drafts with human approval and a traceable execution history.**

![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square)
![LangGraph](https://img.shields.io/badge/LangGraph-24514E?style=flat-square)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square)

[Product tour](#product-tour) · [Quick start](#quick-start) · [Architecture](#architecture) · [Verification](#verification) · [Docs](docs/README.md)

</div>

## Operations dashboard

Eight drafts total **USD 8,378.50** in this demo. Three more requests await approval. The dashboard separates draft value from pending work so reviewers can see what needs attention.

![Overview with seven days of draft volume, workflow states and recent recipients](docs/screenshots/overview.png)

A message like “Invoice Ember Studio for USD 200 with 10% off” leaves two operational questions. Who approved the final amount? If the connection drops, is it safe to try again?

FlowPilot calculates the total on the server, ties approval to the exact terms and records each attempt. If the provider outcome is uncertain, the workflow waits for verification. **The local demo uses synthetic data and mock drafts. It never sends invoices or moves money.**

## Product tour

[Prepare](#prepare-a-request) · [Review](#review-the-terms) · [Trace](#trace-a-workflow) · [Mobile](#mobile-workspace) · [Run locally](#quick-start)

### Prepare a request

The task assistant shows the format the offline parser accepts. Enter a recipient, USD amount and discount, then preview the proposal. The optional description stays inside FlowPilot.

![Task assistant with the Ember Studio request and a checklist for reviewing the proposal](docs/screenshots/assistant.png)

### Prioritize approvals

Sort the queue by expiry to review time-sensitive requests first. The pending total shows how much draft value is waiting for a decision, and a reference search narrows the list to one proposal.

![Three pending approvals worth USD 4,132.00 sorted by soonest expiry](docs/screenshots/approvals.png)

### Review the terms

Ember Studio’s 10% discount brings the total from USD 200 to **USD 180.00**. The reviewer can reject the request or authorize a mock draft. The server uses the review digest to bind that decision to this version of the proposal.

![Ember Studio proposal showing the calculated total, expiry, review digest and decision buttons](docs/screenshots/detail.png)

### Confirm the draft

A separate Demo Studio example shows a completed run. The draft reference sits beside the approval and execution history so a reviewer can connect the result to the decision that authorized it.

![Demo Studio mock draft with four recorded states from review to creation](docs/screenshots/execution.png)

### Find an execution attempt

Search by recipient or reference, filter by status and sort by amount to investigate a draft. Each row represents a draft attempt. A draft reference confirms creation only, never payment.

![Transactions list with mock draft references, creation times, discounts and USD totals](docs/screenshots/transactions.png)

### Trace a workflow

Select a workflow and step through its recorded events. The explorer calculates intervals from timestamps so operators can distinguish time spent waiting for approval from time spent executing. Events in the same second show no measurable gap.

![Three.js event path with the approval selected, timing summaries and a matching workflow list](docs/screenshots/distribution.png)

### Inspect the audit log

Filter the timeline by recipient or reference to reconstruct a decision across events. Account activity appears separately, keeping sign-ins distinct from changes to invoice state.

<p align="center">
  <img src="docs/screenshots/audit-log.png" width="760" alt="Full audit timeline with timestamped workflow events and a separate account activity panel">
</p>

### Mobile workspace

On a narrow screen, navigation moves above the editor and the proposal checks stack below it. The request format and manual entry option remain available while preparing a draft.

<p align="center">
  <img src="docs/screenshots/mobile.png" width="340" alt="Mobile task assistant with compact navigation, an editable invoice request and stacked validation guidance">
</p>

## Quick start

Run the populated demo with **Conda** and **Node.js 24**. Start in the repository root. The initial dependency installation needs network access. The demo itself runs offline without provider credentials.

```sh
conda env create -f environment.yml
conda activate ai-backend
cd frontend
npm ci --ignore-scripts
npm run build
cd ..
```

**PowerShell**

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m scripts.demo
```

**macOS or Linux**

```sh
PYTHONPATH=src python -m scripts.demo
```

Open `http://127.0.0.1:8000`, choose **Enter local demo** and select **Plan a task**. Try this request.

> Invoice Ember Studio for USD 200 with 10% off; description: Brand strategy

Preview the **USD 180.00** total and choose **Create Mock draft**. Find the reference in **Transactions**, then open **Workflows** to inspect the approval event. Stop the server with Ctrl+C. The temporary SQLite workspace is discarded on shutdown.

## Architecture

The [TypeScript workspace](frontend/) presents the review. The [Python backend](src/flowpilot/) owns the financial rules, authorization and execution. Both planning modes pass through the same validation boundary.

```mermaid
flowchart TD
    UI["TypeScript workspace"] --> API["FastAPI session"]
    API --> Local["Offline parser"]
    API --> Model["Optional OpenRouter tool call"]
    Local --> Rules["Pydantic and Decimal"]
    Model --> Rules
    Rules --> Flow["LangGraph workflow"]
    Flow --- State[("SQLite checkpoints")]
    Flow --> Ledger[("Application ledger")]
    Ledger -->|Approved claim| Draft["Mock or PayPal Sandbox draft"]
```

- **Financial validation.** The backend checks tool names and arguments against the request, then computes the discounted USD amount with Python `Decimal`. A model can propose terms but cannot grant approval.
- **Tenant isolation.** The local demo simulates identity. The development integration uses Supabase Auth, restricted PostgreSQL roles and row-level security to scope ledger access by tenant and actor.
- **Recovery.** LangGraph checkpoints preserve workflow progress. The ledger holds the authoritative decision and operation history, so resuming a workflow cannot grant permission to execute.

### Workflow lifecycle

```mermaid
flowchart TD
    Review["Needs review"] --> Approved
    Review --> Rejected
    Review --> Expired
    Approved --> Expired
    Approved -->|Atomic claim| Executing
    Executing --> Failed
    Executing --> Draft["Draft created"]
    Executing --> Unknown["Verification pending"]
    Unknown -->|Verified independently| Draft
```

**What happens if two workers try to execute?** The [ledger](src/flowpilot/store.py) checks the approval event, digest, scope and expiry in the same transaction that moves an approved operation to `EXECUTING`. A second claim no longer sees an approved operation.

The provider call happens outside that transaction. If the outcome is unknown, FlowPilot requires reconciliation before treating the draft as created. The sandbox webhook receiver verifies signatures and stores deduplicated receipts for a separate worker. A receipt cannot authorize a new draft.

[System design](docs/02-system-architecture.md) · [Recovery](docs/04-workflow-lifecycle.md) · [Security model](docs/07-security-and-threat-model.md) · [PayPal integration](docs/05-paypal-integration.md)

## Verification

The [release verification record](docs/18-release-verification.md) documents the following local results and the scope of each check.

| Check | Recorded result |
| --- | --- |
| Python | **292 passed**, including duplicate decisions, crash recovery and scoped receipts |
| Frontend | **8 passed** and TypeScript build succeeded |
| Edge receiver | **18 passed** offline with Deno |
| [Jupyter notebooks](notebooks/) | **6 executed** in fresh offline kernels |
| Browser | Desktop and mobile journeys at 1366 and 390 pixels, with zero axe violations in the tested states |

### Sandbox status and limitations

Development checks demonstrated two-user isolation and one PayPal Sandbox draft. A separate OpenRouter run produced a validated USD 180.00 proposal without executing it. These individual runs establish feasibility only.

**Production readiness remains open.** Signed webhook redelivery through durable storage and worker reconciliation still needs end-to-end verification. Hosted restore testing and a managed security scan also remain outstanding.

[Back to top](#flowpilot) · [Developer onboarding](docs/15-developer-onboarding.md) · [All documentation](docs/README.md)
