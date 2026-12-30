# FlowPilot

## Phase 3 local application

Use the existing Windows `ai-backend` environment. The default demo stays on loopback, uses a simulated identity and saves synthetic records under `.local/demo`. It never needs credentials. This checkout already has a compiled frontend. To rebuild from the lockfile with the verified project-local npm CLI, run these commands from the project root.

```powershell
conda activate ai-backend
Push-Location frontend
node ../.local/npm/package/bin/npm-cli.js ci --ignore-scripts --registry=https://registry.npmjs.org/
node ../.local/npm/package/bin/npm-cli.js run build
node ../.local/npm/package/bin/npm-cli.js test
Pop-Location
python -m uvicorn flowpilot.api:demo --factory --app-dir src --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

On a fresh checkout with npm installed, use `npm` in place of `node ../.local/npm/package/bin/npm-cli.js`. Install Python dependencies with `python -m pip install -e ".[dev]"` in ai-backend. The local npm CLI, node_modules and compiled assets are ignored by Git.

Open [FlowPilot](http://127.0.0.1:8000), enter the demo and choose **New invoice → Prepare example**. Review USD 180.00, then create a mock draft or reject it. Inspect Workflows and Audit log. Use synthetic data only. Stop the server before running the browser suite.

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m pytest -q
python -m scripts.check_browser
python -m mypy src/flowpilot --ignore-missing-imports
python -m ruff check src tests scripts
python -m ruff format --check src tests scripts
python -m pip check
python -m pip_audit --local --skip-editable
```

See the [offline HTTP notebook](notebooks/05-http-review.ipynb) and [Phase 3 API, threat model, advisories and release gates](docs/16-phase3.md). Hosted mode requires separate verification. No public rollout is authorized.

## Project background

FlowPilot is my personal Python project for exploring how AI can help prepare invoices while keeping calculations and approvals under human control.

I started with a small question. If I ask an assistant to prepare an invoice twice, how can I make sure I only get one draft? FlowPilot gives each proposal a unique ID, binds approval to the exact details reviewed and stores the result in SQLite. Repeating approval for the same proposal returns the existing draft. A new request creates a separate proposal.

## Try the offline demo

> Prepare an invoice for Demo Studio for USD 200 with a 10% discount.

The sample planner returns a fixed tool call for this request. Python validates the fields and calculates **USD 180.00**. You can inspect the preview, approve or reject it, then check the recorded events.

**Phase 1 runs locally with synthetic data.** No API key is needed. All drafts are simulated. FlowPilot cannot send invoices or move money.

### Run on Windows

From the repository root in Anaconda Prompt, activate the existing Python 3.11 environment. For a fresh setup, first run `conda env create -f environment.yml`.

```bat
conda activate ai-backend
python -m pip check
python -m pytest -q
python -m jupyterlab notebooks
```

Choose the kernel associated with `ai-backend` and run the cells in order.

1. [Function calling](notebooks/01-function-calling.ipynb) — inspect the synthetic tool call and calculated total.
2. [Invoice review](notebooks/02-invoice-agent.ipynb) — set `INTERACTIVE = True` and leave `LIVE = False` to review the proposal yourself. The default run simulates the operator decision for automated testing.
3. [Safety evaluation](notebooks/03-agent-safety-evaluation.ipynb) — run the tests for invalid inputs, malicious tool calls, expiry, concurrent approval and recovery.

## How it works

| Module | Responsibility |
| --- | --- |
| [Planner](src/flowpilot/planner.py) | Accept exactly one allowed tool call from the offline fixture or optional OpenRouter adapter. |
| [Invoice](src/flowpilot/invoice.py) | Validate USD inputs with Pydantic and round the final total to cents with Python’s Decimal type. |
| [Ledger](src/flowpilot/ledger.py) | Check the proposal digest and expiry, then record the decision, mock draft and audit events in a SQLite transaction. |

The [Phase 1 verification report](docs/agent-tool-execution-verification.md) records 68 passing tests and three executed notebooks. The local demo assumes a trusted operator. The OpenRouter adapter was tested with simulated HTTP responses only.

For optional live planning, set `OPENROUTER_API_KEY` and `OPENROUTER_MODEL` in the environment before starting Jupyter. The [configuration template](.env.example) lists the names. Setting `LIVE = True` in notebook 2 sends the synthetic request to OpenRouter. Keep credentials and customer data out of notebook cells and saved outputs.

## Phase 2 workflow and provider integration

Run [Workflow recovery](notebooks/04-workflow-recovery.ipynb) for the offline restart demonstration. The new runner stores checkpoints separately from the approval ledger. A duplicate decision is refused. Read the original workflow to retrieve the result. Phase 1 retains its original replay behavior.

With the existing ai-backend environment active, install the pinned project dependencies if needed and run the checks from the repository root.

```bat
python -m pip install -e ".[dev]"
python -m pip check
python -m pytest -q
python -m ruff check src tests
python -m ruff check src --select S
```

For a Supabase shared session pooler on port 5432, leave `FLOWPILOT_DB_CA` empty to use the packaged Supabase public CA. Other hosts require an explicit trusted PEM path. TLS always verifies the hostname. See [certificate provenance and rotation](docs/04-workflow-lifecycle.md#postgresql-tls-and-ca-rotation).

The [workflow guide](docs/04-workflow-lifecycle.md#phase-2-implementation-and-recovery) covers recovery and the optional Supabase and PayPal sandbox paths. Automated checks use local SQLite, mocked Psycopg connections and synthetic HTTP responses. Separate live checks passed for [two restricted PostgreSQL logins](docs/04-workflow-lifecycle.md#live-phase-2-verification) and [one approved PayPal sandbox draft confirmed by GET](docs/05-paypal-integration.md#verified-sandbox-result). No invoice was sent or payment initiated. See the [four-phase roadmap](docs/12-implementation-roadmap.md).

[Engineering notes](docs/README.md) · [Tests](tests) · [Project configuration](pyproject.toml)
