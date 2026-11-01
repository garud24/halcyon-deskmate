# Deskmate Agent: Causal Analysis and Regression Gate

Companion to `diagnosis.md`. Code references use statements rather than unverified line numbers. This is a proposal; production results and execution of a revised implementation are not claimed.

## Section A: Written analysis

My leading hypothesis is that larger tool results and longer runs reinforce each other. Week 5 increased retrieval from three chunks to ten; Week 6 added fifty historical loads as raw JSON. The loop appends every result to `messages` and sends the accumulated conversation on subsequent calls. This explains a plausible mechanism, not a measured attribution between the two releases.

Input tokens increased about 4.1 times and tool calls about 2.4 times. These are intermediate workload measures, while cost, latency, and broker dissatisfaction are outcomes. Tool calls are not model calls; dividing aggregate medians cannot establish tokens per call or separate causal contributions. More context may increase searching or distract from current-shipment evidence, but harder emails could also lengthen runs.

Cap hits increased 9.2 percentage points and escalations 10.7 points. Returning no draft at the cap plausibly contributes to escalation, but the table does not join these events. Broker acceptance fell 23 points while extraction accuracy fell three; the holdout measures extraction, not rate selection or quote usefulness. Existing broker corrections and incident records are needed to identify those failures.

Traffic growth increases total spending and may increase queueing, but does not independently explain the per-email processing-cost increase. The pricing service’s 400 ms median cannot establish its tail contribution. Dry-run charges are another business outcome: $9,400 monthly exceeds approximately $2,600 monthly processing spend at current volume. Their mechanism remains uncertain and the finance cap does not directly prevent them.

Cost must fall from $0.147 to below $0.05, a reduction greater than 65.99%. At 4,100 emails, that means less than $205 weekly versus $602.70 currently. Dividing average processing cost by median input tokens is not a valid input-token price. It cannot prove a required token count or that four tool calls meet the target.

Instead, paired replay will sum input/output usage across every model call, apply actual billed rates, include other processing charges, and divide by all processed emails, including incomplete attempts. Candidate changes reduce returned evidence and unnecessary work; their savings remain unmeasured. I will use existing telemetry and local replay immediately, then add production instrumentation after the two-week restriction. If measured cost cannot meet the ceiling without unacceptable quality loss or broker burden, I will report the gap and propose narrowing supported workflows, without changing the finance target.

## Section B: Edge cases and the evaluation that should have existed

### B1: Edge-case reasoning

**NOTE**: I confirm that this section was written unaided without the help of AI tools.

1. **Conflicting shipment weights (Not visible in metrics):** the email states 42,000 lbs, while shipper history contains an older 48,000 lb load. Both remain in context, and the loop has no deterministic check preventing historical weight from being used in the current draft.

2. **Draft created before a timeout (Not visible in metrics):** `create_load_draft` creates a draft, but its response times out. If the tool raises an exception, the shown function exits without handling it; if an outer caller retries the email, another draft may be created because the loop records no durable creation outcome.

3. **Valid JSON with missing evidence (Not visible in metrics):** shipper history omits equipment requirements or handling qualifiers. The loop appends the incomplete response without validating its completeness, and the model may produce a draft without recognizing the missing evidence.

4. **Multiple shipments in one thread (Not visible in metrics):** an email contains two loads with different dates, weights, and destinations. The loop has no explicit shipment separation or validation, so the model may combine fields from different loads into one draft.

5. **Slow tool call:** a pricing request stalls or returns very late. The original loop has no explicit wall-clock deadline or tool timeout, so the 12-iteration cap does not bound elapsed time. If the tool eventually returns, processing continues.

### B2: Regression gate

#### Comparison and case set

For the historical Week 5 gate, compare the pre-Week-5 top-3 baseline with an otherwise identical top-10 candidate. Keep history-tool availability and every other setting identical between arms. For the current recovery release, use the Week 8 production configuration as a separate baseline. Do not conflate these comparisons.

Use 120 real, de-identified emails with adjudicated, broker-approved expectations:

| Primary stratum                                     | Cases | Purpose                                                   |
| --------------------------------------------------- | ----: | --------------------------------------------------------- |
| Ordinary lanes                                      |    60 | Represent everyday performance                            |
| Rare lanes or exceptions                            |    30 | Test whether lower-ranked guidance improves useful recall |
| Equipment-boundary weights or handling requirements |    20 | Exercise high-cost operational decisions                  |
| Long threads or multiple loads                      |    10 | Exercise context and completion behavior                  |

Assign each case one primary stratum to avoid double-counting. Freeze timestamped pricing/history/capacity snapshots, model settings, and prompts. Capture top-10 retrieval results and slice to top-3 for the controlled comparison. Stub draft creation and record its attempts. Run each case three times per configuration: 720 runs per paired evaluation. Randomize execution order.

Labels include expected source facts, approved equipment policy, required handling, relevant guidance IDs, acceptable rate ranges for the snapshot date, and whether a draft or explicit clarification is appropriate. Broker time for label validation is a scheduling dependency. The existing extraction holdout alone does not supply quote-quality labels.

#### Per-case checks

| Check                       | Method                           | Per-run pass                                                                           |
| --------------------------- | -------------------------------- | -------------------------------------------------------------------------------------- |
| Weight, equipment, handling | Automated comparison with labels | All mandatory facts and policy requirements correct                                    |
| Rate                        | Automated range/qualifier checks | Within the labeled range with required conditions preserved                            |
| Guidance coverage           | Automated evidence-ID check      | All case-specific required evidence present; acceptable alternatives listed in labels  |
| Completion and side effects | Automated trace assertions       | Correct draft/clarification outcome, within limits, at most one draft-creation attempt |
| Draft usefulness            | Blinded human review             | Broker would approve without material edits; preferences and reasons recorded          |
| Resource use                | Harness measurements             | Record total usage, calls, rounds, and elapsed time across the whole email             |

A noncritical case passes when at least two of three runs pass all applicable automated correctness/completion checks. Any new critical weight, equipment, or required-handling error in any repetition blocks release pending investigation; majority voting cannot hide it.

Broker review covers up to 30 paired outputs: 20 randomly selected differing cases and 10 randomly selected remaining cases. Reviewers are blinded to configuration. Record candidate wins, baseline wins, and ties; disclose the actual mix if fewer cases differ. Budget approximately two hours, verify actual time, and do not claim this targeted panel estimates population acceptance.

#### Release-blocking thresholds

All thresholds except the finance ceiling are provisional and require operations agreement before evaluation.

| Measure              | Turns release red when                                                                                                                |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Newly failing cases  | At least 3 baseline-passing cases fail candidate, regardless of improvements elsewhere                                                |
| Critical regressions | Any new critical weight, equipment, or handling error in any repetition                                                               |
| Absolute correctness | Fewer than 114 of 120 cases pass, or any unresolved critical error remains in the candidate                                           |
| Input-token growth   | Mean total input tokens per email exceed paired baseline by more than 15%                                                             |
| Processing cost      | Mean total cost per processed email exceeds $0.05; require an operational margin below the ceiling for rollout                        |
| Latency regression   | Realistically timed replay p95 exceeds baseline by more than 20%                                                                      |
| Incomplete outcomes  | More than 3% of attempts end incomplete                                                                                               |
| Blinded preference   | More baseline wins than candidate wins; ties are neutral. No differing cases means no preference regression, not proof of improvement |

Report raw counts and uncertainty alongside thresholds. Run baseline-versus-baseline repetitions first. If noise approaches a decision boundary, increase repetitions or investigate unstable cases; do not automatically relax gates. The $0.05 ceiling remains fixed. For recovery candidates, compare critical failures against labels as well as the degraded baseline so existing serious errors cannot be grandfathered in.

Frozen responses alone remove live service delays. Report model/orchestration replay latency separately; preserve representative recorded tool delays for a timed replay if available. Without such timing evidence, the end-to-end latency result is provisional and must be verified with production measurements. Estimate costs using actual usage/rates and report snapshot assumptions, including cached-token billing where applicable.

#### Would this have blocked Week 5?

It would have blocked the release if measured token growth exceeded 15%, cost exceeded the ceiling, or another gate failed. The supplied table cannot show whether Week 5 alone crossed these limits.

For illustration only: if equal-sized retrieved chunks contributed fraction f of baseline cumulative input tokens, increasing three to ten multiplies that component by 10/3. With unchanged call patterns and exposure, total growth is approximately (7/3) × f. It exceeds 15% when f exceeds about 6.4%. Those assumptions need testing; agent behavior may change as well.

Rare-lane improvements are evaluated explicitly. They do not automatically override failed gates. Threshold changes require a documented rationale and fresh validation; finance’s ceiling cannot be waived. Keep new validation cases separate after tuning, because repeated use of the same case set can overstate performance.

## Section C: AI usage log

**Tools:** ChatGPT and Claude Code.

### 1. Understanding the problem and forming a hypothesis — ChatGPT

- **What I asked the AI to help with:** explain Wave 2 simply and assess my proposal to change history JSON to a list and reduce retrieval size.
- **What it gave me:** feedback that formatting alone may not reduce tokens, that history should be selectively bounded, and that accumulated context is resent each round.
- **What did I keep, change, or reject — and why:** the draft focuses on reducing relevant content volume, with top-3 as a baseline and top-5 as an experiment. These remain hypotheses to evaluate.

### 2. Testing without new instrumentation — ChatGPT

- **What I asked the AI to help with:** how to investigate while production instrumentation is blocked for two weeks.
- **What it gave me:** an existing-evidence checklist and an offline comparison separating retrieval and history changes.
- **What did I keep, change, or reject — and why:** incorporated frozen snapshots, stubbed draft creation, repeated runs, and local usage/timing collection into the three-week plan. Availability of existing records is not assumed.

### 3. Correcting the causal and evaluation claims — ChatGPT

- **What I asked the AI to help with:** check whether the README and diagnosis were consistent, then apply the corrections to both files.
- **What it gave me:** findings that median ratios did not establish causal attribution or cost savings, the deadline omitted tools, draft-attempt tracking was incomplete, and evaluation thresholds needed precise baselines and failure rules.
- **What did I keep, change, or reject — and why:** requested the corrected drafts. They replace the four-call cost forecast with measured accounting, specify deadline propagation and ambiguous draft outcomes, and distinguish historical retrieval evaluation from current recovery evaluation. These are AI-assisted revisions awaiting my review; they are not invented examples of independent disagreement.
