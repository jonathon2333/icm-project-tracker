"""Regression cases for read-side false completeness; fictional local records only."""
import json, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from tracker import core

T="2026-01-01T00:00:00+00:00"
R={"owner":"Example operator","source":"https://example.invalid/demo","next_action":"Review"}
D={"id":"d1","question":"Approve exact candidate?","owner":"Example human"}

class VerifiedViews(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"register.sqlite"
        core.init(self.db)
        self.event("register",R,0)
        self.event("decision_open",D,1)
    def event(self, action, payload, rev):
        return core.apply(self.db,event_id=f"e{rev+1}",project_id="demo",action=action,payload=payload,expected_rev=rev,at=T)
    def assert_views_hold(self, msg):
        with self.assertRaisesRegex(core.TrackerError,msg): core.projects(self.db)
        with self.assertRaisesRegex(core.TrackerError,msg): core.decision_desk(self.db,T)
    def test_clean_views_keep_shape_and_decision(self):
        v=core.verify(self.db)
        snap=core.projects(self.db,v["head_sha256"],2)
        self.assertEqual(snap["revision"],2)
        self.assertEqual(snap["projects"][0]["decisions"]["d1"]["question"],D["question"])
        desk=core.decision_desk(self.db,T,expected_head=v["head_sha256"],expected_revision=2)
        self.assertEqual(desk["coverage"],{"projects":1,"complete":True})
        self.assertIn("demo:decision:d1",[x["key"] for x in desk["items"]])
    def test_hidden_decision_projection_refused(self):
        with sqlite3.connect(self.db) as c:
            s=json.loads(c.execute("SELECT state_json FROM projects").fetchone()[0])
            s["decisions"].clear()
            c.execute("UPDATE projects SET state_json=?",(core.canonical(s),))
        self.assert_views_hold("materialized state")
    def test_missing_project_refused(self):
        with sqlite3.connect(self.db) as c:c.execute("DELETE FROM projects")
        self.assert_views_hold("materialized state")
    def test_ghost_project_refused(self):
        with sqlite3.connect(self.db) as c:
            c.execute("INSERT INTO projects SELECT 'ghost',rev,state_json FROM projects")
        self.assert_views_hold("materialized state")
    def test_projection_revision_mismatch_refused(self):
        with sqlite3.connect(self.db) as c:c.execute("UPDATE projects SET rev=1")
        self.assert_views_hold("materialized state")
    def test_corrupt_event_chain_refused(self):
        with sqlite3.connect(self.db) as c:c.execute("UPDATE events SET event_hash=? WHERE rev=2",("f"*64,))
        self.assert_views_hold("event hash")
    def test_coherent_rollback_requires_trusted_pin(self):
        current=core.verify(self.db)
        with sqlite3.connect(self.db) as c:
            old=c.execute("SELECT state_json FROM events WHERE rev=1").fetchone()[0]
            c.execute("DELETE FROM events WHERE rev=2")
            c.execute("UPDATE projects SET rev=1,state_json=?",(old,))
        self.assertEqual(core.projects(self.db)["revision"],1)
        with self.assertRaisesRegex(core.TrackerError,"trusted head mismatch"):
            core.projects(self.db,current["head_sha256"])
        with self.assertRaisesRegex(core.TrackerError,"trusted revision mismatch"):
            core.decision_desk(self.db,T,expected_revision=2)
    def test_cli_no_false_complete_or_partial_json(self):
        with sqlite3.connect(self.db) as c:c.execute("DELETE FROM projects")
        for cmd in ("show","desk"):
            r=subprocess.run([sys.executable,"-m","tracker",cmd,str(self.db)],capture_output=True,text=True,check=False,timeout=10)
            self.assertEqual(r.returncode,2);self.assertEqual(r.stdout,"")
            self.assertIn("HOLD: materialized state mismatch",r.stderr)
    def test_cli_trusted_pin_options(self):
        v=core.verify(self.db)
        for cmd in ("show","desk"):
            args=[sys.executable,"-m","tracker",cmd,str(self.db),"--expected-head",v["head_sha256"],"--expected-revision","2"]
            r=subprocess.run(args,capture_output=True,text=True,check=True,timeout=10)
            self.assertEqual(json.loads(r.stdout)["revision"],2)
            r=subprocess.run(args[:-1]+["1"],capture_output=True,text=True,check=False,timeout=10)
            self.assertEqual(r.returncode,2);self.assertEqual(r.stdout,"")
            self.assertIn("trusted revision mismatch",r.stderr)
    def test_concurrent_wal_commit_does_not_mix_snapshot(self):
        with sqlite3.connect(self.db) as c:self.assertEqual(c.execute("PRAGMA journal_mode=WAL").fetchone()[0],"wal")
        transition=core.transition
        original=core.verify(self.db)
        did_write=False
        def wrapped(prior,action,payload,at):
            nonlocal did_write
            if not did_write:
                did_write=True
                self.event("decision_close",{"id":"d1","resolution":"Approved","receipt":"fictional-closed"},2)
            return transition(prior,action,payload,at)
        with patch.object(core,"transition",side_effect=wrapped):
            desk=core.decision_desk(self.db,T,expected_head=original["head_sha256"],expected_revision=2)
        self.assertTrue(did_write)
        self.assertEqual(desk["revision"],2)
        self.assertIn("demo:decision:d1",[i["key"] for i in desk["items"]])
        later=core.decision_desk(self.db,T)
        self.assertEqual(later["revision"],3)
        self.assertNotIn("demo:decision:d1",[i["key"] for i in later["items"]])
