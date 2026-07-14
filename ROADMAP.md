# Roadmap

Built in phases. Each phase runs standalone, is tagged in git, and ends with
something you can actually demonstrate — not a half-wired layer waiting on the
next commit to mean anything.

Dependencies are added per phase too. Phase 1 pulls in FastMCP, httpx and
pydantic-settings and nothing else, so it runs with zero infrastructure.

---

### Phase 0 — Skeleton `(done)`
Packaging, ruff, pytest, CI. Green build from the first commit.

### Phase 1 — Walking skeleton `(done)`
FastMCP server exposing one tool, `get_diff`, against the real GitHub API.
No auth, no AWS, no LLM.

**Demonstrates:** the MCP transport, handshake and tool schema work before
anything else is layered on top.

### Phase 2 — Job plane, no LLM `(next)`
S3 for raw diffs, DynamoDB for job state, SQS, and a worker that immediately
marks jobs `DONE` with a stub result. LocalStack for all of it.

**Demonstrates:** `submit_summary_job` returns a `job_id` in under 100ms and
polling flips `PENDING → DONE`. This phase carries the entire design — it
proves the async pattern in isolation, with no LLM cost or latency muddying
the picture.

### Phase 3 — The LLM plane
Token-aware diff chunker (splits on file/hunk boundaries, never mid-hunk) and
an async Anthropic client. The worker now really summarizes. Adds
`submit_review_job` with rulesets.

### Phase 4 — Resilience
Circuit breakers on both external clients, retry with exponential backoff and
jitter on 429s, SQS DLQ with redrive, and idempotent job claiming via a
DynamoDB conditional update (`PENDING → RUNNING`).

**Demonstrates — by deliberately breaking things:** point the LLM client at a
stub that 500s and watch the breaker open; kill a worker mid-job and confirm
redelivery doesn't double-charge; force three failures and watch the DLQ fill.

### Phase 5 — Auth and limits
JWT verification against a cached JWKS. An atomic Redis Lua script enforcing
*both* requests/minute and an hourly token-spend budget per principal — rate
limiting requests without limiting spend is how you get a surprise bill. Plus a
payload guard that rejects oversized diffs before they cost anything.

**Demonstrates:** two API tasks running concurrently, with no over-admission —
which is the exact race the Lua script exists to prevent.

### Phase 6 — Observability
Correlation IDs propagated API → SQS → worker. Custom CloudWatch metrics: queue
depth, breaker state, tokens spent. X-Ray traces.

**Demonstrates:** tracing a single `job_id` across both services.

### Phase 7 — Infrastructure and deploy
Terraform: two ECS services, ALB, WAF, multi-AZ ElastiCache, SQS + DLQ,
DynamoDB, S3 with KMS. Autoscaling — API on CPU and in-flight requests, workers
on messages-per-task. GitHub Actions OIDC → ECR → ECS, no long-lived keys.

**Demonstrates:** flood 200 jobs, watch the worker count scale out while API
p99 stays flat. That graph is the answer to "is it actually scalable" — evidence
rather than assertion.

---

## Deliberate non-goals

- **Not a hosted service.** This is a reference implementation.
- **No result caching until it's earned.** An obvious win is caching on
  `(repo, base, head, ruleset)` so identical diffs aren't re-summarized and
  re-billed. It's not in the phase plan yet because the interesting version of
  that problem only shows up once real usage patterns exist.
- **SQS Standard, not FIFO.** That means at-least-once delivery, not
  exactly-once. The conditional-update claim in Phase 4 is what makes this safe
  — the queue does not do it for you.
