# Changelog

## 0.1.1 — 2026-12-27 (private candidate; not installed)

- Prevent false complete decision lists when the local materialized register is corrupted: show/desk require same-snapshot replay and projection equality.
- Add optional trusted head/revision to both view commands; coherent rollback otherwise remains undetectable.
- Preserve output and SQLite schema, event transitions, existing approvals and backup format.
- 10 added regression cases; 48 existing tests retained; verified baseline database readback and restore compatibility.
- Full replay costs more read work; no remote, production or distributed guarantees.

## 0.1.0 — initial generic release (not installed)

- Added a dependency-free CLI, single SQLite register and ordered replay-checked event history.
- Added exact candidate digest, independent human approval and separately recorded release evidence gates.
- Added derived decision/overdue/stale/blocker desk and explicit handoff receipts.
- Added exclusive, consistent backup, separate test restore and trusted external head verification.
- Added fictional walkthrough, automated regression cases and MIT license for this generic package.
- No live tracker integration, external access, real project data or deployed version. Human acceptance pending.
