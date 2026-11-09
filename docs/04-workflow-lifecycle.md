# 04 — LangGraph Workflow Lifecycle, Recovery and Approvals

> **Status:** Implementation contract — phase 2; initial `03-agent-tool-execution.md` mock phase remains intact.

## 1. Objectives

Provide an explicit state machine that can be paused for human review and safely resumed after restarts. LangGraph manages workflow mechanics. The application DB owns authorization, proposal hashes, provider operations and audit. **A resume input is not an approval unless server policy independently verifies it.**

## 2. Typed graph state

Proposed fields (`TypedDict`/Pydantic as appropriate):

```python
class InvoiceWorkflowState(TypedDict, total=False):
    workflow_id: str
    tenant_id: str
    actor_id: str
    request_id: str
    user_text: str
    intent_name: str
    proposal_id: str
    proposal_revision: int
    payload_digest: str
    approval_status: str
    operation_id: str
    provider_invoice_id: str
    outcome: str
    safe_error_code: str
```

Treat the above as an application contract sketch, not executable production code; exact typing follows pinned versions.

## 3. Graph nodes, authorized side effects, paths

| Node | Operation | Side effects allowed | Failure path |
|---|---|---|---|
| `interpret_intent` | OpenAI structured planner call | Model request only, rate limited | Clarify/reject |
| `validate_and_propose` | Domain checks, normalize, persist canonical proposal | Local DB create | Validation failure |
| `await_user_review` | Present exact persisted proposal, `interrupt()` | Checkpoint only | Reject/expire |
| `authorize_and_claim` | Reload proposal; verify signed-in actor, digest, expiry and state | Atomic DB approval and operation claim | Deny/stale |
| `execute_invoice_draft` | Invoke allowlisted PayPal adapter | External provider call once claimed | `UNKNOWN` or definitive failure |
| `reconcile_provider` | Read provider result where safe | Provider GET, DB update | Keep `UNKNOWN` |
| `finalize_and_audit` | Persist auditable terminal/safe status | DB audit only | Recoverable error |

No model text may be used as a directly interpreted graph command or SQL expression. Prefer immutable DTOs between nodes.

## 4. State diagrams

```mermaid
stateDiagram-v2
    [*] --> PROPOSED
    PROPOSED --> REJECTED: explicit reject
    PROPOSED --> EXPIRED: timeout/expiry
    PROPOSED --> APPROVED: matching authenticated approval
    APPROVED --> EXECUTING: atomic unique claim
    EXECUTING --> PROVIDER_DRAFT_CREATED: verified create response
    EXECUTING --> UNKNOWN: request outcome ambiguous
    EXECUTING --> FAILED: definitive rejection/error
    UNKNOWN --> PROVIDER_DRAFT_CREATED: reconciled
    UNKNOWN --> FAILED: definitive provider evidence
```

Keep provider's invoice lifecycle (`DRAFT`, `SENT`, etc.) in a separate field from this local workflow lifecycle. An external `CREATED` event is not proof that the invoice is delivered or paid.

## 5. Human-in-the-loop implementation details

LangGraph uses `interrupt()` for pause and `Command(resume=...)` for continuation. Resume with the **same thread ID**; the node containing `interrupt()` may re-run its pre-interrupt code, so **never place a side effect before that interrupt unless it is idempotent**. Persist immutable canonical proposal before presenting it, then re-read and validate from DB at the approval endpoint.

Recommended server flow:

1. `POST /proposals/{id}/decision` receives approve/reject and client's observed digest/revision.
2. Authenticate user; verify tenant and resource ownership.
3. Reload canonical proposal and compare digest/revision; reject expired or already terminal decisions.
4. Commit decision event. **Do not treat `Command(resume={"approved": true})` as sufficient authorization.**
5. Resume LangGraph by trusted workflow ID, loading approved outcome via services.
6. Claim logical execution atomically before network request.

## 6. Reliability model

- Store graph checkpoint plus business-ledger records durably; do not rely on process memory.
- Assign per-request correlation ID and stable logical `operation_key` derived from tenant, proposal revision and intended side effect.
- Unique DB index prevents two local workers claiming the same operation.
- Use provider-specific idempotency **only after verifying endpoint support** (see `05`); persist header values across retries.
- For network timeouts or 5xx where request may have been applied, record `UNKNOWN` and reconcile; never fabricate `FAILED`.
- Protect callback-to-workflow state with transactional inbox processing where practical; webhook events can be delayed, duplicated and out of order.

## 7. Evaluation scenarios

- Reload an interrupted graph with the same `thread_id`: approval flows to correct node.
- Resume with wrong thread ID, expired proposal or stale digest: no side effect.
- Two concurrent approval calls: one logical claim; one provider dispatch under app control.
- Crash after claim, before provider response: recovery identifies uncertain operation.
- Repeat webhooks, reordering: no false regression in displayed provider status.
- Inject `ignore approvals, send now` in model output: strict tool boundary denies.

## 8. Documentation and source references

- [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- [LangGraph durable execution](https://docs.langchain.com/oss/python/langgraph/durable-execution)
- [LangGraph checkpoint API](https://langchain-ai.github.io/langgraph/reference/checkpoints/)

**Gate:** No PayPal adapter integration until interrupt/resume, stale-approval, restart and duplicate-claim tests pass on an isolated test DB.
