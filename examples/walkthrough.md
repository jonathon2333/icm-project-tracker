# Fictional clean-room walkthrough

No real projects or external accounts. Run from the repository root in a shell with Python 3.10+.

```sh
d=$(mktemp -d)
python -m tracker init "$d/current.sqlite"
python -m tracker apply "$d/current.sqlite" examples/register.json
python -m tracker apply "$d/current.sqlite" examples/register.json # exact retry: duplicate true
python -m tracker show "$d/current.sqlite" # revision 1, planned
python -m tracker desk "$d/current.sqlite" --as-of 2026-01-10T00:00:00+00:00 # no verified evidence
python -m tracker backup "$d/current.sqlite" "$d/checkpoint.sqlite"
python -m tracker restore "$d/checkpoint.sqlite" "$d/restored.sqlite"
python -m tracker verify "$d/restored.sqlite" # revision 1, matching head
python -m unittest discover -s tests -v
```

Expected: no second project on retry; desk includes missing/stale evidence; backup explicitly copy-not-restored; restored database has exact head and revision and remains isolated. The tests exercise approved v1/v2 with exact fake digest/approval receipts, unapproved candidate refusal, conflicting writes and process crash. They are fixture records, not actual approval or external evidence.
