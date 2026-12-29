# FlowPilot engineering notes

Start with the [project README](../README.md) to run FlowPilot locally. The [Phase 1 verification report](agent-tool-execution-verification.md) records what has been tested. Some earlier design notes use the working name PayPilot and describe features that are still planned.

## Reading guide

- **Current implementation** — [Tool calling and approval](03-agent-tool-execution.md), [security model](07-security-and-threat-model.md) and [test strategy](09-testing-and-evaluation.md). Phase 1 uses OpenRouter for optional live planning and a local mock executor.
- **Next milestone** — [Workflow lifecycle](04-workflow-lifecycle.md). The goal is to pause for review, restart and resume without creating a second draft.
- **Design background** — [Problem](00-vision-and-problem.md), [proposed solution](01-proposed-solution.md), [architecture](02-system-architecture.md) and [design decisions](13-architecture-decisions.md).
- **Future integrations** — [PayPal Sandbox](05-paypal-integration.md), [data model and APIs](06-data-model-and-apis.md), [frontend and analytics](08-frontend-and-analytics.md) and [deployment](10-deployment-and-operations.md).
- **Development** — [Roadmap](12-implementation-roadmap.md), [technical references](14-authoritative-resources.md), [onboarding](15-developer-onboarding.md) and [repository guidelines](../AGENTS.md).

## Design principles

The model proposes an invoice. Python validates the fields and calculates the total. Approval applies to one exact proposal revision. SQLite records the decision and mock draft in one transaction.

When workflow orchestration is added, a checkpoint will tell the application where to resume. The application will still need to verify authorization before execution.
