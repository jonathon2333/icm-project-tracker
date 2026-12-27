# Recovery and checkpoints

1. Record exact live source and current verified head/revision without changing the canonical tracker.
2. `python -m tracker verify DB [--expected-head SHA256 --expected-revision N]` replays the ordered hash-chain and compares the full projected state. For a rollback-resistant check, pass a separately protected trusted head/revision; a self-contained hash chain alone cannot detect coherent deletion and rewrite.
3. `python -m tracker backup DB NEW_CHECKPOINT` creates a consistent online SQLite backup into a new path and independently replays the copy. Its JSON manifest records file SHA-256, event head, revision, project count, and explicitly labels copy-not-restored. Store snapshot and manifest under controlled permissions. If either is missing, hold.
4. `python -m tracker restore CHECKPOINT NEW_ISOLATED_DB` checks snapshot hash, copies without overwriting, replays the copy and compares exact head/revision/project count. Reopen `show` on the recovered DB with the independently trusted expected head/revision and compare actual content with the captured register. Record restored-and-checked, not active.
5. Obtain explicit human approval before pointing any real workflow at a recovered or changed active record. This CLI never does that.

The regression suite simulates process death inside an uncommitted transaction and checks a separate older snapshot restore while the original advances. These are local tests, not proof of remote service recovery. Do not call a stored copy restored until an actual separate restore and readback passes. Do not delete earlier checkpoints or replace a valid tracker to test recovery.
