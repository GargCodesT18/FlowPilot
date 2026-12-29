# FlowPilot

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
python -m jupyter lab notebooks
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

## What I’m building next

I want to close the notebook during invoice review, reopen it later and safely pick up where I left off. [Phase 2](docs/04-workflow-lifecycle.md) will explore LangGraph checkpoints and human review, with SQLite continuing to enforce approval and prevent duplicate drafts.

[Engineering notes](docs/README.md) · [Tests](tests) · [Project configuration](pyproject.toml)
