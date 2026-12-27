"""Transactional, replayable project tracker. Python stdlib only; never contacts sources."""
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path
import os
import tempfile

VERSION = 1
GENESIS = "0" * 64
HEX = re.compile(r"^[0-9a-f]{64}$")
ID = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$")
STATES = {"planned", "in_progress", "hold", "verified", "complete", "parked"}
EVIDENCE_KINDS = {"planned", "observed", "release", "restore"}
REQUIRED = {"owner", "source", "status", "next_action", "blocker", "last_verified", "active", "candidate", "decisions", "handoff"}
class TrackerError(ValueError):
    pass

def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
def sha(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()
def file_hash(path):
    with open(path, "rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
        return h.hexdigest()
def stamp(value):
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError, TypeError):
        raise TrackerError("timestamp must be timezone-aware ISO-8601")
    if not dt.tzinfo or dt.utcoffset() is None:
        raise TrackerError("timestamp requires timezone")
    return dt.astimezone(timezone.utc)
def now():
    return datetime.now(timezone.utc).isoformat()
def nonblank(v, label):
    if not isinstance(v, str) or not v.strip():
        raise TrackerError(f"{label} required")
def ident(v, label):
    if not isinstance(v, str) or not ID.fullmatch(v):
        raise TrackerError(f"invalid {label}")
def digest(v, label):
    if not isinstance(v, str) or not HEX.fullmatch(v):
        raise TrackerError(f"{label} must be SHA-256")
def version_ref(v, label):
    if not isinstance(v, dict) or set(v) != {"version", "sha256", "source"}:
        raise TrackerError(f"{label} requires version, sha256, source")
    nonblank(v["version"], label + " version")
    digest(v["sha256"], label + " hash")
    nonblank(v["source"], label + " source")
def evidence(v, kinds=None):
    if not isinstance(v, dict) or set(v) != {"kind", "source", "sha256", "result", "checked_at"}:
        raise TrackerError("evidence requires kind, source, sha256, result, checked_at")
    if v["kind"] not in EVIDENCE_KINDS or (kinds and v["kind"] not in kinds):
        raise TrackerError("wrong evidence kind")
    digest(v["sha256"], "evidence hash")
    nonblank(v["source"], "evidence source")
    nonblank(v["result"], "observed result")
    stamp(v["checked_at"])
def initial():
    return {"owner": "", "source": "", "status": "planned", "next_action": "", "blocker": None,
            "last_verified": None, "active": None, "candidate": None, "decisions": {}, "handoff": None}
def copy(obj):
    return json.loads(canonical(obj))
def check_state(s):
    if set(s) != REQUIRED:
        raise TrackerError("invalid state keys")
    nonblank(s["owner"], "owner")
    nonblank(s["source"], "source")
    nonblank(s["next_action"], "next action")
    if s["status"] not in STATES:
        raise TrackerError("invalid status")
    if s["blocker"] is not None:
        nonblank(s["blocker"], "blocker")
    if s["status"] == "hold" and not s["blocker"]:
        raise TrackerError("hold needs blocker")
    if s["last_verified"] is not None:
        evidence(s["last_verified"], {"observed", "release", "restore"})
    if s["status"] in {"verified", "complete"} and not s["last_verified"]:
        raise TrackerError("verified/complete requires observed evidence")
    if s["active"] is not None:
        version_ref(s["active"], "active")
    if s["candidate"] is not None:
        c = s["candidate"]
        version_ref(c["ref"], "candidate")
        if s["active"] is not None and c["ref"]["sha256"] == s["active"]["sha256"]:
            raise TrackerError("candidate must differ from active")
        evidence(c["tests"], {"observed"})
        if c["approval"] is not None:
            a = c["approval"]
            nonblank(a.get("reviewer"), "human reviewer")
            nonblank(a.get("receipt"), "approval receipt")
            stamp(a.get("at"))
            if a.get("sha256") != c["ref"]["sha256"]:
                raise TrackerError("approval hash mismatch")
    for k, d in s["decisions"].items():
        ident(k, "decision id")
        nonblank(d["question"], "decision question")
        nonblank(d["owner"], "decision owner")
        stamp(d["opened_at"])
        if d["closed"] is not None:
            nonblank(d["closed"]["resolution"], "decision resolution")
            nonblank(d["closed"]["receipt"], "decision resolution receipt")
            stamp(d["closed"]["at"])
    if s["handoff"] is not None:
        h = s["handoff"]
        nonblank(h["to"], "handoff owner")
        nonblank(h["next_action"], "handoff next action")
        stamp(h["due_at"])
        stamp(h["issued_at"])
        if h["receipt"] is not None:
            evidence(h["receipt"], {"observed", "release", "restore"})
    return s

def transition(prior, action, payload, at):
    """Only route to an allowed state transition, including explicit approval."""
    if not isinstance(payload, dict):
        raise TrackerError("payload must be object")
    stamp(at)
    s = copy(prior) if prior is not None else initial()
    if action == "register":
        if prior is not None:
            raise TrackerError("duplicate project")
        if set(payload) != {"owner", "source", "next_action"}:
            raise TrackerError("register fields owner, source, next_action only")
        s.update(payload)
    elif prior is None:
        raise TrackerError("project not registered")
    elif action == "update":
        allowed = {"owner", "source", "status", "next_action", "blocker"}
        if not payload or not set(payload) <= allowed:
            raise TrackerError("metadata update cannot mutate approval or evidence")
        if payload.get("status") in {"verified", "complete"}:
            raise TrackerError("use observe for verified status")
        if s["handoff"] and s["handoff"]["receipt"] is None and ("owner" in payload or "source" in payload):
            raise TrackerError("resolve pending handoff before changing owner/source")
        if "source" in payload and payload["source"] != s["source"] and payload.get("status") not in {"planned", "in_progress", "hold", "parked"}:
            raise TrackerError("source change must explicitly leave verified/complete status")
        s.update(payload)
    elif action == "observe":
        if set(payload) - {"evidence", "status", "next_action", "blocker"} or "evidence" not in payload:
            raise TrackerError("invalid observation fields")
        evidence(payload["evidence"], {"observed", "release", "restore"})
        if stamp(payload["evidence"]["checked_at"]) > stamp(at):
            raise TrackerError("observation time in future")
        if s["last_verified"] and stamp(payload["evidence"]["checked_at"]) < stamp(s["last_verified"]["checked_at"]):
            raise TrackerError("older evidence cannot supersede verified result")
        s["last_verified"] = payload["evidence"]
        s.update({k:v for k,v in payload.items() if k != "evidence"})
    elif action == "candidate":
        if set(payload) != {"ref", "tests"}:
            raise TrackerError("candidate needs ref and tests")
        if s["candidate"] is not None:
            raise TrackerError("existing candidate unresolved")
        version_ref(payload["ref"], "candidate")
        evidence(payload["tests"], {"observed"})
        if stamp(payload["tests"]["checked_at"]) > stamp(at):
            raise TrackerError("candidate test time in future")
        s["candidate"] = {**payload, "approval": None}
    elif action == "approve":
        if set(payload) != {"sha256", "reviewer", "receipt", "human_confirmed"}:
            raise TrackerError("approval needs exact candidate, reviewer, receipt and explicit human confirmation")
        if payload["human_confirmed"] is not True:
            raise TrackerError("human approval required")
        c = s["candidate"]
        if c is None or c["ref"]["sha256"] != payload["sha256"] or c["approval"] is not None:
            raise TrackerError("approval must match unresolved candidate")
        c["approval"] = {k: payload[k] for k in ("sha256", "reviewer", "receipt")}
        c["approval"]["at"] = at
    elif action == "reject":
        if set(payload) != {"sha256", "reviewer", "receipt", "reason"}:
            raise TrackerError("rejection needs exact candidate, reviewer, receipt and reason")
        for k in ("reviewer", "receipt", "reason"):
            nonblank(payload[k], k)
        if s["candidate"] is None or s["candidate"]["ref"]["sha256"] != payload["sha256"]:
            raise TrackerError("candidate hash mismatch")
        s["candidate"] = None
    elif action == "promote":
        if set(payload) != {"sha256", "release_evidence"}:
            raise TrackerError("promotion needs exact approved candidate and release evidence")
        c = s["candidate"]
        if not c or not c["approval"] or c["ref"]["sha256"] != payload["sha256"]:
            raise TrackerError("approval of exact candidate required")
        evidence(payload["release_evidence"], {"release"})
        if stamp(payload["release_evidence"]["checked_at"]) < stamp(c["approval"]["at"]) or stamp(payload["release_evidence"]["checked_at"]) > stamp(at):
            raise TrackerError("release evidence must follow approval and precede record time")
        if s["last_verified"] and stamp(payload["release_evidence"]["checked_at"]) < stamp(s["last_verified"]["checked_at"]):
            raise TrackerError("older evidence cannot supersede verified result")
        s["active"] = c["ref"]
        s["candidate"] = None
        s["last_verified"] = payload["release_evidence"]
    elif action == "decision_open":
        if set(payload) != {"id", "question", "owner"}:
            raise TrackerError("decision needs id, question, owner")
        ident(payload["id"], "decision id")
        if payload["id"] in s["decisions"]:
            raise TrackerError("decision id already used")
        s["decisions"][payload["id"]] = {k:payload[k] for k in ("question", "owner")}
        s["decisions"][payload["id"]].update(opened_at=at, closed=None)
    elif action == "decision_close":
        if set(payload) != {"id", "resolution", "receipt"}:
            raise TrackerError("decision close needs resolution and receipt")
        d = s["decisions"].get(payload["id"])
        if d is None or d["closed"] is not None:
            raise TrackerError("open decision not found")
        d["closed"] = {"resolution": payload["resolution"], "receipt": payload["receipt"], "at": at}
    elif action == "handoff":
        if set(payload) != {"to", "next_action", "due_at"}:
            raise TrackerError("handoff needs owner, action and due_at")
        if s["handoff"] and s["handoff"]["receipt"] is None:
            raise TrackerError("pending handoff already exists")
        s["handoff"] = {**payload, "issued_at": at, "receipt": None}
    elif action == "handoff_receipt":
        if set(payload) != {"receipt"} or not s["handoff"] or s["handoff"]["receipt"] is not None:
            raise TrackerError("no pending handoff")
        evidence(payload["receipt"], {"observed", "release", "restore"})
        if stamp(payload["receipt"]["checked_at"]) > stamp(at):
            raise TrackerError("receipt time in future")
        if stamp(payload["receipt"]["checked_at"]) < stamp(s["handoff"]["issued_at"]):
            raise TrackerError("handoff receipt predates assignment")
        s["handoff"]["receipt"] = payload["receipt"]
    else:
        raise TrackerError("unknown action")
    return check_state(s)

SCHEMA = """
CREATE TABLE events (rev INTEGER PRIMARY KEY, event_id TEXT UNIQUE NOT NULL, at TEXT NOT NULL, project_id TEXT NOT NULL,
  action TEXT NOT NULL, request_json TEXT NOT NULL, prev_hash TEXT NOT NULL, event_hash TEXT NOT NULL UNIQUE, state_json TEXT NOT NULL);
CREATE TABLE projects (project_id TEXT PRIMARY KEY, rev INTEGER NOT NULL, state_json TEXT NOT NULL);
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO metadata VALUES ('schema_version','1');
"""

def connect(path, read_only=False):
    path = Path(path).resolve()
    if not path.is_file():
        raise TrackerError("database not found; initialize first")
    c = sqlite3.connect(path.as_uri()+"?mode=ro" if read_only else str(path), uri=read_only, timeout=5)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        ver = c.execute("SELECT value FROM metadata WHERE key='schema_version'").fetchone()
        if ver is None or int(ver[0]) != VERSION:
            raise TrackerError("unsupported schema")
    except Exception:
        c.close()
        raise
    return c

def init(path):
    p = Path(path)
    if p.exists():
        raise TrackerError("refusing overwrite")
    fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    with sqlite3.connect(p) as c:
        c.executescript(SCHEMA)

def head(c):
    row = c.execute("SELECT rev, event_hash FROM events ORDER BY rev DESC LIMIT 1").fetchone()
    return (row["rev"], row["event_hash"]) if row else (0, GENESIS)

def event_object(rev, event_id, at, project_id, action, request, prev_hash, state):
    return dict(rev=rev, event_id=event_id, at=at, project_id=project_id, action=action,
                request=request, prev_hash=prev_hash, state=state)

def apply(path, *, event_id, project_id, action, payload, expected_rev, at=None):
    ident(event_id, "event id")
    ident(project_id, "project id")
    at = at or now()
    stamp(at)
    if type(expected_rev) is not int or expected_rev < 0:
        raise TrackerError("expected_rev must be nonnegative integer")
    request = {"payload": payload, "expected_rev": expected_rev}
    with connect(path) as c:
        c.execute("BEGIN IMMEDIATE")
        old = c.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()
        if old:
            if old["project_id"] != project_id or old["action"] != action or old["request_json"] != canonical(request):
                raise TrackerError("event id collision")
            return {"rev": old["rev"], "event_hash": old["event_hash"], "duplicate": True}
        current, prev = head(c)
        if current != expected_rev:
            raise TrackerError(f"revision conflict: expected {expected_rev}, actual {current}")
        prev_at = c.execute("SELECT at FROM events ORDER BY rev DESC LIMIT 1").fetchone()
        if prev_at and stamp(at) < stamp(prev_at["at"]):
            raise TrackerError("event timestamp precedes current head")
        row = c.execute("SELECT state_json FROM projects WHERE project_id=?", (project_id,)).fetchone()
        state = transition(json.loads(row[0]) if row else None, action, payload, at)
        rev = current + 1
        ev = event_object(rev, event_id, at, project_id, action, request, prev, state)
        h = sha(ev)
        c.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?)",
                  (rev,event_id,at,project_id,action,canonical(request),prev,h,canonical(state)))
        c.execute("INSERT INTO projects VALUES (?,?,?) ON CONFLICT(project_id) DO UPDATE SET rev=excluded.rev,state_json=excluded.state_json",
                  (project_id,rev,canonical(state)))
        return {"rev":rev, "event_hash":h, "duplicate":False}

def _verify_connection(c, expected_head=None, expected_revision=None):
    """Replay and compare projection using the caller's single read snapshot."""
    if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise TrackerError("SQLite integrity check failed")
    states = {}
    prev = GENESIS
    last_at = None
    rev = 0
    for row in c.execute("SELECT * FROM events ORDER BY rev"):
        rev += 1
        if row["rev"] != rev or row["prev_hash"] != prev:
            raise TrackerError("event sequence or chain mismatch")
        if last_at is not None and stamp(row["at"]) < stamp(last_at):
            raise TrackerError("event ordering mismatch")
        last_at = row["at"]
        request = json.loads(row["request_json"])
        if request["expected_rev"] != rev - 1:
            raise TrackerError("event revision mismatch")
        pid = row["project_id"]
        ident(pid, "project id")
        ident(row["event_id"], "event id")
        state = transition(states[pid][1] if pid in states else None, row["action"], request["payload"], row["at"])
        ev = event_object(rev,row["event_id"],row["at"],pid,row["action"],request,prev,state)
        if canonical(state) != row["state_json"] or sha(ev) != row["event_hash"]:
            raise TrackerError("event hash or transition mismatch")
        prev = row["event_hash"]
        states[pid] = (rev,state)
    actual = {row["project_id"]:(row["rev"],json.loads(row["state_json"])) for row in c.execute("SELECT * FROM projects")}
    if states != actual:
        raise TrackerError("materialized state mismatch")
    if expected_head is not None:
        digest(expected_head, "trusted head")
        if prev != expected_head:
            raise TrackerError("trusted head mismatch")
    if expected_revision is not None:
        if type(expected_revision) is not int or rev != expected_revision:
            raise TrackerError("trusted revision mismatch")
    return {"verified":True,"revision":rev,"head_sha256":prev,"projects":len(states)}, states

def verify(path, expected_head=None, expected_revision=None):
    """Replays each transition and compares complete materialized state; no mutation."""
    with connect(path, True) as c:
        c.execute("BEGIN")
        receipt, _ = _verify_connection(c, expected_head, expected_revision)
        return receipt

def projects(path, expected_head=None, expected_revision=None):
    """Show only replay-verified rows from the same read snapshot."""
    with connect(path, True) as c:
        c.execute("BEGIN")
        receipt, states = _verify_connection(c, expected_head, expected_revision)
        rows = [{"id":pid,"revision":rev,**state} for pid,(rev,state) in sorted(states.items())]
        return {"revision":receipt["revision"],"head_sha256":receipt["head_sha256"],"projects":rows}

def decision_desk(path, at=None, stale_days=7, expected_head=None, expected_revision=None):
    t = stamp(at or now())
    if type(stale_days) is not int or stale_days < 1:
        raise TrackerError("stale_days must be positive integer")
    snap = projects(path, expected_head, expected_revision)
    results = []
    for p in snap["projects"]:
        for did, d in p["decisions"].items():
            if d["closed"] is None:
                results.append({"key":f"{p['id']}:decision:{did}","kind":"decision","owner":d["owner"],"next_action":d["question"],"since":d["opened_at"]})
        if p["candidate"] and p["candidate"]["approval"] is None:
            results.append({"key":f"{p['id']}:candidate","kind":"approval","owner":"human reviewer","next_action":"Review exact candidate "+p["candidate"]["ref"]["sha256"],"since":p["candidate"]["tests"]["checked_at"]})
        elif p["candidate"] and p["candidate"]["approval"] is not None:
            results.append({"key":f"{p['id']}:candidate","kind":"approved_candidate","owner":p["owner"],"next_action":"Verify authorized release and record receipt for exact candidate "+p["candidate"]["ref"]["sha256"],"since":p["candidate"]["approval"]["at"]})
        if p["handoff"] and not p["handoff"]["receipt"] and stamp(p["handoff"]["due_at"]) <= t:
            results.append({"key":f"{p['id']}:handoff","kind":"missed_handoff","owner":p["handoff"]["to"],"next_action":p["handoff"]["next_action"],"since":p["handoff"]["due_at"]})
        if p["status"] not in {"complete","parked"} and (not p["last_verified"] or stamp(p["last_verified"]["checked_at"]) < t-timedelta(days=stale_days)):
            results.append({"key":f"{p['id']}:stale","kind":"stale_evidence","owner":p["owner"],"next_action":"Verify evidence before resuming: "+p["next_action"],"since":p["last_verified"]["checked_at"] if p["last_verified"] else None})
        if p["status"] == "hold":
            results.append({"key":f"{p['id']}:blocker","kind":"blocked","owner":p["owner"],"next_action":p["blocker"],"since":None})
    return {"as_of":t.isoformat(),"revision":snap["revision"],"coverage":{"projects":len(snap["projects"]),"complete":True},"items":sorted(results,key=lambda x:x["key"])}

def backup(path, dest):
    """Consistent SQLite online copy; verify the copy, create exclusive manifest."""
    dest = Path(dest)
    manifest = Path(str(dest)+".manifest.json")
    if dest.exists() or manifest.exists():
        raise TrackerError("refusing backup overwrite")
    with tempfile.TemporaryDirectory(dir=dest.parent) as d:
        candidate = Path(d)/"copy.sqlite"
        src = connect(path, True)
        target = sqlite3.connect(candidate)
        try:
            src.backup(target)
        finally:
            target.close()
            src.close()
        receipt = verify(candidate)
        data = {"format":VERSION,"snapshot_sha256":file_hash(candidate),"revision":receipt["revision"],"head_sha256":receipt["head_sha256"],"projects":receipt["projects"],"kind":"copied_verified_not_restored"}
        os.chmod(candidate,0o600)
        # link, not replace: destinations are immutable.
        os.link(candidate,dest)
        try:
            with manifest.open("x") as f:
                f.write(canonical(data)+"\n")
        except Exception:
            # A bare copy is explicitly incomplete without its manifest.
            raise
        return data

def restore(snapshot, dest):
    """Restore into a strictly new file and independently verify replay.
    Does not activate a restored database or overwrite a production file."""
    snapshot = Path(snapshot)
    dest = Path(dest)
    if dest.exists():
        raise TrackerError("refusing restore overwrite")
    data = json.loads(Path(str(snapshot)+".manifest.json").read_text())
    if data.get("format") != VERSION or data.get("kind") != "copied_verified_not_restored":
        raise TrackerError("wrong checkpoint format")
    if file_hash(snapshot) != data["snapshot_sha256"]:
        raise TrackerError("snapshot hash mismatch")
    with tempfile.TemporaryDirectory(dir=dest.parent) as d:
        copy_path = Path(d)/"restore.sqlite"
        src = connect(snapshot, True)
        target = sqlite3.connect(copy_path)
        try:
            src.backup(target)
        finally:
            target.close()
            src.close()
        receipt = verify(copy_path)
        if any(receipt[k] != data[k] for k in ("revision","head_sha256","projects")):
            raise TrackerError("restored readback mismatch")
        os.chmod(copy_path, 0o600)
        os.link(copy_path,dest)
    return {**receipt,"kind":"restored_and_checked_not_activated"}
