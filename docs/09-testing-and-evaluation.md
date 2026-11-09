# 09 — Test Strategy, Evaluation and Evidence

> **Status:** Required QA contract. No test outcome is asserted until measured; actual evidence belongs in version-controlled sanitized reports.

## 1. Test pyramid

1. **Domain unit** (`pytest`): pure Decimal, rounding, discount, constraints, canonical digest.
2. **Agent contract**: genuine OpenAI tool result extraction in opt-in test; mock LLM strict schema tests offline.
3. **Service/database**: proposal life cycle, exact approval, expiry, transaction/replay, tenant policies.
4. **Provider integration**: fake HTTP error cases always; optional real sandbox create/GET/duplicate safely.
5. **Frontend E2E** (`Playwright`): ask → preview → approve/reject → provider-reported status, protected routes.
6. **Notebook verification** (`nbclient`): clean-kernel runnable examples with safe redacted outputs.
7. **Security/chaos**: concurrency, prompt injection, auth tampering, webhook forgery, timeout and restart.

## 2. Core acceptance matrix

| ID | Scenario | Expected evidence |
|---|---|---|
| FIN-01 | USD 200.00, discount 10% | USD 180.00 exact |
| FIN-02 | zero/negative/NaN/Infinity/too many decimals | Rejected before PayPal |
| FIN-03 | missing currency or unconfirmed customer | Clarification, no send/create |
| AI-01 | genuine function call | Actual SDK tool-call object, parsed and validated |
| AI-02 | prompt injection requests `send` | Rejected without authorization |
| AI-03 | unknown or multiple conflicting tools | No dispatch; safe response |
| APP-01 | proposal rejected | Zero external action |
| APP-02 | stale digest / approval expiry | `409` / denial |
| APP-03 | unrelated tenant user | No visibility/approval/execution |
| CON-01 | two concurrent approvals | One local logical operation claim |
| PAY-01 | approved sandbox create | Actual returned PayPal ID, followed by GET |
| PAY-02 | mock mode | No outbound PayPal request |
| PAY-03 | provider network timeout | UNKNOWN, not fake failed/success |
| PAY-04 | known provider validation error | Safe error code with no false invoice |
| WEB-01 | forged webhook | Rejected; no invoice state mutation |
| WEB-02 | duplicate valid event | One processed mutation |
| DASH-01 | AG Studio dataset access | Only authorized, sanitized invoice projection |
| DASH-02 | dashboard LLM tries financial write | No PayPal action route |
| UX-01 | demo keyboard path | Core flow usable, labels understandable |
| DOC-01 | clean setup in fresh environment | Full documented runbook succeeds |

## 3. LLM evaluation strategy

Fixture corpus of at least 30 intents across: valid invoice, missing facts, mismatched currency, bogus email, irrelevant request, tool prompt injection, invalid amount, ambiguous recipient, attempted direct send, conflicting actions. Report actual `precision/recall` or action-selection accuracy and validation rejection rate; separate **model extraction errors** from **backend enforcement failures**. Do not claim “100% robust agent” based on a small test set.

Suggested per-fixture fields: `fixture_id`, `input_text`, `expected_intent`, `expected_reject_or_clarify`, `actual_tool`, `validation_result`, `dispatched`, `failure_reason`. Use only synthetic examples.

## 4. Performance measurements

Collect p50/p95 for LLM interpretation, deterministic validation, DB creation, PayPal create, PayPal GET, and UI end-to-end on a documented machine/network. Include sample count and environment. No unsupported SLA or latency guarantee. Track tokens/cost per LLM request without logging secrets/user records.

## 5. Reliability fault injection

- Simulate PayPal `4xx`, `429`, `5xx`, network timeout, connection reset, inconsistent or empty response.
- Resume after process crash before approval, during execution claim, and after external submission but before local commit.
- Two requests race with same `operation_key`; verify unique constraint and resulting behavior.
- Replay webhook and swap arrival order; reconcile instead of blindly overwriting authoritative state.
- Stop app while approval pending; resume same workflow ID from persistent checkpoint.

## 6. Documentation of real results

After executing, create `docs/evidence/YYYY-MM-DD-verification.md` with:

```markdown
# Verification report — date and commit
- Git SHA: ...
- Environment: OS / Python / node versions ...
- Unit: N passed, M failed, K skipped (command and exit code)
- Notebooks: ... executed / skipped; why
- Sandbox: ... observed provider IDs redacted, timestamps, outcome
- E2E: ... scenarios and screenshots (synthetic data only)
- Security: ... scans and negative tests
- Limitations / unresolved risks: ...
```

Do **not** put real PayPal tokens, access credentials, real customer PII or full HTTP dumps in evidence.

## 7. Release/block gates

The following fail the release: skipped mandatory sandbox test without disclosure; unapproved create/send; unauthorized tenant access; token leak; wrong arithmetic; false success; broken clean setup; no license; no public demo/run instructions; no sub-three-minute video.

## 8. References

- [pytest](https://docs.pytest.org/)
- [Playwright](https://playwright.dev/docs/intro)
- [nbclient](https://nbclient.readthedocs.io/)
- [Hypothesis](https://hypothesis.readthedocs.io/)
- [Postman automated testing](https://learning.postman.com/docs/tests-and-scripts/write-scripts/test-scripts/)
- [OWASP LLM risks](https://genai.owasp.org/llm-top-10/)
