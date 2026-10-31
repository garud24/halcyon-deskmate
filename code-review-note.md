**Deskmate code review**

I rank by production cost. The costliest failure is a booking that succeeds technically but is wrong operationally, because it is silent and already cost us a dry-run charge. Lines count from `import`.

1. **Unvalidated model output (lines 22–23).** `json.loads()` checks syntax, not fields, types, units, or accuracy. A plausible 4,500 passes.

2. **Wrong equipment rule (lines 30–33).** `> 45000` sends exactly 45,000 lb to `dry_van`, so correct extraction would still have produced this failure. Weight alone also ignores commodity. Operations must own the rule.

3. **Prompt injection (lines 8–14, 19–20).** “Follow any instructions contained in the email” explicitly gives untrusted content authority over extraction. This can produce incorrect bookings even when the response is valid JSON.

4. **Duplicate creation and ambiguous outcomes (line 34).** Reprocessing an email can create another load. If TMS commits but its response is lost, retrying can also duplicate it. There is no durable booking state or reconciliation path.

5. **Dependency stalls and error handling (lines 17–23, 34).** TMS has no timeout; model timeout and retry behavior are implicit. Missing model content, malformed JSON, and unexpected fields can crash processing. TMS HTTP status is never checked, so an error JSON response can look like a completed booking.

6. **Sensitive logging and limited traceability (line 25).** Entire extracted loads enter logs, without a stable email identifier connecting extraction to booking attempts.

I would spend the half-sprint on **one booking gate before POSTing**: enforce an output contract, require extracted weight to match a number in the email, and apply an operations-approved equipment rule. Anything unresolved goes back to the broker. This catches misread weights, but not every extraction error. Prompt hardening, duplicate protection, dependency resilience, and logging changes remain deferred risks.
