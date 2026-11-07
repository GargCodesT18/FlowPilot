# FlowPilot — Engineering Documentation Index

**Status:** Proposed architecture, not proof of implementation.  
**Companion:** repository-root `AGENTS.md` defines global Codex behavior.  
**Principle:** Document product goals and system boundaries first, then contracts and milestone implementation.

## Reading order

| Sequence | Document | Purpose | Acceptance artifact |
| --- | --- | --- | --- |
| 00 | [`00-vision-and-problem.md`](00-vision-and-problem.md) | User, problem, bounded product mission, success measures | Agreed scope and measurable guarantees |
| 01 | [`01-proposed-solution.md`](01-proposed-solution.md) | End-to-end flow, capabilities, MVP vs later work, alternatives and risks | Coherent testable solution design |
| 02 | [`02-system-architecture.md`](02-system-architecture.md) | Layers, trust boundaries, contracts, data flow, durable workflow and technology rationale | Architecture diagrams and enforceable invariants |
| 03 | [`03-agent-tool-execution.md`](03-agent-tool-execution.md) | First implementable vertical slice, tool schemas, domain semantics, notebook specifications, tests | Offline reproducible notebook and optional real-LLM demonstration |
| 04 | `04-workflow-lifecycle.md` *(planned)* | LangGraph state, checkpoints, interrupts, resume and recovery | Durable, idempotent workflow tests |
| 05 | `05-paypal-integration.md` *(planned)* | OAuth, sandbox invoicing, webhooks, status reconciliation and failure recovery | Verified sandbox integration |
| 06 | `06-data-model-and-apis.md` *(planned)* | DB entities, migrations, API contracts, authorization and versioning | Validated schemas and API integration tests |
| 07 | `07-security-and-threat-model.md` *(planned)* | Trust boundaries, privacy, threat scenarios, mitigations, secrets | Testable security controls |
| 08 | `08-observability-and-evaluation.md` *(planned)* | Trace/metric design, quality and latency evaluation, auditability | Evidence-based quality report |
| 09 | `09-testing-and-safety.md` *(planned)* | Unit, contract, e2e, failure injection, tool-call replay tests | Reproducible checks |
| 10 | `10-implementation-roadmap.md` *(planned)* | Milestones, dependencies, trade-offs, exit gates | Sequenced plan |
| 11 | `11-first-sprint.md` *(planned)* | Current implementation tasks, file-level deliverables | Working first vertical slice |
| 12 | `12-decisions-and-open-questions.md` *(planned)* | ADRs and questions with owners/status | Traceable design choices |

## Documentation rules

- **Do not fabricate completion:** every technical claim is labeled proposal, design requirement, measured result, or known limitation.
- **Each feature has one source of truth:** global agent rules belong in `AGENTS.md`; project architecture in 02; first module acceptance in 03; implementation evidence belongs in reports produced after real execution.
- **Code follows interfaces:** core logic in `src/flowpilot/`; notebooks under `notebooks/` import it, rather than duplicating it.
- **Version-specific commands must be checked:** link to official docs; pin resolved versions in environment/lock files before implementations.
- **Documentation evolves through ADRs:** if implementation diverges, record the decision and update affected contracts.

## Reference structure

Inspired by the hierarchy in [Hydra-Stream's docs](https://github.com/GargCodesT18/Hydra-Stream/tree/main/docs): vision, proposed solution, architecture, experiments, verification, roadmap, first sprint, and decisions. FlowPilot uses its own financial-agent-specific concepts rather than copying distributed-streaming mechanisms.
