# Deskmate: Diagnosis and Three-Week Recovery Plan

## Diagnosis, ranked by likely contribution

**Leading hypothesis:** larger tool responses and longer runs amplify each other because every model call receives the accumulated conversation. This strongly explains the direction of cost growth; its contribution to quality decline is less certain. The ranking is provisional, not a measured attribution.

1. **Accumulated tool content:** retrieval expanded from top-3 to top-10; history added 50 raw loads. `messages.append(...json.dumps(result))` preserves these results for subsequent calls. Input tokens rose about 4.1×. Neither change’s individual contribution can be isolated from the two endpoints.
2. **Longer runs:** tool calls rose about 2.4× and cap hits from 0.4% to 9.6%. Repeated model calls process growing history. Tool calls are not model calls, so ratios of these medians cannot decompose token growth.
3. **Context relevance and task difficulty:** irrelevant/stale evidence could reduce quote quality, but workload changes could also explain more calls. Broker acceptance fell 23 points while extraction accuracy fell three; those are different tasks and measures.
4. **Dependency pressure:** 46% more traffic may increase queueing. Serial tool execution and slow dependencies may contribute to 74-second p95 latency; the pricing service’s 400 ms p50 cannot explain its tail.

Cap hits imply roughly 394 emails weekly, versus 11 initially; escalations imply 607 versus 115. Their relationship needs checking. Dry-run charges rose to $9,400/month, exceeding approximately $2,600 monthly processing spend at current volume (52/12 weeks/month). Their cause is unknown and must be investigated separately from token cost.

## Week 1: Establish evidence and reduce unnecessary context

**Days 1–2:** inspect existing usage records, transcripts, broker edits, weekly metrics, and last month’s dry-run records. Document unavailable evidence; do not wait for new instrumentation. Assemble 40 diagnostic emails with frozen tool snapshots, repeated runs, and stubbed draft creation. Labels and brief broker validation require scheduled business time, not another engineer.

**Days 3–4:** compare current behavior, top-3 only, bounded history only, and both. Keep model/settings and source snapshots fixed. Locally slice pricing results without changing the service or response contract. Select at most five relevant recent historical loads using explicit lane/recency rules; preserve essential qualifiers, source IDs, dates, and omitted counts. This loses older/full-history detail. Top-3 loses guidance ranked fourth through tenth, including possible rare-lane exceptions; test top-5 if this harms required quality.

**Day 5:** prepare a reversible setting change and start a small rollout only if paired quality and cost evidence supports it. Use existing metrics; otherwise keep the candidate offline. No new production instrumentation is assumed available yet.

## Week 2: Bound work and finish the regression gate

Implement these changes in this order:

- **Result adapters:** enforce per-tool token budgets by removing whole optional records. Preserve mandatory qualifiers; return an explicit incomplete result if essential evidence cannot fit. Never truncate serialized JSON arbitrarily.
- **Execution limits:** test six model rounds, eight executed tool calls, and a 20-second deadline. Recompute remaining time before each call; propagate it through model/tool wrappers to underlying clients and explicitly control retries. Check elapsed time afterward. Unsupported cancellation makes the deadline soft; late or ambiguous side effects must not be treated as cancelled.
- **Tool validation:** preserve the no-tool-call branch; validate final draft structure. Check tool names and object-shaped arguments against schemas before execution. Count actual rounds and tool invocations consistently.
- **Draft creation:** mark creation attempted before invoking it. Store a returned draft identifier. An ambiguous failure returns `incomplete(outcome_unknown)` and prohibits another creation attempt within that run. This is not cross-run deduplication.
- **Repeated reads, if time remains:** canonicalize validated arguments for cache keys. Cache pricing/history only within the run, returning references to earlier evidence on repeats. Do not cache carrier capacity initially because freshness matters.

Finish the 120-case paired evaluation specified in the README. Incomplete runs return a reason to the broker, assuming caller changes are possible. Propose at most 3% incomplete attempts; measure broker handling time as well. If late, defer read caching before essential validation and outcome handling. Prepare instrumentation for the earliest permitted deployment after two weeks.

## Week 3: Roll out and decide

Deploy per-call timing, usage, response-size, and exit-reason instrumentation when permitted. Expand the candidate only while quality, cost, and broker-workload gates hold. Validate shared production behavior, not just local timings. If incident evidence demands a new pre-draft weight check, replace optional caching/tuning work with it rather than adding scope.

The fixed target requires more than 66% reduction from $0.147 to below $0.05: $602.70 to below $205 weekly at 4,100 emails. Replay must sum actual input/output usage and other processing charges across complete and incomplete attempts. Aggregate medians cannot prove a savings path. If quality-preserving changes miss the target, report the measured gap and propose narrower supported workflows, explicitly accounting for broker labor. Defer parallel tools, automatic side-effect retries, broad prompt hardening, and orchestration replacement.
