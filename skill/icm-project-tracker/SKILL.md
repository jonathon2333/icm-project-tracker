---
name: icm-project-tracker
description: Maintain an existing project register with exact evidence, owners, versions, open decisions, recoverable handoffs and human-gated version changes. Use for update, resume, evidence reconciliation, stale status, checkpoint, or recovery review; do not create a parallel live tracker.
---

# ICM project tracker

**Invariant:** one canonical register. Use the actual current project record first. Reopen its exact approved source and latest decision. Record a missing or inaccessible receipt as HOLD; do not rebuild from memory.

- **Context:** project ID, owner, source, approved and candidate version, evidence kind/source/hash/result/checked time, actual status, next action and blocker. Classify scheduled/planned vs observed vs released vs restored. A checksum or scheduled wake is not evidence of completed work.
- **Memory:** update only affected projects. A stable event ID protects exact retry; a stale revision requires reread and reconciliation, not automatic rebase. Preserve history and open decisions until an explicit resolution receipt exists. Do not drop older decisions merely because activity changed.
- **Durability:** use verified event replay, stable handoff owner/due time, and reopened artifact evidence. A handoff is not complete until a receipt appropriate to the outcome is available. A backup is not a restore. Restore only into an isolated path and compare head, revision, counts and actual content.
- **Approval:** prepare candidate with exact digest and tests; retain current active version. Obtain human approval of that exact candidate and scope before promotion/deployment; separately verify the actual release and record a receipt. The local flags do not authorize external action; verify the human's approval directly. Do not modify remote systems or imply a change from a prototype.
- **Decision desk:** derive unresolved items from source records. Local show/desk must replay and compare the same snapshot before claiming coverage. On HOLD retain the last independently checked view; do not replace it with zero items. Use independently protected expected head/revision for exact recovery and coherent rollback checks. Carry forward pending decisions, stale evidence, blockers and overdue handoffs. Never replace a fact with a guess or treat a partial read as complete.

When using the bundled local reference implementation, consult [operations](references/operations.md) for the accepted commands and evidence model; use the [recovery protocol](references/recovery.md) for verify/backup/restore. For a live tracker, use its supported tools and actual approval boundaries instead.
