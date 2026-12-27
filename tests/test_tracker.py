import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from tracker import core

T = "2026-01-01T00:00:00+00:00"
T2 = "2026-01-02T00:00:00+00:00"
T3 = "2026-01-03T00:00:00+00:00"

def h(s):
    return hashlib.sha256(s.encode()).hexdigest()
def evidence(kind="observed", time=T, label="test"):
    return {"kind":kind,"source":"https://example.invalid/receipt/"+label,"sha256":h(label),"result":"Fictional fixture: "+label,"checked_at":time}
def ref(label="v1"):
    return {"version":label,"source":"https://example.invalid/versions/"+label,"sha256":h(label)}
def registration():
    return {"owner":"Example operator","source":"https://example.invalid/projects/demo","next_action":"Review fixture"}
class Cases(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.db=self.root/"tracker.sqlite"
        core.init(self.db)
    def tearDown(self):
        self.tmp.cleanup()
    def event(self,action,payload,rev=0,event_id=None,project="demo",at=T):
        return core.apply(self.db,event_id=event_id or f"e{rev+1}",project_id=project,action=action,payload=payload,expected_rev=rev,at=at)
    def reg(self):
        self.event("register",registration())
    def candidate(self,rev=1,label="v1"):
        self.event("candidate",{"ref":ref(label),"tests":evidence()},rev)
    def approve(self,rev=2,label="v1"):
        self.event("approve",{"sha256":h(label),"reviewer":"Example reviewer","receipt":"fixture-approved","human_confirmed":True},rev)
    def promote(self,rev=3,label="v1"):
        self.event("promote",{"sha256":h(label),"release_evidence":evidence("release")},rev)
    def get(self):
        return core.projects(self.db)["projects"][0]
    def test_init_and_empty_verify(self):
        self.assertEqual(core.verify(self.db),{"verified":True,"revision":0,"head_sha256":core.GENESIS,"projects":0})
    def test_refuse_init_overwrite(self):
        with self.assertRaises(core.TrackerError):core.init(self.db)
    def test_registration_and_replay(self):
        self.reg(); self.assertEqual(core.verify(self.db)["revision"],1); self.assertEqual(self.get()["status"],"planned")
    def test_valid_registration_fields(self):
        with self.assertRaises(core.TrackerError): self.event("register",{"owner":"", "source":"s","next_action":"n"})
    def test_duplicate_idempotency(self):
        self.reg(); first=self.event("register",registration(),event_id="e1")
        self.assertTrue(first["duplicate"]);self.assertEqual(core.verify(self.db)["revision"],1)
    def test_duplicate_conflicting_payload(self):
        self.reg()
        with self.assertRaises(core.TrackerError): self.event("register",{**registration(),"owner":"Conflicting"})
    def test_duplicate_conflicting_project(self):
        self.reg()
        with self.assertRaises(core.TrackerError): self.event("register",registration(),project="another")
    def test_revision_conflict(self):
        self.reg()
        with self.assertRaisesRegex(core.TrackerError,"revision conflict"):self.event("update",{"next_action":"later"},0,"stale")
        self.assertEqual(self.get()["next_action"],"Review fixture")
    def test_competing_writers(self):
        self.reg()
        env={**os.environ}
        script="from tracker.core import apply;import sys;apply(sys.argv[1],event_id=sys.argv[2],project_id='demo',action='update',payload={'next_action':sys.argv[2]},expected_rev=1,at='2026-01-01T00:00:00+00:00')"
        procs=[subprocess.Popen([sys.executable,"-c",script,str(self.db),f"compete{i}"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env) for i in range(2)]
        for p in procs:p.communicate(timeout=10)
        self.assertEqual(sorted(p.returncode for p in procs),[0,1])
        self.assertEqual(core.verify(self.db)["revision"],2)
    def test_complete_without_observation_refused(self):
        self.reg()
        with self.assertRaises(core.TrackerError):self.event("update",{"status":"complete"},1)
    def test_planned_evidence_refused(self):
        self.reg()
        with self.assertRaises(core.TrackerError):self.event("observe",{"status":"verified","evidence":evidence("planned")},1)
    def test_observed_completed(self):
        self.reg();self.event("observe",{"status":"complete","evidence":evidence()},1)
        self.assertEqual(self.get()["last_verified"]["kind"],"observed"); self.assertEqual(self.get()["status"],"complete")
    def test_old_observation_refused(self):
        self.reg();self.event("observe",{"evidence":evidence(time=T2)},1,at=T2)
        with self.assertRaises(core.TrackerError):self.event("observe",{"evidence":evidence()},2,at=T2)
    def test_future_observation_refused(self):
        self.reg()
        with self.assertRaises(core.TrackerError):self.event("observe",{"evidence":evidence(time=T2)},1)
    def test_non_monotonic_event_refused(self):
        self.reg();self.event("update",{"next_action":"new"},1,at=T2)
        with self.assertRaises(core.TrackerError):self.event("update",{"next_action":"old"},2,at=T)
    def test_hold_needs_blocker(self):
        self.reg()
        with self.assertRaises(core.TrackerError): self.event("update",{"status":"hold"},1)
    def test_cannot_patch_active(self):
        self.reg()
        with self.assertRaises(core.TrackerError):self.event("update",{"active":ref()},1)
    def test_candidate_no_active_switch(self):
        self.reg(); self.candidate()
        self.assertIsNone(self.get()["active"]);self.assertIsNone(self.get()["candidate"]["approval"])
        self.assertTrue(any(d["kind"]=="approval" for d in core.decision_desk(self.db,T)["items"]))
    def test_candidate_supersede_refused(self):
        self.reg();self.candidate()
        with self.assertRaises(core.TrackerError):self.candidate(2,"v2")
    def test_unqualified_version_refused(self):
        self.reg()
        with self.assertRaises(core.TrackerError):self.event("candidate",{"ref":{**ref(),"sha256":"bogus"},"tests":evidence()},1)
    def test_promotion_without_approval_refused(self):
        self.reg();self.candidate()
        with self.assertRaises(core.TrackerError):self.promote(2)
    def test_wrong_approval_hash_refused(self):
        self.reg();self.candidate()
        with self.assertRaises(core.TrackerError):self.approve(2,"v2")
    def test_false_human_confirmation_refused(self):
        self.reg();self.candidate()
        with self.assertRaises(core.TrackerError):self.event("approve",{"sha256":h("v1"),"reviewer":"Example","receipt":"fixture","human_confirmed":False},2)
    def test_approval_separate_from_promotion(self):
        self.reg();self.candidate();self.approve(); self.assertIsNone(self.get()["active"])
        self.promote();self.assertEqual(self.get()["active"]["sha256"],h("v1"));core.verify(self.db)
    def test_approval_old_version_no_substitute(self):
        self.reg();self.candidate();self.approve()
        with self.assertRaises(core.TrackerError):self.promote(3,"v2")
    def test_existing_active_preserved(self):
        self.reg();self.candidate();self.approve();self.promote();self.candidate(4,"v2")
        self.assertEqual(self.get()["active"]["version"],"v1")
        self.event("reject",{"sha256":h("v2"),"reviewer":"Example","receipt":"fixture-reject","reason":"Not accepted"},5)
        self.assertEqual(self.get()["active"]["version"],"v1");self.assertIsNone(self.get()["candidate"]);core.verify(self.db)
    def test_promotion_needs_release_evidence(self):
        self.reg();self.candidate();self.approve()
        with self.assertRaises(core.TrackerError):self.event("promote",{"sha256":h("v1"),"release_evidence":evidence()},3)
    def test_release_before_approval_refused(self):
        self.reg();self.candidate();self.event("approve",{"sha256":h("v1"),"reviewer":"Example","receipt":"fixture","human_confirmed":True},2,at=T2)
        with self.assertRaises(core.TrackerError):self.event("promote",{"sha256":h("v1"),"release_evidence":evidence("release")},3,at=T3)
    def test_decision_carryover_across_updates(self):
        self.reg();self.event("decision_open",{"id":"d1","question":"Choose approach","owner":"Example human"},1)
        self.event("update",{"next_action":"Other tasks"},2)
        d=core.decision_desk(self.db,T)
        self.assertEqual(len([i for i in d["items"] if i["kind"]=="decision"]),1)
    def test_decision_closes_only_with_receipt(self):
        self.reg();self.event("decision_open",{"id":"d1","question":"Choose","owner":"Example human"},1)
        with self.assertRaises(core.TrackerError):self.event("decision_close",{"id":"d1","resolution":"A","receipt":""},2)
        self.event("decision_close",{"id":"d1","resolution":"A","receipt":"fixture choice"},2)
        self.assertFalse(any(i["kind"]=="decision" for i in core.decision_desk(self.db,T)["items"]));core.verify(self.db)
    def test_decision_id_never_reused(self):
        self.reg();self.event("decision_open",{"id":"d1","question":"Choose","owner":"Example human"},1)
        self.event("decision_close",{"id":"d1","resolution":"A","receipt":"fixture choice"},2)
        with self.assertRaises(core.TrackerError):self.event("decision_open",{"id":"d1","question":"New","owner":"Example"},3)
    def test_handoff_overdue_and_receipt(self):
        self.reg();self.event("handoff",{"to":"Example reviewer","next_action":"Read artifact","due_at":T2},1)
        self.assertFalse(any(i["kind"]=="missed_handoff" for i in core.decision_desk(self.db,T)["items"]))
        self.assertTrue(any(i["kind"]=="missed_handoff" for i in core.decision_desk(self.db,T2)["items"]))
        self.event("handoff_receipt",{"receipt":evidence(time=T2)},2,at=T2)
        self.assertFalse(any(i["kind"]=="missed_handoff" for i in core.decision_desk(self.db,T2)["items"]))
    def test_handoff_cannot_disappear(self):
        self.reg();self.event("handoff",{"to":"Example","next_action":"Read","due_at":T2},1)
        with self.assertRaises(core.TrackerError):self.event("handoff",{"to":"Other","next_action":"Read","due_at":T2},2)
        with self.assertRaises(core.TrackerError):self.event("update",{"owner":"Other"},2)
    def test_stale_is_derived_not_status_mutation(self):
        self.reg(); self.event("observe",{"evidence":evidence(),"status":"in_progress"},1)
        self.assertFalse(any(i["kind"]=="stale_evidence" for i in core.decision_desk(self.db,T2)["items"]))
        self.assertTrue(any(i["kind"]=="stale_evidence" for i in core.decision_desk(self.db,"2026-01-20T00:00:00+00:00")["items"]))
        self.assertEqual(self.get()["status"],"in_progress")
    def test_blocker_is_derived(self):
        self.reg();self.event("update",{"status":"hold","blocker":"Need fixture review"},1)
        self.assertTrue(any(i["kind"]=="blocked" for i in core.decision_desk(self.db,T)["items"]))
    def test_materialized_state_tampering_detected(self):
        self.reg()
        with sqlite3.connect(self.db) as c:c.execute("DELETE FROM projects")
        with self.assertRaisesRegex(core.TrackerError,"materialized state"):core.verify(self.db)
    def test_event_tamper_detected(self):
        self.reg()
        with sqlite3.connect(self.db) as c:c.execute("UPDATE events SET event_hash=?",("f"*64,))
        with self.assertRaisesRegex(core.TrackerError,"event hash"):core.verify(self.db)
    def test_event_delete_detected(self):
        self.reg();self.event("update",{"next_action":"later"},1)
        with sqlite3.connect(self.db) as c:c.execute("DELETE FROM events WHERE rev=2")
        with self.assertRaises(core.TrackerError):core.verify(self.db)
    def test_backup_and_restore_with_history_readback(self):
        self.reg();self.candidate();self.approve();self.promote()
        b=self.root/"checkpoint.sqlite";r=self.root/"restored.sqlite"
        original=core.projects(self.db)
        rec=core.backup(self.db,b)
        self.assertEqual(rec["kind"],"copied_verified_not_restored")
        self.event("update",{"next_action":"New head after backup"},4)
        restored=core.restore(b,r)
        self.assertEqual(restored["kind"],"restored_and_checked_not_activated")
        self.assertEqual(core.projects(r),original);self.assertEqual(core.verify(self.db)["revision"],5)
        self.assertEqual(core.verify(r)["revision"],4)
    def test_checkpoint_immutable_no_overwrite(self):
        self.reg();b=self.root/"checkpoint.sqlite";core.backup(self.db,b)
        with self.assertRaises(core.TrackerError):core.backup(self.db,b)
        with self.assertRaises(core.TrackerError):core.restore(b,self.db)
    def test_corrupt_snapshot_refused(self):
        self.reg();b=self.root/"checkpoint.sqlite";core.backup(self.db,b)
        with b.open("ab") as f:f.write(b"fixture corruption")
        dest=self.root/"no.sqlite"
        with self.assertRaisesRegex(core.TrackerError,"snapshot hash mismatch"):core.restore(b,dest)
        self.assertFalse(dest.exists())
    def test_wrong_manifest_head_refused(self):
        self.reg();b=self.root/"checkpoint.sqlite";core.backup(self.db,b)
        m=Path(str(b)+".manifest.json");d=json.loads(m.read_text());d["head_sha256"]="f"*64;m.write_text(json.dumps(d))
        with self.assertRaisesRegex(core.TrackerError,"readback mismatch"):core.restore(b,self.root/"no.sqlite")
    def test_crash_before_commit_rollback(self):
        self.reg();old=core.projects(self.db)
        script="import os,sqlite3,sys;c=sqlite3.connect(sys.argv[1]);c.execute('BEGIN IMMEDIATE');c.execute('DELETE FROM projects');c.execute('DELETE FROM events');os._exit(91)"
        p=subprocess.run([sys.executable,"-c",script,str(self.db)],check=False,timeout=10)
        self.assertEqual(p.returncode,91)
        self.assertEqual(core.projects(self.db),old);core.verify(self.db)
    def test_trusted_head_detects_coherent_truncation(self):
        self.reg(); before=core.verify(self.db)
        self.event("update",{"next_action":"later"},1)
        trusted=core.verify(self.db)
        # Simulate a coherent rollback to older recorded state, not merely a corrupt DB.
        with sqlite3.connect(self.db) as c:
            state=c.execute("SELECT state_json FROM events WHERE rev=1").fetchone()[0]
            c.execute("DELETE FROM events WHERE rev=2")
            c.execute("UPDATE projects SET rev=1,state_json=?",(state,))
        self.assertEqual(core.verify(self.db),before)
        with self.assertRaisesRegex(core.TrackerError,"trusted head mismatch"):
            core.verify(self.db,trusted["head_sha256"],trusted["revision"])
    def test_source_change_requires_explicit_status(self):
        self.reg(); self.event("observe",{"evidence":evidence(),"status":"verified"},1)
        with self.assertRaises(core.TrackerError): self.event("update",{"source":"new"},2)
        self.event("update",{"source":"https://example.invalid/new","status":"in_progress"},2)
        self.assertEqual(self.get()["status"],"in_progress")
    def test_handoff_requires_new_receipt(self):
        self.reg(); self.event("handoff",{"to":"Example","next_action":"Read","due_at":T3},1,at=T2)
        with self.assertRaisesRegex(core.TrackerError,"predates assignment"):
            self.event("handoff_receipt",{"receipt":evidence()},2,at=T2)
    def test_approved_candidate_waits_for_receipt(self):
        self.reg();self.candidate();self.approve()
        self.assertTrue(any(i["kind"]=="approved_candidate" for i in core.decision_desk(self.db,T)["items"]))
        self.assertIsNone(self.get()["active"])
    def test_cli_entrypoint(self):
        db=self.root/"cli.sqlite"
        p=subprocess.run([sys.executable,"-m","tracker","init",str(db)],capture_output=True,text=True,check=True)
        self.assertTrue(json.loads(p.stdout)["verified"])
        payload=self.root/"request.json";payload.write_text(json.dumps({"project_id":"demo","event_id":"first","expected_rev":0,"action":"register","payload":registration(),"at":T}))
        p=subprocess.run([sys.executable,"-m","tracker","apply",str(db),str(payload)],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(p.stdout)["rev"],1)
        p=subprocess.run([sys.executable,"-m","tracker","verify",str(db)],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(p.stdout)["revision"],1)
        p=subprocess.run([sys.executable,"-m","tracker","restore",str(db),str(db)],capture_output=True,text=True)
        self.assertEqual(p.returncode,2);self.assertIn("HOLD",p.stderr)

if __name__=="__main__":
    unittest.main()
