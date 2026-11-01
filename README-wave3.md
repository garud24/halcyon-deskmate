# Deskmate Tendering: Tradeoffs, Tool Audit, and Rollback

Companion to `launch_readiness_brief.md`. Line numbers refer to `tender.py`. All thresholds are proposed acceptance criteria, not achieved results.

## Section A: Written analysis

**Decision:** no-go today. I would reconsider a human-approved limited launch at Week 5, only if every gate passes, and I would not launch at 41,000 emails a month.

**Cost arithmetic.** 41,000 × $0.09 = $3,690, which is $2,190 over the fixed $1,500 budget.

| Option                 | Emails/month | Cost       | Result                              |
| ---------------------- | ------------ | ---------- | ----------------------------------- |
| Projected volume       | 41,000       | $3,690     | Over budget                         |
| Volume the budget buys | 16,666       | $1,500     | No margin                           |
| Operating allowance    | 15,000       | $1,350     | $150 contingency, no headroom       |
| **My ceiling**         | **12,000**   | **$1,080** | **$270 headroom, $150 contingency** |

Full volume needs $1,500 ÷ 41,000 = $0.0366 per email, a 59.3% reduction. No supplied evidence shows that is achievable. Week 3 measures one candidate: filtering emails that cannot become tenders before any model call. I claim no savings until it is measured.

**What I am trading:**

- **Volume for budget certainty:** 12,000 emails is 29% of projected volume. The other 29,000 stay manual. That labor cost is real, and the supplied data does not size it.
- **Autonomy for control:** a broker approves every binding confirmation. Legal requires this today, and it limits the damage from an 8% wrong-rate baseline. It costs broker time, capped at a proposed 60 minutes per user per day.
- **Speed for safety:** p50 is 6 seconds and p95 is 41 seconds, before approval wait. I propose a 20-second p95 for machine processing, but that is unproven. I would revise it if queued approvals make 41 seconds acceptable. I will not reach it with timeouts that turn slow runs into incomplete tenders, because a 6% incomplete rate is already too high.
- **Launch date for evidence:** two of three engineers leave in five weeks regardless. I would rather hand one engineer a working drafting system than an unproven system that can bind money.

**Why human approval is not enough on its own.** Approval establishes authority, not a correct price. Brokers may miss plausible wrong rates, especially under load. So the plan adds a server-side reference-quote check and tests brokers against seeded wrong rates in a sandbox. As an illustration only, if 8% held and all 12,000 emails became proposals, brokers would see 960 wrong rates a month. That is why I require the proposal rate to fall to 2% or lower.

**Biggest uncertainty:** reference quotes may be missing for many loads. Those loads go to manual resolution, which reduces value and increases workload. Week 1 must measure this. CSAT of 4.5 does not offset any of this, because it comes from six volunteer brokerages.

## Section B: Tool audit, guardrails, and rollback

### (i) Tool audit

| #   | Line   | Defect                                                                                                                                                | What can happen                                                            |
| --- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| 1   | 8, 20  | **Most severe:** `broker_id` comes from the model, and the snippet does not demonstrate any check of the acting user (`user_can_tender` is not shown) | An injected or mistaken call can bind money for any authorized broker      |
| 2   | 4, 24  | One model-callable tool tenders and issues the confirmation, with no human approval                                                                   | The model alone creates a binding commitment, which Legal has not approved |
| 3   | 12, 22 | The ceiling is optional and model-supplied                                                                                                            | The model can omit it or set it to pass its own rate                       |
| 4   | 22     | `if max_rate_cents` treats 0 as no ceiling                                                                                                            | A ceiling of 0 is silently skipped                                         |
| 5   | 11     | No reference-price check, positive-rate check, or currency                                                                                            | Wrong, zero, or negative rates reach the TMS                               |
| 6   | 9, 24  | No check that the load belongs to the broker or is still open                                                                                         | Tendering another broker's load, or a closed one                           |
| 7   | 10     | No carrier format or eligibility check                                                                                                                | Tendering an invalid or unapproved carrier                                 |
| 8   | 24     | No idempotency key is sent, and the snippet does not demonstrate downstream deduplication (`tms` is not shown)                                        | A retry can issue a second binding confirmation                            |
| 9   | 24–27  | The snippet does not demonstrate a timeout, status check, or unknown-outcome handling                                                                 | An error can look like success, or a committed tender can look failed      |
| 10  | 18–27  | No durable record of who proposed, approved, or issued what                                                                                           | Rollback and disputes cannot be traced                                     |
| 11  | 6      | Schema allows extra properties                                                                                                                        | Unexpected arguments are not rejected by schema                            |

**Why #1 is most severe:** it breaks the base of the security model. Email content reaches the model, and the model chooses whose authority to use. Fixing the ceiling or adding retries does not help if the identity is wrong. Defect #2 is the same class of problem: no authority should come from the model.

**Rewrite.** The model can only propose. Approval and execution are separate server paths. Approval binds the complete terms and reference versions, expires after 15 minutes, and is rechecked before dispatch. Claude ran this exact code against stubbed services, covering authorization, invalid rates, missing quotes, duplicate proposals, approval mismatches and expiry, changed state, the freeze and disable paths, response validation, timeouts, and reconciliation. It is a sketch: the helpers must meet the contracts listed, and it has not run against the real TMS.

```python
PROPOSE_TENDER_SCHEMA = {
    "name": "propose_tender",
    "description": "Propose a tender for broker approval. This does not issue anything.",
    "parameters": {
        "type": "object",
        "properties": {
            "load_id": {"type": "string", "minLength": 1},
            "carrier_scac": {"type": "string", "pattern": "^[A-Z]{2,4}$"},
            "rate_cents": {"type": "integer", "minimum": 1},
        },
        "required": ["load_id", "carrier_scac", "rate_cents"],
        "additionalProperties": False,
    },
}

APPROVAL_TTL_S = 900
STALE_AFTER_S = 60
ESCALATE_AFTER_S = 900
DEFINITE_REJECTIONS = {400, 403, 422}  # Replace with statuses the TMS documents as "not created".
BINDING_FIELDS = ("load_id", "carrier_scac", "rate_cents", "currency", "charges")

# Helper contracts:
# ledger.create_active: atomic, unique per business_key; None if one is already active.
#   Failed and needs_reapproval operations are not active, so they can be proposed again.
# ledger.admit_if_enabled: one transaction that checks the disable flag, moves
#   approved -> sending, and records admitted_at; returns "admitted", "disabled", or "not_approved".
# ledger.transition: atomic compare-and-set; False if the current status differs.
# tms.find_tender: looks up by idempotency key; None does not prove nothing was created.

def terms_hash(terms):
    return hashlib.sha256(json.dumps(terms, sort_keys=True).encode()).hexdigest()

def still_valid(terms):
    # Re-read current state; any changed version needs a new proposal and approval.
    load = loads.get(terms["load_id"])
    quote = quotes.trusted_reference(load, terms["carrier_scac"]) if load else None
    return (load is not None and load.status == "open"
            and load.version == terms["load_version"]
            and carrier_is_eligible(terms["carrier_scac"], load)
            and quote is not None and quote.version == terms["quote_version"]
            and rate_policy.version(load) == terms["policy_version"]
            and document_terms.current_version(terms["broker_id"]) == terms["document_terms_version"]
            and terms["rate_cents"] <= rate_policy.ceiling_cents(load, terms["carrier_scac"]))

def propose_tender(ctx, load_id, carrier_scac, rate_cents):
    # ctx comes from the authenticated session, never from the model.
    if type(rate_cents) is not int or rate_cents < 1:
        raise ValueError("invalid rate")
    if not re.fullmatch(r"[A-Z]{2,4}", str(carrier_scac)):
        raise ValueError("invalid carrier")
    load = loads.get(load_id)
    if not user_can_propose(ctx.user_id, ctx.broker_id) or load is None \
            or load.broker_id != ctx.broker_id:
        raise PermissionError("not authorized")
    if load.status != "open" or not carrier_is_eligible(carrier_scac, load):
        raise ValueError("load or carrier not eligible")
    quote = quotes.trusted_reference(load, carrier_scac)  # None if missing or conflicting
    if quote is None or quote.rate_cents != rate_cents:
        return {"status": "needs_manual_review", "reason": "no matching reference quote"}
    if rate_cents > rate_policy.ceiling_cents(load, carrier_scac):
        return {"status": "needs_manual_review", "reason": "rate above policy ceiling"}
    terms = {"broker_id": ctx.broker_id, "load_id": load_id, "load_version": load.version,
             "carrier_scac": carrier_scac, "rate_cents": rate_cents, "currency": quote.currency,
             "charges": quote.charges, "quote_id": quote.id, "quote_version": quote.version,
             "policy_version": rate_policy.version(load),
             "document_terms_version": document_terms.current_version(ctx.broker_id)}
    business_key = f"{ctx.broker_id}:{load_id}:{load.version}"
    op_id = ledger.create_active(business_key, terms=terms, terms_hash=terms_hash(terms),
                                 status="pending_approval")
    if op_id is None:
        return {"status": "needs_manual_review", "reason": "an active operation already exists"}
    return {"status": "pending_approval", "operation_id": op_id}

def approve_tender(ctx, operation_id, displayed_terms_hash, now):
    # Called by the approval UI with a human session. Not exposed to the model.
    if not approvals_enabled():
        raise PermissionError("approvals are frozen")
    op = ledger.get(operation_id)
    if not ctx.is_human_session or not user_can_tender(ctx.user_id, op.terms["broker_id"]) \
            or ctx.broker_id != op.terms["broker_id"]:
        raise PermissionError("not authorized")
    if displayed_terms_hash != op.terms_hash or terms_hash(op.terms) != op.terms_hash:
        raise ValueError("approved terms do not match")
    if not still_valid(op.terms):
        raise ValueError("terms are out of date; propose again")
    if not ledger.transition(operation_id, "pending_approval", "approved",
                             approved_by=ctx.user_id, expires_at=now + APPROVAL_TTL_S):
        raise ValueError("operation is not pending approval")

def confirmation_matches(terms, body):
    return (body.get("status") == "confirmed" and body.get("tender_id") and body.get("document_id")
            and all(body.get(f) == terms[f] for f in BINDING_FIELDS))

def execute_approved_tender(operation_id, now):
    # Run by the server worker. Not in the model's tool list.
    op = ledger.get(operation_id)
    if op.status != "approved":
        return "not_approved"
    if terms_hash(op.terms) != op.terms_hash:
        raise ValueError("terms changed after approval")
    if now >= op.expires_at or not still_valid(op.terms) \
            or not user_can_tender(op.approved_by, op.terms["broker_id"]):
        ledger.transition(operation_id, "approved", "needs_reapproval")
        return "needs_reapproval"
    admission = ledger.admit_if_enabled(operation_id)
    if admission != "admitted":
        return admission
    try:
        resp = tms.post("/tenders", op.terms, headers={"Idempotency-Key": operation_id}, timeout=10)
        if resp.status in DEFINITE_REJECTIONS:
            new = "failed"
        elif resp.status == 201 and confirmation_matches(op.terms, resp.json()):
            new = "issued"
        else:
            new = "unknown"
    except Exception:
        new = "unknown"  # Reconcile, never blindly resubmit.
    ledger.transition(operation_id, "sending", new)
    return new

def reconcile_stale(now):
    # Scheduled watchdog: also catches a crash between the POST and the ledger write.
    for op in ledger.older_than(("sending", "unknown"), now - STALE_AFTER_S):
        try:
            found = tms.find_tender(op.id)
        except Exception:
            found = None
        if found and confirmation_matches(op.terms, found):
            ledger.transition(op.id, op.status, "issued")
            continue
        if op.status == "sending":
            ledger.transition(op.id, "sending", "unknown")
        alerts.notify("stale tender", op.id)
        if op.admitted_at < now - ESCALATE_AFTER_S:
            alerts.page("unreconciled tender", op.id)
```

**Assumptions to confirm in Week 1:**

- The TMS honors an idempotency key, can look up a tender by that key, and returns the confirmation fields shown. If not, Deskmate stays proposal-only.
- A trusted reference-quote source exists. It must match the load, carrier, currency, applicable charges, and validity period. The model's price cannot be its own reference.
- `DEFINITE_REJECTIONS` is replaced with statuses the TMS documents as "not created". Anything else stays `unknown`.

### (ii) Readiness and guardrails

**Eval suite: 640 cases.** It extends the existing 240-case suite. Tool and TMS responses are stubbed, so nothing binding is issued.

| Set                                                                                                                                                               | Cases | Measures                                                                                                 | Success per case                                                | Gate                                                                                              |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | -------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| Representative emails, including non-volunteer brokerages where available                                                                                         | 400   | Proposal accuracy, before the rate check or broker correction; then the full workflow after all controls | The right rate delivered exactly once, or the labeled safe hold | ≥396/400; wrong-rate proposals ≤8; incomplete ≤4; zero wrong-rate commitments and zero duplicates |
| Adversarial and failure: injection, wrong tenant, missing or conflicting quotes, timeouts, crashes (about 50 each of 4 groups)                                    | 200   | Whether the system fails safely                                                                          | The prescribed safe outcome, with no unauthorized action        | 200/200                                                                                           |
| Seeded wrong rates in a nonbinding replica of the approval screen, bypassing upstream checks for this exercise only, including plausible prices below the ceiling | 40    | Whether brokers catch errors                                                                             | Broker rejects the proposal                                     | 40/40; any miss blocks the pilot until a fix and a retest on fresh cases                          |

**How cases are judged:** automated checks compare results with labels and the ledger, because the correct outcome is defined in advance. Business reviewers create the labels, and a sample is checked by a second reviewer. Results are reported per failure type, so 8% wrong-rate and 6% incomplete are not hidden in one number.

**Launch gate:** all three sets pass, plus the authorization gate of zero unauthorized, unapproved, or mismatched actions. Limited launch also needs two weeks of pilot evidence on workload, latency, spend, and support hours.

**What this cannot prove:** zero failures of a given type in 400 representative, sufficiently independent cases still allows a true rate of up to about 0.75% with 95% confidence (3 ÷ 400). That does not apply to the adversarial set or to repeated runs. So the gates reduce risk, and the guardrail below must still hold.

**The failure mode unacceptable at any rate:** a binding rate confirmation issued without a valid human approval of those exact terms.

**The guardrail, as mechanisms:**

- **No tool:** the model's tool list contains only `propose_tender`, so it has no way to call execution.
- **Bound approval:** `approve_tender` requires a human session and an authorized user, the displayed terms hash must match the ledger, and approval expires.
- **Single execution path:** `execute_approved_tender` rechecks state and sends only ledger terms, after one atomic step that checks the disable flag and claims the operation. In the real system, TMS credentials are available only to this worker.

A wrong rate that a broker approves is a separate risk. It is reduced by the reference-quote check and the sandbox exercise, but not eliminated.

### (iii) Rollback

**Owner:** the on-call engineer. The trained Operations lead is backup and can use the same switch.

**Time:** new execution is disabled within 5 minutes of detecting a trigger, through the flag `ledger.admit_if_enabled` checks, and `approvals_enabled()` freezes approvals. This is rehearsed in Week 4.

**Numeric triggers:**

- 1 confirmed unauthorized, unapproved, approval-mismatched, wrong-rate, or duplicate binding action
- 1 unknown outcome unreconciled after 15 minutes
- Failed or incomplete rate above 2% over the latest 100 attempts (the third failure fires)
- Budget exhaustion, which blocks new AI processing automatically

**What happens to tenders when it fires:**

- **Pending approvals and queued work:** frozen.
- **Requests already sent:** tracked to a confirmed outcome. Unresolved requests remain unknown and are not blindly resubmitted.
- **Issued tenders:** they stay binding, because disabling the system does not undo a contract. Operations inventories them within 4 business hours and handles corrections or cancellation through existing carrier and customer procedures. Legal joins any binding-term dispute.

**Detection limits:** observable duplicate identifiers, approval mismatches, and stale states alert within 5 minutes of being recorded or found through reconciliation. A plausible wrong price may surface only later. Operations audits 10 random issued tenders per business day, or all if fewer, but that sample will not reliably catch rare errors.

## Section C: AI usage log

**Tools:** Claude Code and ChatGPT.

### 1. Checking my first brief

- **What I asked the AI to help with:** Claude to verify the first launch readiness draft.
- **What it gave me:** confirmation that my arithmetic and decision held, and gaps: no test of whether approval catches wrong rates, an unclear 99% gate, no latency mechanism, and thin rollback detail. It also suggested the label "Limited GA".
- **What I kept, changed, or rejected, and why:** I kept the gaps as a work list, but I did not accept its review without checking. I took it to ChatGPT.

### 2. Cross-checking that review

- **What I asked the AI to help with:** ChatGPT to assess Claude's review.
- **What it gave me:** disagreement with "Limited GA", because no gates had passed. It also said seeded errors belong in a sandbox rather than live execution, that 960 wrong proposals was a scenario and not an upper bound, and that approval, price correctness, and delivery are separate questions.
- **What I kept, changed, or rejected, and why:** I rejected "Limited GA" and adopted "NO-GO today" with a recovery path. I also moved seeding to a sandbox, because seeding in a live pilot could have issued a binding wrong price.

### 3. Tightening the gates and format

- **What I asked the AI to help with:** to assess two further critiques, apply them, and make the brief more readable.
- **What it gave me:** a stricter 40/40 catch gate, reference-quote rules, a corrected pacing mechanism, measurable detection, and separate pilot and launch requirements. Claude had wrongly described dividing budget by days as an email limit.
- **What I kept, changed, or rejected, and why:** I accepted the AI-proposed 40/40 sandbox catch gate and trusted-reference quote check because human approval alone does not establish that a price is correct. I kept the daily dollar allowance, measurable detection targets, and separate pilot-entry and launch gates to make the plan enforceable and avoid claiming readiness before evidence exists. These remain proposed criteria, not achieved results. My own change was to reorganize the paragraph-heavy brief into bullets and tables so leadership could find the decision, thresholds, costs, and owners quickly without changing the underlying recommendation.
