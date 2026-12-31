# FlowPilot engineering notes

Start with [current release evidence and private setup](18-release-verification.md).

Start with the [project README](../README.md) to run FlowPilot locally. The [Phase 1 verification report](agent-tool-execution-verification.md) records what has been tested. Some earlier design notes use the working name PayPilot and describe features that are still planned.

## Reading guide

- [Phase 4 planner, UI and release evidence](17-phase4.md) and [offline demonstration](../notebooks/06-financial-tasks.ipynb).

- [Phase 3 implementation, API, security and release gates](16-phase3.md) and [offline HTTP review](../notebooks/05-http-review.ipynb).

- **Current implementation** — [Tool calling and approval](03-agent-tool-execution.md), [security model](07-security-and-threat-model.md) and [test strategy](09-testing-and-evaluation.md). Phase 1 uses OpenRouter for optional live planning and a local mock executor.
- **Phase 2** — [Workflow lifecycle and recovery](04-workflow-lifecycle.md#phase-2-implementation-and-recovery) and [offline demonstration](../notebooks/04-workflow-recovery.ipynb).
- **Design background** — [Problem](00-vision-and-problem.md), [proposed solution](01-proposed-solution.md), [architecture](02-system-architecture.md) and [design decisions](13-architecture-decisions.md).
- **Integration contracts** — [PayPal Sandbox](05-paypal-integration.md), [data model and APIs](06-data-model-and-apis.md), [frontend and analytics](08-frontend-and-analytics.md) and [deployment](10-deployment-and-operations.md).
- **Development** — [Roadmap](12-implementation-roadmap.md), [technical references](14-authoritative-resources.md), [onboarding](15-developer-onboarding.md) and [repository guidelines](../AGENTS.md).

## Design principles

The model proposes an invoice. Python validates the fields and calculates the total. Approval applies to one exact proposal revision. SQLite records the decision and mock draft in one transaction.

In Phase 2 the checkpoint identifies where to resume. The application independently verifies approval and claims the operation before dispatch.
