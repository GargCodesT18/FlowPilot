# 14 — Authoritative Resources for the Coding Agent

> **Purpose:** A curated source hierarchy that helps the coding agent write **correct and verifiable code**, not blindly copy tutorial snippets.  
> **Checked:** 2026-11-10 for core hackathon, PayPal, AG Studio, LangGraph and OpenAI pages. For other stable resources, recheck SDK/version-specific details before implementation.

## 1. Source precedence

**Official API reference (current + version matched) → official quickstart / SDK source → standards and security guidance → trusted examples → third-party tutorials.** Never infer API fields or compatibility from a screenshot, random blog or model memory. If tool-generated source conflicts with provider API spec, use provider as truth and record the uncertainty.

For each external library: record installed version, relevant docs URL, exact sample/API used, known deprecations, and test command. If network unavailable, mark API behavior **UNVERIFIED** and keep code behind mock adapter until verified.

## 2. PayPal: first-party sources (highest priority)

| Reference | Use when | URL |
|---|---|---|
| Invoicing v2 reference | Exact endpoint schema/status/headers | https://developer.paypal.com/api/invoicing/v2/ |
| Invoicing quickstart | Merchant onboarding, create/send flow | https://developer.paypal.com/api/invoicing/ |
| Invoicing core concepts | Invoice numbering, OAuth and behavior | https://developer.paypal.com/invoicing/core-concepts/ |
| OAuth for REST | Server token handling and expiry | https://developer.paypal.com/api/rest/authentication/ |
| API request headers | `PayPal-Request-Id`, error patterns, sandbox host | https://developer.paypal.com/api/rest/requests/ |
| Invoicing webhooks | Event semantics | https://developer.paypal.com/api/invoicing/webhooks/ |
| Webhook security | Signature verification workflow | https://developer.paypal.com/api/rest/webhooks/rest/ |
| Invoicing reference | Search, create, send, retrieve details | https://developer.paypal.com/invoicing/reference/ |
| Sandbox dashboard | Sandbox developer accounts/apps | https://developer.paypal.com/dashboard/ |
| PayPal GitHub | Official examples; version-check | https://github.com/paypal |

## 3. Agent architecture and model APIs

| Reference | Use when | URL |
|---|---|---|
| OpenAI Function Calling | Strict tool schemas, call results and parallel call handling | https://developers.openai.com/api/docs/guides/function-calling |
| OpenAI Responses API | Model invocation, tool-call/output loop | https://developers.openai.com/api/reference/responses/overview |
| OpenAI Structured Outputs | JSON schema, refusal/incomplete responses | https://developers.openai.com/api/docs/guides/structured-outputs |
| Official OpenAI Python SDK | Exact Python usage, version limitations | https://github.com/openai/openai-python |
| LangGraph overview | StateGraph and orchestration | https://docs.langchain.com/oss/python/langgraph/overview |
| LangGraph interrupts | Human approval/resume semantics | https://docs.langchain.com/oss/python/langgraph/interrupts |
| LangGraph persistence | Thread/checkpointer details | https://docs.langchain.com/oss/python/langgraph/persistence |
| LangGraph durable execution | Replay/idempotent side effects | https://docs.langchain.com/oss/python/langgraph/durable-execution |
| Pydantic v2 | Runtime validation and JSON schema | https://docs.pydantic.dev/latest/ |
| Python Decimal | Exact arithmetic and rounding policies | https://docs.python.org/3/library/decimal.html |

**Key implementation insight:** LangGraph's `interrupt()` node may re-execute code on resume. Never place a non-idempotent provider call before interrupt. Strict LLM schemas are useful but still **not authority** to perform financial actions.

## 4. Backend, database and API craftsmanship

| Reference | Use when | URL |
|---|---|---|
| FastAPI | Dependency injection, request/response, OpenAPI | https://fastapi.tiangolo.com/ |
| Starlette | ASGI requests, middleware, response semantics | https://www.starlette.io/ |
| PostgreSQL docs | Transactions, locks, constraints, indexes | https://www.postgresql.org/docs/current/ |
| SQLAlchemy 2.0 | ORM/session and transactions | https://docs.sqlalchemy.org/en/20/ |
| Alembic | Schema migrations / downgrade testing | https://alembic.sqlalchemy.org/en/latest/ |
| JSON Schema | Cross-layer schema contracts | https://json-schema.org/ |
| RFC 9110 HTTP semantics | Status codes, retry-safe HTTP semantics | https://www.rfc-editor.org/rfc/rfc9110 |
| OpenAPI specification | API schema and docs | https://spec.openapis.org/oas/latest.html |

## 5. Frontend, dashboards and accessibility

| Reference | Use when | URL |
|---|---|---|
| Next.js App Router docs | Server/client components and deployment | https://nextjs.org/docs/app |
| React docs | Components, hooks, state/data flow | https://react.dev/ |
| TypeScript docs | Strict typing and compile checks | https://www.typescriptlang.org/docs/ |
| Tailwind CSS | Utility styling if selected | https://tailwindcss.com/docs |
| AG Studio React Quick Start | Real package/props and data sources | https://www.ag-grid.com/studio/react/quick-start/ |
| AG Studio Agent Framework | Built-in agents, harness and tool scopes | https://www.ag-grid.com/studio/react/ai/ |
| AG Studio AI Quick Start | Integration/security warnings about browser keys | https://www.ag-grid.com/studio/react/ai-quickstart/ |
| AG Studio custom widgets | Sponsor-quality customization | https://www.ag-grid.com/studio/react/custom-widgets/ |
| MDN Web Docs | Browser behavior, accessibility and security | https://developer.mozilla.org/ |
| WAI-ARIA practices | Accessible interaction designs | https://www.w3.org/WAI/ARIA/apg/ |

## 6. Sponsor / developer experience

| Tool | Role | Official start point |
|---|---|---|
| AG Studio | Runtime self-service analytics | https://paypalaihackathon.devpost.com/details/aggrid |
| APIMatic Context Plugin | PayPal API context for coding agents | https://paypalaihackathon.devpost.com/details/apimatic |
| Postman | API requests, tests, redacted collections | https://paypalaihackathon.devpost.com/details/postman |
| Render | App hosting, billing/credits review | https://paypalaihackathon.devpost.com/details/render |
| GitHub Actions | Reproducible CI | https://docs.github.com/en/actions |
| Pre-commit | Quality gates before commit | https://pre-commit.com/ |

Other sponsors are optional and intentionally deferred; see `13-architecture-decisions.md`.

## 7. Testing, reliability and security

| Reference | Use when | URL |
|---|---|---|
| pytest | Unit/integration tests, fixtures | https://docs.pytest.org/ |
| Playwright | Real-browser end-to-end tests | https://playwright.dev/docs/intro |
| nbclient | Notebook execution verification | https://nbclient.readthedocs.io/ |
| Hypothesis | Property-based edge-case generation | https://hypothesis.readthedocs.io/ |
| OWASP LLM Top 10 | Prompt injection, excessive agency, leakage | https://genai.owasp.org/llm-top-10/ |
| OWASP API Security | Broken object authorization and API controls | https://owasp.org/API-Security/ |
| OWASP ASVS | Security acceptance checks | https://owasp.org/www-project-application-security-verification-standard/ |
| OWASP Cheat Sheets | Auth, secrets, CSRF, input handling | https://cheatsheetseries.owasp.org/ |
| GitHub Security | Secret/dependency scanning | https://docs.github.com/en/code-security |
| Twelve-Factor App | Config, deployment separation | https://12factor.net/ |
| Google SRE book | Operational discipline, incident thinking | https://sre.google/sre-book/table-of-contents/ |

## 8. Official hackathon policies

- [PayPal AI Hackathon](https://paypalaihackathon.devpost.com/)
- [Official rules and judging](https://paypalaihackathon.devpost.com/rules)
- [Submission and prizes](https://paypalaihackathon.devpost.com/)
- [Dates](https://paypalaihackathon.devpost.com/details/dates)
- [Sponsor FAQs](https://paypalaihackathon.devpost.com/details/faqs)

## 9. Coding-agent resource discipline

1. **Read local specification first**: `AGENTS.md` → `docs/README.md` → active module spec → relevant ADRs.
2. **Search official docs, not random examples**, for exact version-specific method signatures and flags.
3. **Cite source URL in PR/implementation report** beside newly adopted external integration.
4. **Use API fakes for CI**, real sandbox only for explicit integration evidence.
5. **Verify non-obvious behavior** (idempotency support, webhook verification, AG Studio API/license) rather than silently assuming.
6. **Do not invent provider statuses** or report tests that were not executed.
7. **Avoid new dependencies** unless they offer material value versus the simple existing stack.
8. **Never substitute an LLM's answer for documented financial rules, user approval, or PayPal evidence.**
