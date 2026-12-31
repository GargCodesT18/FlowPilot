# FlowPilot

**Invoice preparation with human approval and a verifiable execution history.** FlowPilot turns a short request into a typed USD proposal, calculates the discounted total in Python and waits for a decision. Reviewers can trace a draft from its original proposal to its recorded outcome.

![FlowPilot dashboard with synthetic draft totals, daily volume, review queue and workflow mix](docs/screenshots/overview.png)

## Run the populated demo

The demo runs on loopback with a temporary SQLite ledger, simulated identity, deterministic parser and mock executor. It requires no credentials. Closing the server removes the temporary workspace. Use synthetic data only.

With the **ai-backend** Conda environment active and the frontend built, run from the repository root. In PowerShell use

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m scripts.demo
```

On Linux or macOS use

```sh
PYTHONPATH=src python -m scripts.demo
```

Open [FlowPilot](http://127.0.0.1:8000) and select **Enter local demo**. Stop with Ctrl+C.

<details>
<summary>Fresh checkout and frontend build</summary>

Use Python 3.11, Conda and Node.js 24 with npm. Create the environment only if absent. The [environment file](environment.yml) pins the Python packages. The frontend uses the committed package lock.

```powershell
conda env create -f environment.yml
conda activate ai-backend
$env:PYTHONPATH = "$PWD\src"
Push-Location frontend
npm ci --ignore-scripts
npm run build
npm test
Pop-Location
python -m scripts.demo
```

For a persistent empty-on-first-run SQLite demo, use the following from the root with ai-backend active.

```powershell
$env:FLOWPILOT_PLANNER = 'mock'
python -m uvicorn flowpilot.api:demo --factory --app-dir src --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

</details>

## Three-minute walkthrough

1. Open **Plan a task** and paste `Invoice Ember Studio for USD 200 with 10% off; description: Brand strategy`. The offline parser accepts a single printable ASCII request up to 240 characters. Use a synthetic recipient, an explicit USD amount and a percentage, including 0% if needed.
2. Select **Preview proposal**. Verify the recipient, internal description, USD 180.00 total, expiry and review digest. Reject this proposal.
3. Prepare a fresh proposal and choose **Create Mock draft**. Compare **Transactions**, **Approvals** and **Audit log**. A repeated decision on a closed proposal is refused.
4. In **Workflows**, select **Mock draft → Inspect event path**. Use the arrow keys to inspect transitions and compare review time with execution time. Switch to **Rejected** to see where the path ended.

| Task assistant | Proposal review |
| --- | --- |
| ![Editable offline request](docs/screenshots/assistant.png) | ![Reviewing a synthetic invoice](docs/screenshots/detail.png) |

![Interactive event path with measured transition intervals and selected event details](docs/screenshots/distribution.png)

[Successful mock execution](docs/screenshots/execution.png) · [Transactions](docs/screenshots/transactions.png) · [Approvals](docs/screenshots/approvals.png) · [Audit log](docs/screenshots/audit-log.png) · [Mobile](docs/screenshots/mobile.png)

The gallery contains real Chrome captures from isolated synthetic sessions. Seeded calendar dates exercise the volume chart. All identifiers in the gallery are disposable demo values.

## Architecture

```mermaid
flowchart LR
  UI[TypeScript workspace] --> API[FastAPI and scoped session]
  API --> Parser[Offline parser]
  API --> Model[Optional OpenRouter tool call]
  Parser --> Check[Pydantic and Decimal]
  Model --> Check
  Check --> Proposal[Immutable proposal]
  Proposal --> Review{Human decision}
  Review -->|Reject| Ledger[(Audit ledger)]
  Review -->|Approve| Claim[Atomic execution claim]
  Claim --> Mock[Mock draft]
  Claim --> Sandbox[PayPal Sandbox draft]
  Mock --> Ledger
  Sandbox --> Ledger
  Sandbox -. notification .-> Edge[Signature verification]
  Edge --> Inbox[(Scoped receipts)]
  Inbox --> Worker[Authorized Python sweep]
  Worker --> Ledger
```

- **Planning** uses an editable deterministic parser by default. The optional live adapter checks the [account-filtered catalog](https://openrouter.ai/docs/api/api-reference/models/list-models-filtered-by-user-provider-preferences-privacy-settings-and-guardrails) and endpoint prices before one bounded generation. It requires strict tools, rejects multiple calls, disables provider fallback and sets zero price ceilings. Descriptions stay internal. Live requests use Demo Studio, Sample Labs or Test Works only.
- **Execution** uses LangGraph interrupts, SQLite checkpoints, immutable proposal digests and a single execution claim. An uncertain provider response requires reconciliation. FlowPilot never infers payment from draft creation.
- **Isolation** uses Supabase authentication and restricted PostgreSQL roles with row-level security in the development integration. The public Edge Function verifies PayPal signatures before inserting deduplicated receipts. The Python worker remains private.
- **Observability** uses recorded events, HTTP status codes where available, and second-resolution timestamps. The Three.js path and keyboard-accessible 2D controls show actual transitions. The ledger does not record a separate retry counter. Same-second transitions carry no invented millisecond timing.

## Verification

| Check | Result |
| --- | --- |
| Python regression suite | 292 passed |
| Offline notebooks | 6 fresh kernels |
| Frontend | TypeScript build and 8 tests passed |
| Edge Function | 18 offline tests passed |
| Chrome and axe | Desktop and mobile journeys passed |
| Live AI | Operator verified one zero-cost tool call with `z-ai/glm-5.3:free`, USD 180.00, no execution |
| Supabase | Two-user isolation previously verified |
| PayPal | Sandbox draft previously verified. Signed redelivery through durable worker reconciliation remains open |

Run from the repository root after building the UI, with ai-backend active and port 8000 free. The browser suite uses installed Chrome and regenerates the gallery. Set FLOWPILOT_AXE_PATH to a trusted local axe.min.js to include accessibility checks.

Register the notebook kernel once with `python -m ipykernel install --user --name ai-backend`. On Linux or macOS use `export PYTHONPATH=src` in place of the PowerShell assignment below.

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m pytest -q
python -m scripts.check_notebooks
python -m scripts.check_browser
python -m ruff check src tests scripts
python -m ruff format --check src tests scripts
python -m mypy src/flowpilot --ignore-missing-imports
python -m pip check
```

**Release boundary.** Private sandbox evaluation only. No invoice sending, real payments or production deployment. Hosted restore, managed scanning and genuine webhook completion remain outstanding. See [release evidence and limitations](docs/18-release-verification.md) before enabling any external path.

[Architecture](docs/02-system-architecture.md) · [Recovery](docs/04-workflow-lifecycle.md) · [Security](docs/07-security-and-threat-model.md) · [Task notebook](notebooks/06-financial-tasks.ipynb) · [Engineering index](docs/README.md)
