# Source evidence and cold-resume review (candidate)

Use when a claim, handoff, or decision depends on a particular document, export, release, page or version. This companion is a review aid, not a change to the installed skill or tracker runtime, an approval, or a compliance finding.

**Skill.** Before relying on a claim, identify the required source type, provider ID, version/status and claim scope. Open the primary source if possible. Check the actual page count and extract or read the claim-bearing page(s); distinguish an agenda from an agenda packet, draft from adoption, and source metadata from claim-bearing evidence. Record conflicts, do not choose a convenient mirror or infer a result from a failed fetch.

**Context.** Pin the exact source locator, identity, current-authority verification, timestamp and scope, plus the relevant page numbers. Missing or contradictory evidence holds the dependent claim only. The operator must verify these observations; a Boolean or checksum cannot establish factual truth.

**Memory.** Preserve prior dated receipts in the one authoritative tracker. Record next owner, action, blocker, and an archive pointer without copying sensitive originals into this repository. A linked archive is not a separate tracker.

**Durability.** Save source bytes in the approved private archive, reopen the exact archive and compare size and SHA-256 with the source, then test a fresh-context handoff. Distinguish an observed retrieval of identical bytes, a restored working artifact, and live verification. Do not call a retrieval test a restore of a production service. A missing, stale, wrong-kind or mismatched source remains HOLD. Even EVIDENCE_READY_FOR_REVIEW is not release or action authority.

## Offline review test

From the directory containing the two companion Python files, run `python -m unittest -v test_source_receipt_gate`. The intentionally weak metadata-only comparator accepts a locator and archive pointer even if the wrong artifact was saved; it is not the old released tracker implementation. The candidate distinguishes 17 fictional inputs, including wrong source kind/ID, out-of-range pages, plan vs outcome, unresolved contradiction, archive checksum, missing reviewer facts, and valid last-page cases. Test inputs use reserved example domains and synthetic data. No parsing, source authentication, external requests, private data, or automatic publication. The operator records the actual proof manually.
