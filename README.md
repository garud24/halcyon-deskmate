# Deskmate: Fix Plan and Test

Companion to `code-review-note.md`. Line numbers count from `import` in the original snippet.

## Section A — The one fix

I would ship one deterministic booking gate between `extract_load()` and `POST /loads` (line 34). It targets the highest-cost outcome in my review: a successful but incorrect booking.

A load proceeds only when three checks pass:

1. **Output contract:** require the six extraction fields, reject unexpected fields, validate ZIP and date formats, and require a finite, positive numeric weight, excluding booleans. Construct the outbound payload from approved fields and the caller-supplied broker ID.
2. **Source check:** normalize explicitly labeled freight weights and units from the email. Require one unambiguous weight matching the extraction. Compare numeric values, not substrings: `4500` must not match `45,000`. Missing, conflicting, or unsupported units block booking.
3. **Equipment policy:** replace lines 30–33 with an operations-approved rule accounting for commodity and weight, including exactly 45,000 lb. Weight alone cannot establish equipment suitability.

Unresolved loads stop before POSTing and require broker clarification through the existing workflow. I would shadow the gate first and agree an exception-volume limit with operations before enforcement; four people cannot absorb unlimited flags.

**Deferred:** prompt hardening leaves other fields vulnerable; missing duplicate protection leaves repeat bookings and ambiguous outcomes; dependency resilience remains unchanged, including indefinite TMS waits and unchecked HTTP errors; full-load logging and weak traceability remain.

**Limit:** this gate cannot prove source accuracy. An incorrect weight in the email can still pass, and conservative checks can delay legitimate bookings.

## Section B — Edge cases and one test

**NOTE**: I confirm that this section was written unaided without the help of AI tools.

### B1 — Edge-case reasoning

1. **Input or condition:** `weight_lbs: "45000"` which is a JSON string

   **Actual behavior:** Parsing will succeed, but comparison with integer `45000` will raise `TypeError`. Hence, no `POST` call will occur.

2. **Input or condition:** `weight_lbs` is null

   **Actual behavior:** This will parse as Python `None`. The comparison will raise `TypeError`. Hence, no `POST` call will occur.

3. **Input or condition:** `weight_lbs` is missing

   **Actual behavior:** Accessing `load["weight_lbs"]` will raise `KeyError`. Hence, no `POST` call will occur.

4. **Input or condition:** Model wraps valid JSON in Markdown fences

   **Actual behavior:** `json.loads()` will raise `JSONDecodeError` because the response begins with backticks. Hence, no `POST` call will occur.

5. **Input or condition:** Model returns []

   **Actual behavior:** JSON parsing will succeed, but assigning `load["broker_id"]` raises `TypeError` because the result is a list. Hence, no `POST` call will occur.

### B2 — One regression test

**Purpose:** catch an extracted weight of 4,500 lb for a source stating 45,000 lb, and check equipment routing when the extraction is correct.

**Fixture:** a stored email containing a single current load: “Steel coil, 45,000 lbs,” plus unambiguous origin, destination, and pickup date. For this test, the operations-approved policy explicitly assigns `flatbed` to this commodity at 45,000 lb. This is an explicit test policy, not a universal rule inferred from the threshold.

**Setup:** stub the model call with a complete, otherwise-valid extraction. Mock `POST /loads` to return a successful response. Run one parameterized test with two independent rows; reset mocks and state between rows. Neither row contacts the live TMS.

| Row              | Stubbed extracted weight | Expected gate result                                                   | Expected POST behavior                                                   |
| ---------------- | ------------------------ | ---------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| Misread          | `4500`                   | Blocked: source-weight mismatch; return a broker-clarification outcome | Zero calls                                                               |
| Correct boundary | `45000`                  | Accepted under the fixture policy                                      | Exactly one call containing `weight_lbs: 45000` and `equipment: flatbed` |

**Pass/fail:** both rows must meet every expected result. A POST in the misread row, a missing or duplicate POST in the accepted row, or an incorrect weight/equipment payload fails the test. The original code fails both rows under this policy: it posts a `dry_van` load in each.

Run this fixed regression test on every change. It tests the gate deterministically; it does not measure how often the live model misreads emails or establish duplicate protection.

**Sampling the 2,800 weekly emails:** during shadow evaluation, run the gate against all weekly email/output pairs without making additional POSTs. This requires access to retained emails and corresponding model outputs; the snippet does not provide that capture. Track the would-block rate across the whole set.

Manually compare 100 unique email/output pairs each week:

- **60 uniformly random emails:** estimate ordinary traffic error rates. Keep the random-sample result separate. Zero errors in 60 gives an approximate 95% upper bound of 5%, so it cannot establish that rare errors are absent.
- **40 additional targeted emails:** prioritize source weights around 40,000–46,000 lb and steel/coil emails whose extracted weights are under 10,000 lb. Use source text as well as model output to select cases, so misreads do not disappear from the boundary sample. Exclude the random sample; if fewer than 40 qualify, review all qualifying cases and fill the remainder randomly, reporting the actual mix.

Measure incorrect weights and equipment among accepted cases, unnecessary blocks, and exception volume. Each sampled accepted error triggers investigation and a new regression fixture. Report equipment disagreements against the approved policy, not reviewer intuition.

At two minutes per email, this sample costs approximately 3.3 person-hours weekly, shared across the team. Broker follow-up is additional work. Agree the acceptable flag rate and available follow-up capacity before rollout; exceeding that capacity keeps the gate in shadow mode pending adjustment. Existing booking risks persist during shadow evaluation.

## Section C — AI usage log

**Tools:** Claude Code and ChatGPT. 

### 1. Understanding the requirements — Claude Code

- **What I asked the AI to help with:** explain what the challenge required.
- **What it gave me:** a requirements table and a 12-step list.
- **What did I keep, change, or reject — and why:** I asked for a simpler explanation because the initial answer was difficult to follow.

### 2. Reviewing the code-review note — Claude Code

- **What I asked the AI to help with:** review my draft note.
- **What it gave me:** feedback that type/schema validation alone would accept a plausible `4500`, plus feedback on equipment routing, failure-class separation, and line references.
- **What did I keep, change, or reject — and why:** I retained my structure, accepted separating output validation from equipment policy, and incorporated source-weight checking into the proposed booking gate. The tool assembled revised wording, and I shortened the title. Equipment behavior at 45,000 lb still requires an explicit business policy.

### 3. Reviewing and aligning the README — ChatGPT

- **What I asked the AI to help with:** Review my README against the submission requirements, assess the AI usage log, and align the fix and test with my updated code-review note.
- **What it gave me:** Feedback that matching “a number in the email” was too weak, equipment behavior at exactly 45,000 lb needed an explicit business policy, and weekly sampling should be distinguished from the fixed regression test.
- **What did I keep, change, or reject — and why:** I kept the single booking-gate approach and asked ChatGPT to preserve alignment with my updated note. The revised draft uses numeric weight comparison instead of substring matching, states the equipment policy assumed by the test, and separates regression testing from weekly sampling. These changes make the proposal more precise and testable.
