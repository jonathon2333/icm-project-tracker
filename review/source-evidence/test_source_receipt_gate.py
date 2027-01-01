import unittest
import json
from source_receipt_gate import evaluate, weak_metadata_only_baseline

BASE = dict(
    owner="reviewer-A", source_locator="https://example.invalid/source/packet-002",
    expected_kind="packet", observed_kind="packet",
    expected_provider_id="document-002", observed_provider_id="document-002",
    expected_claim_scope="proposal", observed_scope="proposal",
    observed_at="2027-01-01T00:00:00+00:00",
    current_authority_verified=True, claim_bearing_text_checked=True,
    archive_locator="https://example.invalid/archive/object-002",
    archive_reopened=True, prior_receipt_preserved=True, contradiction_open=False,
    page_count=20, claim_pages=[19], source_sha256="a"*64, archive_sha256="a"*64,
    source_bytes=5000, archive_bytes=5000, next_owner="reviewer-B", next_action="Review the cited page.")
CASES = [
    ("short_agenda_wrong_kind_id", dict(observed_kind="agenda",observed_provider_id="document-001",page_count=3), "HOLD"),
    ("page_beyond_document",dict(page_count=3),"HOLD"),
    ("other_provider_id",dict(observed_provider_id="document-999"),"HOLD"),
    ("proposal_used_as_outcome",dict(expected_claim_scope="outcome"),"HOLD"),
    ("mirror_authority_unverified",dict(current_authority_verified=False),"HOLD"),
    ("text_not_reviewed",dict(claim_bearing_text_checked=False),"HOLD"),
    ("archive_not_reopened",dict(archive_reopened=False),"HOLD"),
    ("hash_mismatch",dict(archive_sha256="b"*64),"HOLD"),
    ("size_mismatch",dict(archive_bytes=4999),"HOLD"),
    ("unresolved_conflict",dict(contradiction_open=True),"HOLD"),
    ("missing_time_zone",dict(observed_at="2027-01-01T00:00:00"),"HOLD"),
    ("no_next_owner",dict(next_owner=""),"HOLD"),
    ("prior_receipt_not_preserved",dict(prior_receipt_preserved=False),"HOLD"),
    ("truthy_false",dict(archive_reopened="true"),"HOLD"),
    ("invalid_boolean_page",dict(claim_pages=[True]),"HOLD"),
    ("verified_packet",dict(),"EVIDENCE_READY_FOR_REVIEW"),
    ("last_page_valid",dict(claim_pages=[19,20]),"EVIDENCE_READY_FOR_REVIEW"),
]
class Gate(unittest.TestCase):
    def test_decisions(self):
        for name, change, wanted in CASES:
            with self.subTest(name=name):
                self.assertEqual(evaluate(BASE|change)["decision"],wanted)
    def test_comparator(self):
        misses = sum(weak_metadata_only_baseline(BASE|change) != wanted for _, change,wanted in CASES)
        self.assertEqual(misses,15)
    def test_cold_resume(self):
        cold = json.loads(json.dumps(BASE))
        self.assertEqual(evaluate(cold),evaluate(BASE))
        self.assertEqual(cold["next_owner"],"reviewer-B")
        self.assertEqual(evaluate(cold|{"archive_reopened":False})["decision"],"HOLD")
if __name__=="__main__":
    unittest.main()
