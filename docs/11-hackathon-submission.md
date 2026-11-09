# 11 — PayPal AI Hackathon: Rules, Judging and Submission Playbook

> **Verified against official PayPal/Devpost pages on 2026-11-10.** Recheck before submission for amendments. This is an engineering checklist, not organizer-issued legal advice.

## 1. Official deadline

- **Submission closes:** Thursday **12 November 2026, 12:00 PM Pacific Standard Time** = **13 November 2026, 1:30 AM IST**.
- **Judging:** 1–15 December 2026 (Pacific dates).
- **Winners:** on or around 21 December 2026 (Pacific time).
- Official sources: [Devpost rules](https://paypalaihackathon.devpost.com/rules), [dates](https://paypalaihackathon.devpost.com/details/dates), [FAQ](https://paypalaihackathon.devpost.com/details/faqs).

## 2. Mandatory compliance requirements

- [ ] Meaningful integration with **PayPal developer platform using free sandbox**.
- [ ] Meaningful AI tool/model/platform use; not a pre-scripted chat animation.
- [ ] A functioning prototype: hosted working demo **or** complete reproducible build/run instructions; a static mockup is insufficient.
- [ ] Public code repository with **all needed source, assets and instructions**.
- [ ] **Visible top-level open-source LICENSE**; choose/review a genuine OSI-compatible license before publishing.
- [ ] Text description of what it does and why it matters.
- [ ] Name AI models/services and explain exactly how each was used.
- [ ] Public **YouTube demo under three minutes**, showing working build on intended device; avoid unlicensed music/assets.
- [ ] Judge test access/documentation must work during evaluation; ensure sandbox secrets are not exposed.
- [ ] Submit actual Devpost form before deadline and verify successful submission.

## 3. Official judging dimensions

| Criterion | Demonstration we should provide | Evidence |
|---|---|---|
| **Technological implementation** | Real OpenAI function call + PayPal sandbox create + GET, defended by approval and retry rules | Provider invoice ID, logs, tests |
| **Design** | Coherent conversation, preview, approval, timeline and dashboard | Working UI screen-recording |
| **Potential impact** | Quantifiable reduction in manual invoice preparation steps, clear user persona | Before/after workflow comparison (label estimates) |
| **Innovation / idea** | Explainable human-governed agent with audit and analytics, not chatbot-only | Architecture and failure-case demo |
| **Presentation** | Clear problem→product→real execution→results narrative | Video under 3 minutes |

The Devpost rules state evaluation criteria but **do not require all sponsor tools**. Do not invent numeric score weighting unless officially documented.

## 4. Sponsor technology plan

| Sponsor | PayPilot role | Intent | Evidence for use |
|---|---|---|---|
| **AG Grid / AG Studio** | Embedded self-service receivables analytics; optional Studio Agent Framework | **Selected P1** | Functional Studio report with charts, filters, custom theme and provider-backed data |
| **APIMatic** | Context Plugin for PayPal API coding-agent guidance | **Selected developer tooling** | README credits + provenance notes; actual plugin use in dev workflow |
| **Postman** | PayPal and internal API collection/testing | **Selected developer tooling** | Exported redacted collection, test assertions |
| **Render** | Hosting candidate | **Selected if budget allows** | Working URL and deploy architecture |
| Elastic | Semantic search across large invoice dataset | Deferred | Not needed for MVP |
| Zapier | Business notifications / external integration | Deferred | Approval complexity |
| Bryntum | Due-date calendar/scheduling | Deferred | Limited core value before deadline |
| KERNEL | Browser agent infrastructure | Deferred | Unnecessary privilege/security |
| Astropods | Agent deployment infrastructure | Deferred | Duplicates our service stack |
| Channel3 | Product commerce catalog | Deferred | Invoicing persona does not need product catalog |

If AG Studio is used for a sponsor prize, the sponsor page encourages **Studio's own dashboard features and Agent Framework**. A plain AG Grid table alone may not best meet that judging emphasis. Check the [AG Grid sponsor page](https://paypalaihackathon.devpost.com/details/aggrid) and [Studio docs](https://www.ag-grid.com/studio/react/ai/).

## 5. Video script (target 2:40–2:50)

| Time | Scene | Show—not just narrate |
|---|---|---|
| 0:00–0:20 | Problem/persona | Freelancer handles repetitive invoice work |
| 0:20–0:45 | Natural-language request | Model-generated typed intent / customer clarification |
| 0:45–1:10 | Review and approval | USD 200 less 10% = USD 180; exact recipient and action |
| 1:10–1:40 | Real PayPal Sandbox | Actual invoice draft created; verified ID, retrieve provider status |
| 1:40–2:05 | Safety | Rejected/stale approval blocks execution; timeline shows evidence |
| 2:05–2:30 | AG Studio dashboard | Filter invoices, explore status and totals; AI chart tool if working |
| 2:30–2:45 | Impact and stack | Concise stack and clear product benefit |

Never stage a mock API response as genuine PayPal evidence. If a stretch feature is not working, remove it from the script.

## 6. Copy-ready submission narrative outline

**Name:** PayPilot — Explainable AI for Invoice Operations.  
**Tagline:** From a natural-language invoice request to an approved, verified PayPal Sandbox workflow.  
**Problem:** Freelancers repeatedly translate informal requests into error-prone invoice forms.  
**Solution:** OpenAI proposes typed actions; deterministic finance rules validate; users approve; a sandbox adapter executes; provider records and an auditable dashboard prove the outcome.  
**Differentiator:** Explicit financial trust boundary and explanatory timeline, with interactive receivables analytics.  
**What we actually built:** Fill only after verification (do not pre-claim AG Studio, sending, webhooks, or deployment).

## 7. Final-day release gate

- Test full demo from a **clean browser / independent user account** and verify provider ID and status.
- Public repository has license, no secrets, working setup instructions, truthful feature list.
- Video is published publicly on YouTube under 3 minutes and URL opens incognito.
- Submission includes tools used (OpenAI, PayPal, LangGraph, AG Studio if genuinely integrated, APIMatic/Postman/Render if actually used).
- All demo credentials sandbox-only and scoped; trial/license remains valid through judging.
- Check latest Devpost announcements, submit and confirm receipt.

## 8. Official links

- [PayPal AI Hackathon — Devpost](https://paypalaihackathon.devpost.com/)
- [Official Rules](https://paypalaihackathon.devpost.com/rules)
- [Deadline and schedule](https://paypalaihackathon.devpost.com/details/dates)
- [FAQs and sponsor access](https://paypalaihackathon.devpost.com/details/faqs)
- [PayPal announcement](https://developer.paypal.com/community/blog/PayPal_AI_Hackathon/)
