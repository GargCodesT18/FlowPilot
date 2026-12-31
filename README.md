<div align="center">
  <h1>FlowPilot</h1>
  <p><strong>Invoice preparation with human approval and an auditable execution history</strong></p>
  <p>
    <img alt="Python 3.11" src="https://img.shields.io/badge/Python-3.11-3776AB">
    <img alt="FastAPI" src="https://img.shields.io/badge/API-FastAPI-009688">
    <img alt="LangGraph" src="https://img.shields.io/badge/Workflows-LangGraph-24514E">
    <img alt="TypeScript and Three.js" src="https://img.shields.io/badge/UI-TypeScript%20%2B%20Three.js-3178C6">
  </p>
  <p>
    <a href="#quick-start">Quick start</a> ·
    <a href="#application-showcase">Showcase</a> ·
    <a href="#architecture">Architecture</a> ·
    <a href="#verification">Verification</a> ·
    <a href="#project-status">Project status</a>
  </p>
</div>

![FlowPilot dashboard showing synthetic invoice activity, draft volume, and the approval queue](docs/screenshots/overview.png)

## Overview

Invoice requests often arrive as short messages. Someone still has to confirm the terms, calculate the discount, record the approval, and determine whether a draft was created after an interruption. FlowPilot brings those steps into one workspace. It converts a request into a typed USD proposal, pauses for review, and records the outcome alongside the decision that authorized it.

| Engineering concern | Implementation |
| --- | --- |
| Financial correctness | Pydantic validates invoice terms. Python `Decimal` calculates the discounted total. |
| Human authorization | An authenticated reviewer approves or rejects the exact proposal bound to its digest and expiry. |
| Idempotency and recovery | Request IDs and atomic execution claims guard against duplicate work. Durable LangGraph checkpoints support restart recovery. Uncertain provider outcomes require reconciliation. |
| Tenant isolation | The development integration uses Supabase Auth and restricted PostgreSQL roles with row-level security. |
| Auditability | The workspace displays persisted events, recorded HTTP statuses where available, and elapsed time calculated from event timestamps. |

## Quick start

Use Conda and Node.js 24 with npm. From the repository root, create the pinned environment if needed and build the frontend. These commands work in PowerShell and POSIX shells.

```sh
conda env create -f environment.yml
conda activate ai-backend
cd frontend
npm ci --ignore-scripts
npm run build
cd ..
```

Launch from the repository root with the Conda environment active.

| Shell | Command |
| --- | --- |
| Windows PowerShell | `$env:PYTHONPATH = "$PWD\src"; python -m scripts.demo` |
| Linux or macOS | `PYTHONPATH=src python -m scripts.demo` |

Open [the local workspace](http://127.0.0.1:8000) and select **Enter local demo**. It runs with a temporary SQLite ledger, simulated identity, offline parsing, and a mock executor. Stop it with Ctrl+C.

1. Open **Plan a task** and enter `Invoice Ember Studio for USD 200 with 10% off; description: Brand strategy`.
2. Preview the **USD 180.00** proposal. Check its terms and digest, then reject it.
3. Prepare a new proposal and choose **Create Mock draft**. Inspect the recorded outcome in **Transactions** and **Audit log**.
4. Open **Workflows → Inspect event path** and use the arrow keys to compare review and execution timing.

## Application showcase

[Task assistant](#task-assistant) · [Proposal review](#proposal-review) · [Approvals](#approvals) · [Execution](#execution) · [Transactions](#transactions) · [Workflow explorer](#workflow-explorer) · [Audit log](#audit-log) · [Mobile](#mobile)

### Task assistant

![An editable invoice request with an internal description](docs/screenshots/assistant.png)

### Proposal review

![Invoice terms, calculated total, review digest and decision controls](docs/screenshots/detail.png)

### Approvals

![Pending proposals ordered by their review deadlines](docs/screenshots/approvals.png)

### Execution

![Completed mock draft with the recorded approval and execution history](docs/screenshots/execution.png)

### Transactions

![Draft attempts with search, status filters and amount sorting](docs/screenshots/transactions.png)

### Workflow explorer

![Interactive event path with timing, selected event details and matching workflows](docs/screenshots/distribution.png)

### Audit log

![Searchable workflow timeline and account activity](docs/screenshots/audit-log.png)

### Mobile

<p align="center">
  <img src="docs/screenshots/mobile.png" width="390" alt="Full mobile task assistant with request editor and proposal checks">
</p>

## Architecture

```mermaid
flowchart LR
    UI["TypeScript workspace"] --> API["FastAPI session and API"]
    API --> Parser["Offline parser"]
    API --> AI["Optional OpenRouter tool call"]
    Parser --> Rules["Pydantic and Decimal"]
    AI --> Rules
    Rules --> Review["Immutable proposal and human review"]
    Review --> Runner["LangGraph workflow"]
    Runner --> State[("SQLite checkpoints")]
    Runner --> Ledger[("SQLite demo or scoped PostgreSQL ledger")]
    Runner -->|"Approved execution claim"| Adapter["Mock or PayPal Sandbox adapter"]
    PayPal["PayPal Sandbox notifications"] --> Edge["Supabase Edge signature verification"]
    Edge --> Inbox[("Deduplicated PostgreSQL receipts")]
    Inbox --> Sweep["Authorized Python receipt sweep"]
    Sweep --> Ledger
```

The optional live planner accepts synthetic invoice terms, checks model capabilities and zero-price routing, and validates the returned tool call against the request. Internal descriptions stay in FlowPilot. The webhook receiver verifies signatures before storing receipts. The receipt sweep matches recorded sandbox operations and cannot authorize draft creation.

### Workflow lifecycle

```mermaid
flowchart LR
    P["Needs review"] --> A["Approved"]
    P --> R["Rejected"]
    P --> E["Expired"]
    A --> E
    A -->|"Atomic claim"| X["Executing"]
    X --> M["Mock draft created"]
    X --> S["Sandbox draft created"]
    X --> F["Failed"]
    X --> U["Verification pending"]
    U -->|"Independent draft verification"| S
```

### Technology stack

| Layer | Tools |
| --- | --- |
| API and domain | Python 3.11, FastAPI, Pydantic, Decimal |
| Workflow and persistence | LangGraph, SQLite, PostgreSQL with Psycopg |
| Web workspace | TypeScript, CSS, Three.js with a keyboard-accessible 2D view |
| Sandbox integrations | Supabase Auth and Edge Functions, PayPal Sandbox, optional OpenRouter |
| Verification | pytest, Jupyter with nbclient, Node test runner, Deno, Playwright, axe, Ruff, mypy |

## Verification

| Recorded local check | Result |
| --- | --- |
| Python regression suite | **292 passed** |
| Frontend tests | **8 passed**, TypeScript build passed |
| Edge Function tests | **18 passed** offline |
| Notebooks | **6 executed** with fresh offline kernels |
| Browser | Desktop and mobile journeys passed with zero reported axe violations in tested states |

<details>
<summary>Run the main local checks</summary>

Use the activated environment and the same `PYTHONPATH` setting as the demo. Register the kernel once with `python -m ipykernel install --user --name ai-backend`.

```sh
python -m pytest -q
python -m scripts.check_notebooks
python -m ruff check src tests scripts
python -m mypy src/flowpilot --ignore-missing-imports
cd frontend
npm test
```

</details>

## Project structure

| Path | Contents |
| --- | --- |
| `src/flowpilot/` | API, invoice rules, planner, workflow engine, and integration adapters |
| `frontend/` | TypeScript workspace, charts, and UI tests |
| `supabase/` | PostgreSQL migrations and PayPal Edge receiver |
| `tests/`, `notebooks/` | Regression coverage and reproducible engineering examples |
| `scripts/`, `docs/` | Local demo, verification tools, and runbooks |

## Project status

- **Local demo verified.** Planning, approval and rejection, mock drafts, and audit history run with synthetic data.
- **Sandbox evidence.** Development Supabase tenant isolation and one PayPal Sandbox draft were previously verified. An operator also verified one zero-cost OpenRouter tool call, which produced a USD 180.00 proposal without execution.
- **Open release requirements.** Genuine webhook redelivery through durable receipt storage and worker reconciliation is still unverified. Hosted restore and managed security scanning remain open. The Render Blueprint is for review, and production deployment remains outside the verified scope.

[Architecture](docs/02-system-architecture.md) · [Workflow recovery](docs/04-workflow-lifecycle.md) · [Security model](docs/07-security-and-threat-model.md) · [Release evidence](docs/18-release-verification.md) · [Documentation index](docs/README.md)
