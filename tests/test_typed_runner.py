import concurrent.futures
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing, contextmanager
from unittest.mock import patch
from typed_runner import QueueError, TaskQueue, transform

class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path=pathlib.Path(self.dir.name)/"runner.db"
        self.now=1000
        self.q=TaskQueue(self.path,lambda:self.now)
    def add(self,text="Please review the report. Next week we will meet.",**kw):
        args={"bot_id":1,"kind":"followups","text":text,"idempotency_key":"request-0001",**kw}
        return self.q.submit(**args)
    def test_worker_cannot_start_until_approved(self):
        j=self.add()
        self.assertEqual(j["state"],"pending")
        self.assertIsNone(self.q.run_one())
        self.q.decide(1,j["id"],"approve")
        self.assertEqual(self.q.run_one()["output"],"Explicit follow-ups\n☐ Please review the report.\n☐ Next week we will meet.")
        self.assertIsNone(self.q.run_one())
        got=self.q.list_for(1)[0]
        self.assertEqual([r["event"] for r in got["history"]],["submitted for review","approved by operator","worker started","result ready"])
    def test_duplicate_and_conflict(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            ids=list(ex.map(lambda _:self.add()["id"],range(15)))
        self.assertEqual(len(set(ids)),1)
        self.assertEqual(len(self.q.list_for(1)),1)
        with self.assertRaises(QueueError) as cm: self.add("Changed")
        self.assertEqual(cm.exception.status,409)
    def test_two_processes_only_one_claim(self):
        j=self.add(); self.q.decide(1,j["id"],"approve")
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
            result=list(ex.map(lambda _:TaskQueue(self.path,lambda:self.now).run_one(),range(8)))
        self.assertEqual(sum(r is not None for r in result),1)
        self.assertEqual(self.q.list_for(1)[0]["attempt"],1)
    def test_deadline_and_fencing_survive_restart(self):
        j=self.add(ttl=120);self.q.decide(1,j["id"],"approve");old=self.q._claim()
        self.now+=35
        restarted=TaskQueue(self.path,lambda:self.now)
        newer=restarted._claim()
        self.assertEqual(newer[1],2)
        self.assertIsNone(self.q._finish(old[0],old[1],"stale"))
        self.now=1120
        self.assertIsNone(restarted._finish(newer[0],newer[1],"late"))
        self.assertEqual(restarted.list_for(1)[0]["state"],"expired")
    def test_cancel_inflight_fences_completion(self):
        j=self.add();self.q.decide(1,j["id"],"approve");claim=self.q._claim()
        self.q.decide(1,j["id"],"cancel")
        self.assertIsNone(self.q._finish(claim[0],claim[1],"too late"))
        self.assertEqual(self.q.list_for(1)[0]["state"],"cancelled")
        self.assertIsNone(self.q.list_for(1)[0]["output"])
    def test_invalid_kind_size_owner_and_bounds(self):
        for kw in ({"kind":"shell"},{"text":"x"*12001},{"ttl":0},{"idempotency_key":"?"},{"bot_id":False},{"text":"ab\x00cd"}):
            with self.subTest(kw=list(kw)),self.assertRaises(QueueError):self.add(**kw)
        j=self.add()
        with self.assertRaises(QueueError) as cm:self.q.decide(2,j["id"],"approve")
        self.assertEqual(cm.exception.status,404)
        self.assertEqual(self.q.list_for(2),[])
        for i in range(11):self.add(idempotency_key=f"request-{i+1000}")
        with self.assertRaises(QueueError) as cm:self.add(idempotency_key="overflow-0001")
        self.assertEqual(cm.exception.status,429)
    def test_followup_not_hallucinated_and_no_file_reads(self):
        p=pathlib.Path(self.dir.name)/"private.txt"; p.write_text("SECRET VALUE not for output")
        for kind in ["followups","brief","digest"]:
            s=transform(kind,str(p))
            self.assertNotIn("SECRET VALUE",s)
        self.assertIn("No explicit",transform("followups","A neutral passage."))
        self.assertIn("☐",transform("followups","- [ ] Bring slides."))
        self.assertEqual(transform("digest","First. Second."),"Reading digest\n1. First.\n2. Second.")
        self.assertLessEqual(len(transform("brief","a."*4000)),1700)
    def test_crash_limit_and_retention(self):
        j=self.add(ttl=1000);self.q.decide(1,j["id"],"approve")
        for n,elapsed in enumerate((35,50,30),1):
            self.assertEqual(self.q._claim()[1],n);self.now+=elapsed
        self.assertIsNone(self.q._claim())
        self.assertEqual(self.q.list_for(1)[0]["state"],"failed")
        self.assertEqual(self.q.list_for(1)[0]["history"][-1]["event"],"worker lease expired; no retry remains")
        self.now+=8*86400
        self.assertEqual(self.q.list_for(1),[])
    def test_crash_backoff_is_persisted_and_other_jobs_can_run(self):
        stalled=self.add(ttl=120);self.q.decide(1,stalled["id"],"approve")
        id_,attempt,*_=self.q._claim()
        self.now=1030
        other=self.add(bot_id=2);self.q.decide(2,other["id"],"approve")
        self.assertEqual(self.q.run_one()["id"],other["id"])
        waiting=self.q.list_for(1)[0]
        self.assertEqual((waiting["state"],waiting["retry_at"],waiting["attempt"]),("queued",1035,1))
        self.assertEqual(waiting["history"][-1]["event"],"worker lease expired; retry scheduled")
        self.assertIsNone(self.q._finish(id_,attempt,"stale"))
        self.assertEqual(self.add(ttl=120)["retry_at"],1035)  # replay is not a new attempt
        self.assertEqual(self.q.decide(1,id_,"approve")["retry_at"],1035)
        restarted=TaskQueue(self.path,lambda:self.now)
        self.now=1034
        self.assertIsNone(restarted.run_one())
        self.now=1035
        result=restarted.run_one()
        self.assertEqual((result["id"],result["state"],result["attempt"],result["retry_at"]),(id_,"done",2,None))
    def test_retry_must_fit_before_deadline_and_can_be_cancelled(self):
        short=self.add(ttl=35);self.q.decide(1,short["id"],"approve");self.q._claim()
        self.now=1030
        self.assertIsNone(self.q.run_one())
        self.assertEqual(self.q.list_for(1)[0]["history"][-1]["event"],"worker lease expired; retry would miss deadline")
        self.assertEqual(self.q.list_for(1)[0]["state"],"failed")
        next_=self.add(idempotency_key="longer-0001");self.q.decide(1,next_["id"],"approve");self.q._claim()
        self.now=1060
        delayed=self.q.list_for(1)[0]
        self.assertEqual(delayed["retry_at"],1065)
        cancelled=self.q.decide(1,delayed["id"],"cancel")
        self.assertIsNone(cancelled["retry_at"])
        self.now=1065
        self.assertIsNone(self.q.run_one())
    def test_deadline_rechecked_after_waiting_for_database(self):
        job=self.add(ttl=31);self.q.decide(1,job["id"],"approve")
        claimed=self.q._claim()
        original=self.q._db
        @contextmanager
        def db_after_wait():
            self.now=1031  # Simulated lock contention lasting until the deadline.
            with original() as db:
                yield db
        with patch.object(self.q,"_db",db_after_wait):
            self.assertIsNone(self.q._finish(claimed[0],claimed[1],"late"))
        self.assertEqual(self.q.list_for(1)[0]["state"],"expired")
    def test_migration_preserves_legacy_work_and_is_concurrent(self):
        old=self.path.with_name("legacy.db")
        # sqlite3's own context manager commits or rolls back, but leaves the file open.
        with closing(sqlite3.connect(old)) as db, db:
            db.executescript("""
            CREATE TABLE runner_jobs(
              id INTEGER PRIMARY KEY AUTOINCREMENT, bot_id INTEGER NOT NULL, key TEXT NOT NULL,
              kind TEXT NOT NULL, input TEXT NOT NULL, state TEXT NOT NULL,
              created INTEGER NOT NULL, ttl INTEGER NOT NULL, deadline INTEGER NOT NULL,
              attempt INTEGER NOT NULL DEFAULT 0, lease_until INTEGER NOT NULL DEFAULT 0,
              output TEXT, updated INTEGER NOT NULL, UNIQUE(bot_id,key));
            INSERT INTO runner_jobs(bot_id,key,kind,input,state,created,ttl,deadline,updated)
              VALUES(1,'legacy-job-1','digest','Keep this text.','queued',1000,600,1600,1000);
            CREATE TABLE runner_events(
              id INTEGER PRIMARY KEY,job_id INTEGER NOT NULL REFERENCES runner_jobs(id) ON DELETE CASCADE,
              at INTEGER NOT NULL,event TEXT NOT NULL);
            INSERT INTO runner_events(job_id,at,event) VALUES(1,1000,'approved by operator');
            """)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            results=list(ex.map(lambda _:TaskQueue(old,lambda:self.now).run_one(),range(8)))
        result,=[r for r in results if r]
        self.assertEqual((result["output"],result["attempt"]),("Reading digest\n1. Keep this text.",1))
        self.assertEqual(result["history"][0]["event"],"approved by operator")
    def test_recent_batches_owner_tasks_and_history(self):
        a=self.add(); b=self.add(bot_id=2);self.q.decide(1,a["id"],"approve")
        self.assertEqual([j["id"] for j in self.q.list_recent(2)],[b["id"],a["id"]])
        self.assertEqual(len(self.q.list_recent(2)[1]["history"]),2)
        self.assertEqual(len(self.q.list_recent(1)),1)
        with self.assertRaises(QueueError):self.q.list_recent(2000)
    def test_dashboard_keeps_old_active_jobs_alongside_bounded_terminal_history(self):
        pending=self.add()
        running=self.add(idempotency_key="running-job-1")
        self.q.decide(1,running["id"],"approve")
        self.q._claim()
        queued=self.add(idempotency_key="queued-job-1")
        self.q.decide(1,queued["id"],"approve")
        terminal=[]
        for i in range(52):
            recently_added=self.add(bot_id=2,idempotency_key=f"recent-cancel-{i:02}")
            self.q.decide(2,recently_added["id"],"cancel")
            terminal.append(recently_added["id"])
        expected=terminal[-50:][::-1]+[queued["id"],running["id"],pending["id"]]
        dashboard=self.q.list_for_dashboard()
        self.assertEqual([row["id"] for row in dashboard],expected)
        self.assertEqual([row["state"] for row in dashboard[-3:]],["queued","running","pending"])
        self.assertEqual(dashboard[-2]["history"][-1]["event"],"worker started")
        self.assertEqual(len(self.q.list_for_dashboard(0)),3)
        self.assertEqual(len(self.q.list_recent()),50)
        with self.assertRaises(QueueError):self.q.list_for_dashboard(51)
    def test_cli_process_no_network_or_account(self):
        q=TaskQueue(self.path);j=q.submit(2,"digest","A real process result.","process-0001")
        q.decide(2,j["id"],"approve")
        proc=subprocess.run([sys.executable,"-m","typed_runner","--db",str(self.path),"--once"],cwd=pathlib.Path(__file__).resolve().parents[1],timeout=10,capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(proc.stdout),{"id":j["id"],"state":"done","attempt":1})
        self.assertEqual(q.list_for(2)[0]["output"],"Reading digest\n1. A real process result.")
        if os.name!="nt":self.assertEqual(self.path.stat().st_mode & 0o777,0o600)

if __name__=="__main__":unittest.main()
