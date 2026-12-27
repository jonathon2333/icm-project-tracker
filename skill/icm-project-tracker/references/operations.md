# Supported commands and schema

Operate on an isolated local database, or on a specifically authorized private copy. Use `python -m tracker show DB` to retrieve current global revision and hash. Both show and desk perform full replay and projection comparison in a single read-only SQLite transaction. A mismatch returns HOLD (exit 2, no JSON). Do not interpret failure as no decisions or projects. Pass `--expected-head SHA256` and/or `--expected-revision N` to either when comparing with a separately trusted checkpoint; refresh the trusted checkpoint only from independently reviewed evidence. A verified view is one consistent snapshot, which may be older than a concurrently committed update. Supply one JSON request to `python -m tracker apply DB REQUEST.json`.

```json
{
  "event_id": "evt-001",
  "project_id": "fictional-project",
  "expected_rev": 0,
  "action": "register",
  "payload": {
    "owner": "Example operator",
    "source": "https://example.invalid/project",
    "next_action": "Inspect the authorized source"
  }
}
```

Optional `at` field is ISO-8601 with timezone; default current UTC. New records are planned. Event IDs are globally unique. The same ID and exact request are idempotent; reuse with different action/project/payload/expected revision is refused. Statuses are planned, in_progress, hold, verified, complete, parked.

| Action | Exact required/supported payload | Meaning |
|---|---|---|
| register | owner, source, next_action | new planned row |
| update | one or more of owner, source, status, next_action, blocker | metadata only; verified/complete require observe |
| observe | evidence, optional status, next_action, blocker | actual reviewed evidence; older or future observations rejected |
| candidate | ref, tests | test-qualified proposed version, no activation |
| approve | sha256, reviewer, receipt, human_confirmed: true | binds exact candidate and supplied human approval receipt |
| reject | sha256, reviewer, receipt, reason | records candidate discarded; active unchanged |
| promote | sha256, release_evidence | records actual approved release receipt, not a deploy command |
| decision_open | id, question, owner | distinct pending decision |
| decision_close | id, resolution, receipt | close exactly once with explicit decision receipt |
| handoff | to, next_action, due_at | one pending handoff per project |
| handoff_receipt | receipt | actual post-assignment observed receipt |

A version reference has `version`, `sha256` (64 lowercase hex), `source`. Evidence has `kind` (planned, observed, release, restore), `source`, `sha256`, `result`, `checked_at` (timezone-aware ISO). The observed and release transitions reject planned evidence. Supplied source/digest/receipt must be validated independently before entry. Each commit recomputes hash-chained event and projection atomically. No version can become active without exact candidate approval and separate release receipt.

The desk lists all active decisions, pending or approved-but-not-recorded candidate states, overdue pending handoffs, blockers and stale verification. Results are derived, never a second write target. Override `--as-of` to inspect a historical threshold against **current** recorded state, not to reconstruct historical state. `--stale-days` default 7; statuses remain unchanged. Terminal projects skip stale evidence but carry open decisions.
