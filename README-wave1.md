# Deskmate Gate: Routing Analysis and Measurement

Companion to `gate.py`. Run the included checks with `python3 gate.py`.

## Section A: Written analysis

My gate uses deterministic source comparisons, not model confidence. It auto-creates loads with valid fields, one matching pound weight, and no detected handling conflict. Dates, ZIPs, and commodities are not verified against the source: shippers catch about 80% of wrong dates, and routing rejects most wrong ZIPs.

Weight disagreements involving either value at or above 40,000 lb, plus exactly 45,000 lb loads, qualify for review. Handling keyword disagreements and contradictory no-handling statements also qualify. Both signals together use the weight allocation. Invalid output and other unverifiable weights are rejected for correction. Category overflow is rejected, never promoted to auto-create.

I reserve 90 weekly handling reviews and 30 weight reviews, with no borrowing. Handling receives more capacity because missing requirements caused claims, including one for $6,200. Weight errors caused 11 dry runs at $850: $9,350 last quarter. The split and 40,000 lb floor are provisional choices, not statistically optimized thresholds. Unused slots and overflow can coexist, and broker clarification still costs time.

The supplied data is inconsistent: 182 fully correct emails cannot coexist with only 149 correct handling fields. I exclude the aggregate row. Multiplying field counts by 14 projects 294 wrong weights, 98 missing weights, 714 handling errors/omissions, and 238 wrong dates weekly. These overlap and are not routing counts.

For a planning scenario, direct rejects come from the table: 98 missing weights + 294 wrong weights − 70 sent to weight review + 98 other missing fields = 420. I assume 210 handling and 70 weight review candidates; the table cannot size those two. Overlap is ignored.

| Final bucket |                                          Weekly emails |  Share |
| ------------ | -----------------------------------------------------: | -----: |
| Auto-create  |                                                  2,100 | 75.00% |
| Hold         |                                          90 + 30 = 120 |  4.29% |
| Reject       | 420 + 120 handling overflow + 40 weight overflow = 580 | 20.71% |

Replay must replace this scenario before rollout.

The main error class I knowingly let through is missed handling the keywords cannot detect, including semantic contradictions. It caused two claims last quarter, one for $6,200, and remains possible. I also allow valid-looking wrong dates and commodities: about 238 wrong dates weekly implies roughly 48 missed pickups, with no direct charge. Local checks measured under 5 ms p95 on a 64,000-character email on my laptop; added production p95 must still meet 400 ms.

## Section B: Edge cases and measurement

### B1: Edge-case reasoning

**NOTE**: I confirm that this section was written unaided without the help of AI tools.

1. **Wrong but valid pickup date:** the email says `2026-11-05`, but the extraction contains `2026-11-06`. With matching weight and no handling conflict, the gate auto-creates because it validates date format without comparing it against the email.
2. **Handling requirement outside the vocabulary:** the email says “keep refrigerated,” but `special_handling` is empty. With matching weight, the gate auto-creates because refrigeration is outside the tarp/team-driver/hazmat vocabulary.
3. **Negated handling instruction:** the email says “No tarp needed,” and the correct extraction says `none`. The gate sees tarp only in the email and needlessly holds the load when handling capacity is available.
4. **Wrong meaning despite matching keywords:** the email says “Hazmat required,” but the extraction says “not hazmat.” Both contain the keyword, so the gate can auto-create despite the contradiction.
5. **A valid load exactly at the boundary:** the source and extraction both say `45,000 lbs`, and an established business policy already permits the requested equipment. The gate still holds the load because it does not receive that equipment-policy evidence. This is a needless hold only under that stated policy assumption.

### B2: How I would measure the gate

These are proposed acceptance targets requiring agreement with operations, not results already achieved.

| Metric                                            | Source                                         | Proposed criterion                                                                                                             |
| ------------------------------------------------- | ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Wrong weight or handling among auto-created loads | Random audit                                   | At most 3 erroneous emails in 120 audited over four weeks; count each email once                                               |
| Unnecessary hold rate                             | All review outcomes                            | At most 50%; reviewer determines whether escalation was avoidable, not merely whether fields changed                           |
| False-reject rate                                 | Random rejection audit                         | At most 20% of 80 rejected emails audited over four weeks were actually safe to auto-create under the intended business policy |
| Reject share                                      | Gate logs                                      | At most 30% weekly; track broker clarification effort separately                                                               |
| Review admissions                                 | Gate logs                                      | At most 90 handling and 30 weight per week; track overflow and unused capacity by category                                     |
| Added end-to-end p95 latency                      | Comparable production timing with/without gate | At most 400 ms                                                                                                                 |
| Wrong-truck dry runs                              | Billing records                                | Quarterly objective: at most 2, versus baseline 11                                                                             |
| Handling claims                                   | Claims records                                 | Quarterly objective: at most 1, versus baseline 2; investigate every claim and its severity                                    |

**Early acceptance:** capacity, reject-share, and latency criteria must pass in each of four consecutive weeks; pooled audit and review-outcome criteria must pass across those four weeks. Quarterly business objectives are assessed separately at quarter end. A severe observed escape triggers immediate investigation even if aggregate targets pass.

**Sampling:** the engineer audits 60 unique emails each week, separately from the 120 operational reviews. This is additional work, approximately two hours at two minutes per email; actual time must be recorded and sustained engineering capacity agreed.

- **30 uniformly random auto-created loads:** compare the extraction against independently labeled source facts. Four weeks yield 120 observations. Three errors is an observed 2.5% rate, not evidence that the true rate is below 2.5%. With zero errors, an approximate one-sided 95% upper bound is 2.5%, assuming representative independent observations. Report counts and uncertainty. If weekly auto-create volumes differ materially, weight weekly estimates by volume.
- **10 additional targeted auto-created loads:** prioritize explicit source or extracted weights near the equipment threshold and handling-related language. Exclude the random sample and report results separately. If fewer than ten qualify, fill with random auto-created cases and record the mix. Exact-45,000 loads will normally be held, so inspect their outcomes through review records.
- **20 uniformly random rejected loads:** independently judge whether rejection was justified and record the reason, including capacity overflow. Pool four weeks for the 80-case false-reject metric and report sample uncertainty.

Reviewers record every hold’s outcome, correction, and whether escalation was necessary. Confirmation without changing a value can still be a justified review. Do not count operational reviewers as an independent audit of their own accuracy.

Before launch, correct the holdout inconsistency and replay all 200 labeled emails to measure signal overlap, safe-load rejection, and harmful escapes. Project category demand to 2,800 emails and simulate the weekly limits; do not apply the full 120-slot weekly budget directly to a 200-email replay and call that a weekly estimate. Run shadow mode for one week to observe real demand and latency without extra POSTs. Re-evaluate after rule changes; repeated tuning on the same 200 emails requires a fresh labeled sample for final validation.

## Section C: AI usage log

**Tools:** Claude Code and ChatGPT.

### 1. Planning the design

- **What I asked the AI to help with:** for an explanation of Wave 1 and help structuring the implementation.
- **What it gave me:** from Claude, a requirements breakdown and identification of the inconsistent all-fields-correct row; from ChatGPT, step-by-step gate code.
- **What did I keep, change, or reject — and why:** I used the field-level counts provisionally and excluded the inconsistent aggregate row. The available table does not establish gate bucket counts.

### 2. Challenging the first gate with another review

- **What I asked the AI to help with:** Claude to check the initial `gate.py` against the challenge.
- **What it gave me:** findings that passing checks concealed excessive rejection of ordinary loads and that the 45,000 versus 4,500 case was rejected rather than considered for review. Claude proposed and applied changes.
- **What did I keep, change, or reject — and why:** I brought that critique to ChatGPT instead of accepting passing checks as sufficient evidence. The revised design allows ordinary and keyword-matched loads, uses a Claude-proposed 40,000 lb review floor, and reserves weight-review capacity. The threshold remains provisional.

### 3. Testing and correcting the revised code

- **What I asked the AI to help with:** ChatGPT to inspect the revision and supply the corrected file.
- **What it gave me:** findings about an extracted-only handling keyword escaping checks, asymmetric capacity reservation, invalid budget state, and inconsistent test fixtures.
- **What did I keep, change, or reject — and why:** I asked ChatGPT to implement corrections. It changed the comparison, validated counters and categories, corrected fixtures, and implemented fixed 90/30 limits. This allocation was AI-proposed; it protects both categories but may leave capacity unused. ChatGPT and Claude each ran all 14 checks, and they passed. Those checks do not establish production accuracy or latency.
