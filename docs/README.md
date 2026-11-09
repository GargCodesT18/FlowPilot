# PayPilot — Engineering Documentation Index

> **Edition:** v2.0 for PayPal AI Hackathon 2026  
> **Purpose:** Architecture source of truth + actionable coding-agent engineering contracts  
> **Caution:** These are **design and implementation specifications**; documentation itself is not proof that code, provider integration or deployment works.

## Start here

**Coding agents:** read repository-root [`AGENTS.md`](../AGENTS.md) first, then `00`→`02`, then the active milestone, `13` decisions and `14` reference catalog. **Builders:** start at `00`, `01`, `02`, `12`, then target one milestone. **Hackathon judges:** start with root [`README.md`](../README.md) and `11`.

## Reading order and artifacts

| # | Document | Purpose | Expected verification artifact |
|---|---|---|---|
| 00 | [Vision & Problem](00-vision-and-problem.md) | Audience, pain points, safeguards | Accepted MVP boundaries |
| 01 | [Proposed Solution](01-proposed-solution.md) | User journeys, features and non-goals | Testable user journeys |
| 02 | [System Architecture](02-system-architecture.md) | Data flow, trust boundaries and integration topology | Component/sequence diagrams |
| 03 | [Agent Tool Execution](03-agent-tool-execution.md) | **First mock-only vertical slice** | Notebooks, strict-domain tests |
| 04 | [Workflow Lifecycle](04-workflow-lifecycle.md) | LangGraph checkpoints, interrupts and recovery | Resume/replay tests |
| 05 | [PayPal Integration](05-paypal-integration.md) | Sandbox invoicing, OAuth, webhook and reconciliation | Actual sandbox create+GET evidence |
| 06 | [Data Model and APIs](06-data-model-and-apis.md) | Persistence, canonical money and HTTP DTOs | Migration and contract tests |
| 07 | [Security & Threat Model](07-security-and-threat-model.md) | Auth, injection, tenancy and secrets | Adversarial and auth tests |
| 08 | [Frontend & Analytics](08-frontend-and-analytics.md) | Next.js UX, AG Studio and dashboard agents | E2E visual/functional evidence |
| 09 | [Testing & Evaluation](09-testing-and-evaluation.md) | Test matrix, reliability and evidence | Test/evaluation report |
| 10 | [Deployment & Operations](10-deployment-and-operations.md) | Environments, CI/CD, hosting and runbook | Reproducible setup / URL |
| 11 | [Hackathon Submission](11-hackathon-submission.md) | Official rules, judging, video and checklist | Public repo + public YouTube video |
| 12 | [Implementation Roadmap](12-implementation-roadmap.md) | Milestones, file changes, agent prompts | Verified milestone exits |
| 13 | [Architecture Decisions](13-architecture-decisions.md) | Accepted and open ADRs | Decision review record |
| 14 | [Authoritative Resources](14-authoritative-resources.md) | First-party, security and sponsor technical links | Version/source citations in PR reports |
| 15 | [Developer Onboarding](15-developer-onboarding.md) | Contributor workflow and definition of done | Clean setup and code review |

## Non-negotiable rules

1. **LLM proposes; backend owns calculation, approval and execution.**
2. **PayPal Sandbox only.** Create draft ≠ send ≠ paid.
3. **`Decimal` money and exact approval digests.** No arbitrary model-selected network tools.
4. **Do not confuse architecture proposals with completed functionality.**
5. **AG Studio's UI analytics agent stays separate from financial write tools.**
6. **Do not change `src/flowpilot/` import paths without a verified migration.**

## Dependency order

`03 → 04 → 05 → 06 → 07 → 08 → 09/10 → 11`, with `12` controlling priorities; some backend/security work happens in parallel. Do not deploy unauthenticated invoice execution.

## Source provenance

- `00`–`03` were aligned with five previously authored FlowPilot Markdown documents supplied for this task; `03` deliberately retains its initial safe tool boundary.
- `04`–`15` expand the PayPilot v2.0 hackathon design and curated official references.
- Exact provider SDK signatures must be verified for installed versions before implementing them.

**Submission deadline:** 12 Nov 2026 noon PST = **13 Nov 2026 01:30 IST** ([official dates](https://paypalaihackathon.devpost.com/details/dates)).
