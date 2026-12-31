# 15 — Developer Onboarding and Repository Implementation Guide

> **Audience:** Contributors and AI coding agents. These commands depend on implementation files existing; verify before presenting as runnable.

## 1. First five minutes

For a disposable populated demo, build the frontend following the [README](../README.md), set `$env:PYTHONPATH = "$PWD\src"` and run `python -m scripts.demo`. The demo always uses local fixtures. The separate persistent demo factory defaults to offline parsing. For an explicitly approved live session only, use process configuration FLOWPILOT_PLANNER=openrouter and OPENROUTER_MODEL=auto with the key supplied privately. Never paste credentials into notebooks, shell history or frontend configuration.

1. Read root `AGENTS.md`, `README.md`, `docs/README.md`.
2. Read `00`, `01`, `02` and your active feature's document.
3. Check repository status, existing code, dependency versions and latest test evidence.
4. Choose the smallest next milestone with measurable exit gate from `12-implementation-roadmap.md`.
5. Open current **official** SDK/API reference from `14-authoritative-resources.md` before writing code.

## 2. Recommended Python environment

- For this Windows 11 checkout use the existing Python 3.11 `ai-backend` environment and [launch instructions](../README.md). No additional environment is needed.
- Run `python -m scripts.check_notebooks` with the ai-backend kernel installed. It strips the optional credential branch from an in-memory copy, clears service variables and restricts Python socket connections to loopback. Only run trusted lessons. This guard is not an OS sandbox.
- Use `pyproject.toml`/lock when present; avoid duplicate requirements sources.
- Use a single tested `pytest` invocation; notebooks import code from `src/` after editable installation.
- Separate `mock`, `sandbox`, and `production-disabled` configuration.
- Never commit `.env`, credential files, model response traces with user PII or API dumps.

## 3. Suggested code standards

| Layer | Requirements |
|---|---|
| Domain | Pure functions, typed input/output, `Decimal`, currency policy documented |
| Planner | Clear strict tool schemas, bounded calls, zero direct side effects |
| Service | Dependency injection, ownership, atomic claims and auditable status |
| Provider | HTTP timeouts, explicit sandbox host, safe errors, provider DTOs |
| Persistence | Transactions, migrations, unique constraints, tenant-scoped queries |
| Frontend | TypeScript strict, accessibility, typed API client, no secret keys |
| Tests | Offline mandatory, sandbox opt-in, no fabricated results |
| Docs | State planned vs implemented; update acceptance and ADR on change |

## 4. Definition of done for any agent contribution

- [ ] Inspected files and understood requested scope.
- [ ] Touched only justified files; kept existing user changes.
- [ ] Followed official relevant docs and recorded version/reference.
- [ ] Added positive, negative and side-effect security tests.
- [ ] Ran tests and recorded actual command, exit code and failures/skips.
- [ ] Did not log or expose real credentials or private data.
- [ ] Updated docs/ADRs if architecture/contracts changed.
- [ ] Distinguished MOCK, SANDBOX and NOT VERIFIED in report.

## 5. Code review questions

- Can the LLM request an external call without **server approval**?
- Can a stale revision be approved or executed?
- Can a double click cause two local execution claims?
- Do any code paths call production PayPal URL?
- Could a timeout be misreported as definitive failure/success?
- Could a browser bundle expose model/payment secrets?
- Does AG Studio analytics see tenant-unscoped invoices or call write tools?
- Do numeric values round identically between proposal and provider?
- Can a judge follow the README and actually reproduce the demonstrated result?

## 6. Current status guide

The **documentation package does not execute the app**. It specifies requirements and provides coding-agent handoffs. Before marking any feature “implemented,” run a repository audit and create a sanitized evidence report according to `09-testing-and-evaluation.md`.
