# FlowPilot

**AI-assisted invoice preparation with human approval**

FlowPilot turns a plain-language request into a USD invoice proposal. The server checks the terms, calculates the discount and asks a reviewer to approve the exact amount before creating a draft. Each draft links back to the request, decision and execution history.

**[292 Python tests passed · 8 frontend tests passed · 6 notebooks executed](#verification)**

The local demo runs offline with a rule-based parser, synthetic customers and mock drafts. OpenRouter planning and PayPal Sandbox draft creation are optional integrations. The demo never delivers invoices or moves money.

[Tech stack](#tech-stack) · [Product tour](#product-tour) · [Quick start](#quick-start) · [Architecture](#architecture) · [Docs](docs/README.md)

## Tech stack

| Layer | Technology | Role |
| --- | --- | --- |
| Workspace | TypeScript, CSS, Three.js | Invoice review, dashboard charts and interactive workflow history |
| API and validation | Python 3.11, FastAPI, Pydantic, Decimal | Validate proposals and calculate monetary amounts |
| Orchestration | LangGraph, SQLite | Pause for approval and resume from checkpoints |
| Identity and storage | Supabase Auth, PostgreSQL | Scope development records by tenant and operator |
| Integrations | OpenRouter, PayPal Sandbox | Propose invoice terms and create approved sandbox drafts |

## Product tour

Follow a request from the dashboard through review and execution. Select any screenshot to inspect the original image.

### Operations dashboard

The dashboard separates eight drafts worth **USD 8,378.50** from three requests awaiting approval. Reviewers can use the daily chart to spot changes in volume and the recent workflow list to find pending work.

<p align="center">
  <a href="docs/screenshots/overview.png"><img src="docs/screenshots/overview.png" width="720" alt="Overview with seven days of draft volume, workflow states and recent recipients"></a>
</p>

### Prepare a request

The task assistant shows the format the offline parser accepts. Enter a recipient, USD amount and discount, then preview the proposal. The optional description stays inside FlowPilot.

<p align="center">
  <a href="docs/screenshots/assistant.png"><img src="docs/screenshots/assistant.png" width="640" alt="Task assistant with the Ember Studio request and a checklist for reviewing the proposal"></a>
</p>

### Prioritize approvals

Sort the queue by expiry to review time-sensitive requests first. The pending total shows how much draft value is waiting for a decision, and a reference search narrows the list to one proposal.

<p align="center">
  <a href="docs/screenshots/approvals.png"><img src="docs/screenshots/approvals.png" width="640" alt="Three pending approvals worth USD 4,132.00 sorted by soonest expiry"></a>
</p>

### Review the terms

Ember Studio’s 10% discount brings the total from USD 200 to **USD 180.00**. The reviewer can reject the request or authorize a mock draft. The server uses the review digest to bind that decision to this version of the proposal.

<p align="center">
  <a href="docs/screenshots/detail.png"><img src="docs/screenshots/detail.png" width="640" alt="Ember Studio proposal showing the calculated total, expiry, review digest and decision buttons"></a>
</p>

### Confirm the draft

A separate Demo Studio example shows a completed run. The draft reference sits beside the approval and execution history so a reviewer can connect the result to the decision that authorized it.

<p align="center">
  <a href="docs/screenshots/execution.png"><img src="docs/screenshots/execution.png" width="640" alt="Demo Studio mock draft with four recorded states from review to creation"></a>
</p>

### Find an execution attempt

Search by recipient or reference, filter by status and sort by amount to investigate a draft. Each row represents a draft attempt. A draft reference confirms creation only, never payment.

<p align="center">
  <a href="docs/screenshots/transactions.png"><img src="docs/screenshots/transactions.png" width="640" alt="Transactions list with mock draft references, creation times, discounts and USD totals"></a>
</p>

### Trace a workflow

Select a workflow and step through its recorded events. The explorer calculates intervals from timestamps so operators can distinguish time spent waiting for approval from time spent executing. Events in the same second show no measurable gap.

<p align="center">
  <a href="docs/screenshots/distribution.png"><img src="docs/screenshots/distribution.png" width="510" alt="Three.js event path with the approval selected, timing summaries and a matching workflow list"></a>
</p>

### Audit log and mobile workspace

**Audit log.** Filter events by recipient or reference to reconstruct a decision. The separate account panel keeps sign-ins distinct from invoice activity.

**Mobile workspace.** Navigation moves above the request editor and the proposal checks appear below it, keeping the entry guidance accessible on a phone.

<p align="center">
  <a href="docs/screenshots/audit-log.png"><img src="docs/screenshots/audit-log.png" width="320" alt="Audit log with timestamped workflow events and account activity"></a>
  &nbsp;&nbsp;
  <a href="docs/screenshots/mobile.png"><img src="docs/screenshots/mobile.png" width="210" alt="Mobile task assistant with request editor and proposal checks"></a>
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
