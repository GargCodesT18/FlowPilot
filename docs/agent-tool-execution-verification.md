# Phase 1 offline verification

Windows ai-backend, CPython 3.11.18, SQLite 3.54.1. All eight direct pins in
pyproject.toml matched. From the project root in Anaconda Prompt:

```bat
conda activate ai-backend
python -m pip check
python -m ruff check src tests notebooks
python -m ruff format --check src tests notebooks
python -m compileall -q src tests
python -m pytest -q
python -m jupyter lab notebooks
```

The final pytest run passed 68 tests. Ruff lint, formatting (nine files),
compilation and pip consistency passed. nbclient ran all three notebooks
on independent python3 kernels with the interpreter checked against ai-backend.
Allow 75 seconds for kernel startup. The safety notebook reported 68 passes.
The synthetic USD 200 example produced USD 180.00. Twenty-four overlapping
approval requests across eight threads returned one mock draft. A simulated
exception before commit rolled back the entire decision. Reopening the
database allowed a clean retry.

The fixed offline planner handles one example. Set INTERACTIVE to True in
notebook 02 for manual approval. Scripted approval is a test fixture.
The OpenRouter adapter was tested with HTTPX MockTransport only. Live calls
were skipped. No PayPal, authentication or orchestration is included.
The local database and Python operator are trusted. A digest detects revision
mismatches but cannot protect against a malicious database administrator.
