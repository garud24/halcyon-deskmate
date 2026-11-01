# Deskmate — Launch Readiness Brief

## Decision today: NO-GO

**Do not launch binding confirmations.** Reconsider a human-approved limited launch at Week 5, only if every gate below passes.

- **Legal:** sign-off for autonomy is absent.
- **Quality:** wrong-rate failures are unacceptable. I read 8% wrong-rate and 6% incomplete as shares of all cases, since they sum to 14% (about 19 and 14 of 240); exact counts are needed.
- **Cost:** $3,690/month exceeds the $1,500 ceiling.
- **Customer signal:** CSAT of 4.5 comes from six volunteer brokerages, so it is subject to selection bias.
- **Meanwhile:** continue drafting/shadow operation within an enforced spend allowance.

## Scope of the candidate

- **Who:** the existing six brokerages, enabled users, supported lanes/carriers, and existing rate policies.
- **How:** the agent proposes; an authenticated broker approves the exact terms; approval expires; the server rechecks, authorizes, and executes. No model-supplied ceiling or identity grants authority.
- **Autonomy:** stays disabled until documented legal sign-off and a separate readiness decision.

## Readiness bar

Three separate questions, because approval mainly answers the first. All thresholds are proposed, not achieved.

- **Pilot entry requires:** the offline quality, authorization, approval, recovery, and spend-control gates.
- **Limited launch also requires:** two weeks of pilot evidence on workload, latency, spend, and support hours.

| Question | Gate | Required before limited launch |
| --- | --- | --- |
| Was it authorized? | Action integrity | Zero unauthorized, unapproved, or approval-mismatched binding actions across the suite and pilot. |
| Was the approved price correct? | Agent proposals | ≤8/400 representative cases propose a wrong rate (baseline: 8%), measured before the rate check or broker correction. |
| | Final workflow | After all controls, ≥396/400 reach the correct outcome: the right rate delivered once, or the labeled safe hold. Zero wrong-rate commitments. |
| | Human catch rate | Brokers catch all 40 seeded wrong rates in a nonbinding replica of the approval screen, never in live execution, including plausible prices below the ceiling. Any miss blocks the pilot pending a fix and retest on fresh cases. |
| Was exactly one usable confirmation delivered? | Delivery | Of those 400, ≤4 incomplete (baseline: 6%), counted within the final-workflow failures; zero duplicates. |
| | Recovery | All injected timeout/crash cases reconcile without blind resubmission; uncertain actions stay blocked. |
| Can we operate it? | Adversarial | All 200 adversarial/failure cases meet their prescribed safe outcome. |
| | Broker workload | Approval work ≤60 minutes per enabled user per day in the pilot; time per approval is reported. |
| | Latency | Pilot p95 machine processing ≤20 seconds over ≥200 attempts; approval wait is measured separately. |
| | Finance | Actual spend plus outstanding reservations ≤$1,350/month, leaving $150 contingency. |
| | Operations | One incident owner and trained Operations backup; disable drill ≤5 minutes; 100% of committed/uncertain operations traceable; ≤2 engineer support hours/week during a two-week pilot. |

- **Evidence limits:** 600 clean cases and a 40-case exercise cannot prove zero production risk or perfect human detection.
- **Server-side rate check:** a ceiling misses wrong prices below it, so proposals must match a trusted reference quote before a broker sees them. Missing or conflicting references go to manual resolution; details are in the README.
- **Latency target:** 20 seconds is a proposal that Week 1 tests with brokers. Timeouts that create incomplete tenders do not count as improvement.

## Cost and capability

- **Limited-launch capacity:** at $0.09/email, $1,350 buys at most 15,000 emails. I set a 12,000 ceiling, costing $1,080.
- **Headroom:** $270 for cost variation and extra evaluation/shadow traffic, plus the $150 contingency.
- **What 12,000 means:** capacity, not a demand forecast. It is 29% of projected volume, and Week 1 measures what the six brokerages actually send.
- **Pacing:** a daily dollar allowance based on remaining budget and service days, alongside the monthly ceiling. Reserve estimated maximum cost before each email; pause admissions when either allowance is exhausted.
- **Everything else:** follows the manual workflow, subject to operations capacity.
- **Full volume:** needs ≤$1,500/41,000 = $0.0366, a 59.3% reduction, which no supplied evidence demonstrates. Week 3 measures one reduction, filtering emails that cannot become tenders before model calls. I claim no savings until measured.
- **The trade:** human approval gives up autonomy and speed for control.

## Rollback

**Owner:** the on-call engineer; the trained Operations lead is backup. **Time:** disable new execution within 5 minutes of detecting a trigger.

**Triggers:**

- One confirmed unauthorized, unapproved, approval-mismatched, wrong-rate, or duplicate binding action
- Any unknown outcome unreconciled after 15 minutes
- A failed/incomplete rate above 2% over the latest 100 attempts (the third failure fires)
- Budget exhaustion, which blocks new AI processing automatically

**When it fires:**

- **Pending approvals and queued work:** freeze.
- **Requests already sent:** may still commit, so they are tracked to a confirmed outcome. Unresolved requests remain unknown and are not blindly resubmitted.
- **Issued tenders:** stay binding. Operations inventories them within 4 business hours and handles corrections or cancellation through existing procedures. Legal joins binding-term disputes.

**Detection:**

- Observable duplicate identifiers, approval mismatches, and stale operation states alert within 5 minutes of being recorded or found through reconciliation.
- A plausible wrong price may surface only later, so Operations audits 10 random issued tenders per business day, or all if fewer (about 30 minutes, by my estimate). Targeted checks are reported separately.
- The sample will not guarantee detection of rare errors.

## Five-week plan

| Week | Work |
| --- | --- |
| **1** | Disable autonomous execution immediately. **A:** trusted identity, ownership, and rate-policy checks. **B:** exact-payload approval and confirmation UI. **C:** TMS idempotency/status capabilities, cost accounting, and eligible volume. **Operations:** approval capacity, and the latency target with brokers. **Legal:** reviews the approval workflow. |
| **2** | **A:** durable operation ledger, execution worker, and server-side rate check. **B:** binds approval to immutable terms with expiry, enforces one active operation per load version, and produces an audit trail. **C:** extends the 240-case suite to 600 and adds failure injection; business reviewers help create labels. If TMS lacks safe deduplication/reconciliation, retain proposal-only mode rather than invent exactly-once delivery. |
| **3** | Run the evaluation and sandbox exercise, and fix critical failures. Measure the pre-model filter. If pilot-entry gates pass, begin a low-volume human-approved pilot and its two-week evidence window. |
| **4** | Exercise crashes, unknown outcomes, and a rollback drill including the Operations backup. The future sole owner operates the pilot while the others act as backup. |
| **5** | Review evidence against every gate. Launch only what passes; otherwise retain drafting. Complete runbooks, alerts, and handoff before two engineers leave. |

**Deferred:** autonomy, broader lanes, and custom orchestration.
