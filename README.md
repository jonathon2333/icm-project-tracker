# ICM project tracker

**Connection requirements:** [Connected components, setup and verification](docs/CONNECTIONS.md).

**Version 0.1.1 • MIT-licensed generic reference • no remote side effects**

A reusable project tracking pattern for durable handoffs. One authoritative register, one append-only event interface, and derived views instead of duplicate trackers or status guessed from scheduled work.

Start with [START-HERE.md](START-HERE.md). This package uses fictional examples, not operational data. The implementation is a local SQLite/Python reference; all commands require an explicit local database path.

## Four layers

| Layer | Responsibility |
|---|---|
| Skill | [Operating instructions](skill/icm-project-tracker/SKILL.md) and deterministic CLI; the assistant does not declare real work done without independent evidence. |
| Context | A project ID with owner, exact source, current approved version, evidence, status, blocker, next action, pending candidate and human approval. |
| Memory | Ordered hash-chained events, stable event and decision IDs, explicit closure receipts, and a replay-checked current projection. |
| Durability | Atomic transactions, optimistic concurrency, resumable handoffs, scoped stale/overdue detection, independently verified backup and new-file restore, optional trusted external head/revision against rollback. |

## Quick start

```sh
python -m tracker init /tmp/example-tracker.sqlite
python -m tracker apply /tmp/example-tracker.sqlite examples/register.json
python -m tracker show /tmp/example-tracker.sqlite
python -m tracker desk /tmp/example-tracker.sqlite --as-of 2026-01-10T00:00:00+00:00
python -m tracker verify /tmp/example-tracker.sqlite
python -m unittest discover -s tests -v
```

A real update must use the *current* register revision returned by `show`. A repeated event ID with the identical request is idempotent; a conflicting event ID or stale revision holds. Never retry a stale change by silently replacing its expected revision; reopen and reconcile the exact current evidence.

Both `show` and `desk` now replay the ledger and compare the entire projection in the same SQLite read transaction before returning data. If either disagrees, the CLI returns exit 2 and HOLD with no partial JSON or false complete coverage. Optional `--expected-head SHA256 --expected-revision N` can be supplied to either against a separately trusted checkpoint; a coherent rollback is otherwise not detectable. Existing output schemas and database schema 1 are unchanged. Full replay adds read cost, and is not an external evidence check or protection against an administrator who can also rewrite the trusted head.

The desk is derived: it includes every still-open decision across all projects, missed pending handoffs, stale evidence for nonterminal work, blockers and candidate approval needs. It never treats a timestamp or a cursor limit as a verified outcome. A completed or parked project can still have an open decision; it is not silently discarded.

## Approval and recovery

A proposed version is a separate **candidate**, not an installed version. `candidate` binds the source/artifact digest and test evidence. `approve` records explicit human approval with the exact candidate hash, reviewer and receipt. `promote` separately records an already-observed approved release with a receipt; it does not deploy anything. A rejected or waiting candidate does not alter the active version.

Backup copies a consistent database and verifies replay, then writes its manifest. It is not a restored backup. Restore requires the exact snapshot digest, produces only a previously absent destination file, verifies its entire history and checks the manifest head/revision/project count. Save the verified head and manifest in a separately protected location. A restore does not activate the file.

## Limits and trust

- This is a **prototype**, not a hosted team system, production editor, scheduler or automated approval authority. No actual operational project, real source or API integration was tested. An independent private human walk is still required before adoption.
- Evidence records verify shape/timestamps/digest format and are hash-bound inside the ledger. The script does not fetch an external receipt, authenticate a reviewer, or prove the truth or ownership of an external source. Operators must independently reopen relevant evidence, confirm approval through the actual human-controlled channel and enter truthful receipts. A local caller can lie; never treat a JSON flag alone as authorization.
- SQLite transactions protect the local application write path. The new replay gate applies to read-side show and desk only; verify and reconcile before writes, not after trusting a corrupted projection. A SHA-256 chain catches replay inconsistencies but is **not a signature, ACL, adversarial immutable store, or distributed consensus**. An administrator able to rewrite the database and trusted head can forge history. Verify against an independently protected head/revision to detect coherent rollback; append-only is the supported CLI interface, not a filesystem privilege.
- The backup command uses SQLite's online backup API; it never overwrites. Interruption between copy and manifest leaves an incomplete checkpoint that cannot be restored through the supported command. Retain verified manifests and duplicate encrypted backups according to organizational requirements. Filesystem/power-loss, cross-machine and remote service recovery remain separate tests.
- No live records, credentials, client/project names or links are bundled. All sample references use the reserved `example.invalid` domain; they are placeholders and **not evidence of real action**. Never put real databases, receipts or confidential artifacts in a public repository.

## Version history

See [CHANGELOG.md](CHANGELOG.md). Tests and manifest accompany this version; see [evidence](evidence/test-results.txt). The generic implementation and documentation are covered by the [MIT License](LICENSE). No private project records are included or licensed. No active tracker change is authorized by reading this package.
