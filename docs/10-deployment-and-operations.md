# 10 — Deployment, Environments, CI/CD and Operational Runbook

For the deployed development receiver follow [private setup, verification and containment](18-release-verification.md). The Python application remains private.

Review the [Phase 3 operator runbook](16-phase3.md#configuration-and-operations) alongside [render.yaml](../render.yaml) before considering any deployment. The local demo must stay on loopback.

> **Status:** Target production-like sandbox demo, not proof of deployment.  
> **Hosting candidate:** Render. Billing, credits, trial and database persistence must be checked before creating resources.

## 1. Environment modes

| Mode | Purpose | May call PayPal? | User-visible label |
|---|---|---|---|
| `mock` | Offline notebooks, deterministic CI | No | MOCK / SIMULATED |
| `sandbox` | Hackathon end-to-end demo | Yes, sandbox ONLY | PayPal Sandbox / Test |
| `production` | **Disabled** in hackathon | No | Not available |

Fail startup if PayPal mode, OAuth config or required database URL is invalid. Never permit user prompts to choose environment mode.

## 2. Deployment topology

```mermaid
flowchart LR
  B[User Browser] --> W[Next.js web]
  W -->|TLS| A[FastAPI web service]
  A --> P[(Durable PostgreSQL)]
  A --> O[OpenAI API]
  A --> Y[PayPal Sandbox API]
  Y -->|Verified webhook| A
  GH[GitHub Actions tests] -.-> W
  GH -.-> A
```

Render is one candidate for API, frontend and database. Use a managed PostgreSQL plan with persistence suitable for the judging period or an existing approved provider. Avoid ephemeral SQLite on hosting. Avoid adopting Render Workflows unless a genuine background-task requirement and budget justify it; LangGraph already orchestrates the core workflow.

## 3. Secret and configuration inventory

| Variable | Where stored | Purpose |
|---|---|---|
| `DATABASE_URL` | Server secret | Application PostgreSQL connection |
| `OPENAI_API_KEY` | Server secret | Backend planner/analytics proxy |
| `OPENAI_MODEL` | Server configuration | Pin tested model ID |
| `PAYPAL_MODE` | Server config `sandbox` | Block production calls |
| `PAYPAL_CLIENT_ID` | Server secret | Sandbox OAuth |
| `PAYPAL_CLIENT_SECRET` | Server secret | Sandbox OAuth |
| `PAYPAL_WEBHOOK_ID` | Server secret/config | Verify event origin |
| `AUTH_*` | Server secrets | Session/JWT provider, issuer or keys |
| `NEXT_PUBLIC_API_BASE_URL` | Frontend public config | **Only** public URL, not credentials |

Provide `.env.example` with placeholders outside the generated docs before build. Never use demo credentials with real financial accounts.

## 4. CI pipeline (expected)

1. Install pinned Python and Node dependencies; use dependency lockfiles.
2. Run `ruff check`, formatting checks, `mypy` or `pyright` where enabled.
3. Run deterministic `pytest` suite with mocked external APIs and clean database.
4. Run nbclient offline notebooks in clean kernel where feasible.
5. Run frontend lint + TypeScript build + core Playwright E2E (mock mode).
6. Run secret scanning and dependency vulnerability checks.
7. Never require PayPal/OpenAI secrets for untrusted pull-request CI.
8. Deploy only from trusted branch and after passing checks.

## 5. Local development startup guide (proposed commands)

Commands below are illustrative. **Do not claim they work until the repository actually provides referenced files.**

```powershell
conda create -n flowpilot-ai python=3.11 -y
conda activate flowpilot-ai
# install from pinned pyproject / lock, then test
python -m pytest -q
# backend when implemented
uvicorn backend.app.main:app --reload --port 8000
# frontend when implemented
cd frontend
npm ci
npm run dev
```

Add a verified Windows + WSL fallback to root `README.md` after execution. Prefer local Postgres container or verified managed instance, not unbounded dev DB credentials in public repo.

## 6. Operational monitoring

- Health/readiness endpoints that expose no secret material.
- Sanitized logs: `correlation_id`, `workflow_id`, `proposal_id`, `operation_id`, status transition and latency.
- Error alerts for PayPal OAuth failure, provider timeouts, stuck UNKNOWN states, webhook signature rejection spikes, DB connection errors.
- Basic cost controls: request rate limits, model token budgets, max concurrency, Render spend review.
- Judge-access monitoring: periodically test public URL and primary sandbox path through judging window if resources allow; never promise uptime beyond provider plan.

## 7. Runbooks

**Sandbox create fails:** check client credentials, invoicing eligibility, merchant identity, request validation and status; log safe error code only. **Unknown operation:** do not re-click new create; use stored correlation and provider reconciliation path. **DB unavailable:** fail closed on new writes; don't permit financial execution without durable ledger. **Frontend build key leak:** revoke/rotate key, remove exposure, invalidate old public artifacts. **Dashboard trial ends:** revert to simple table to preserve core demo.

## 8. Sources

- [Render docs](https://render.com/docs)
- [Render hackathon sponsor requirements](https://paypalaihackathon.devpost.com/details/render)
- [GitHub Actions](https://docs.github.com/en/actions)
- [The Twelve-Factor App](https://12factor.net/)
- [PostgreSQL docs](https://www.postgresql.org/docs/)
- [Next.js deployment](https://nextjs.org/docs/app/getting-started/deploying)
