# Start here: ICM Project Tracker, version 0.1.1

This is a **local reference implementation** for one durable project register, with derived status and a decision desk. It is not a deployment or a replacement for any live tracker. It includes invented fixture records only. It never connects to, reads from, or changes remote services.

1. Read `skill/icm-project-tracker/SKILL.md`. Use the [schema and command reference](skill/icm-project-tracker/references/operations.md) for the specific update/recovery action.
2. Try the [fictional walkthrough](examples/walkthrough.md) in a new local directory.
3. Reproduce the tests: `python -m unittest discover -s tests -v` from the repository root. Stdlib only; Python 3.10+.
4. The `show` and `desk` commands now require same-snapshot replay verification. On HOLD, preserve the prior reviewed result, investigate the exact discrepancy and do not treat an empty or failed output as an empty register. Provide independent trusted head/revision for rollback checks.
5. Read the [test receipt](evidence/test-results.txt) and [limits](README.md#limits-and-trust). A passing local implementation is an upgrade candidate, not live activation.
6. Keep real tracker data private. Back up an actual selected tracker only with authority and use a separately checked restore, not a replacement. Human approval is required before promotion of any new active skill or tracker version.
