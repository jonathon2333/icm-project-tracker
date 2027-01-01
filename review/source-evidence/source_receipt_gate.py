"""Offline decision aid; does not fetch documents, evaluate facts, or authorize actions."""
from datetime import datetime
import re

SHA = re.compile(r"^[0-9a-f]{64}$")

def nonblank(value):
    return isinstance(value, str) and bool(value.strip())

def valid_time(value):
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.tzinfo is not None and parsed.utcoffset() is not None
    except (TypeError, ValueError):
        return False

def evaluate(r):
    """Validate operator-entered evidence; HOLD does not imply the source is false."""
    reasons = []
    for field in ("owner", "source_locator", "expected_kind", "observed_kind",
                  "expected_provider_id", "observed_provider_id",
                  "expected_claim_scope", "observed_scope", "archive_locator",
                  "next_owner", "next_action"):
        if not nonblank(r.get(field)):
            reasons.append(f"missing:{field}")
    for a, b in (("expected_kind", "observed_kind"),
                 ("expected_provider_id", "observed_provider_id"),
                 ("expected_claim_scope", "observed_scope")):
        if r.get(a) != r.get(b):
            reasons.append(f"mismatch:{a}")
    if not valid_time(r.get("observed_at")):
        reasons.append("missing:timestamp")
    for field in ("current_authority_verified", "claim_bearing_text_checked",
                  "archive_reopened", "prior_receipt_preserved"):
        if r.get(field) is not True:
            reasons.append(f"unverified:{field}")
    if r.get("contradiction_open") is not False:
        reasons.append("unresolved:contradiction")
    count, pages = r.get("page_count"), r.get("claim_pages")
    if (type(count) is not int or count < 1 or not isinstance(pages, list)
            or not pages or any(type(p) is not int or p < 1 or p > count for p in pages)):
        reasons.append("invalid:claim_pages")
    sha = r.get("source_sha256")
    if not isinstance(sha, str) or not SHA.fullmatch(sha) or sha != r.get("archive_sha256"):
        reasons.append("unverified:archive_hash")
    size = r.get("source_bytes")
    if type(size) is not int or size < 1 or size != r.get("archive_bytes"):
        reasons.append("unverified:archive_size")
    return {"decision": "HOLD" if reasons else "EVIDENCE_READY_FOR_REVIEW", "reasons": reasons}

def weak_metadata_only_baseline(r):
    """A deliberately weak illustrative comparator, not any released implementation."""
    return "EVIDENCE_READY_FOR_REVIEW" if nonblank(r.get("source_locator")) and nonblank(r.get("archive_locator")) else "HOLD"
