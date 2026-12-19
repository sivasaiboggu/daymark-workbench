import concurrent.futures
import json
import os
from pathlib import Path
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import unittest
from unittest import mock

from server import DEFAULT_MODEL, Models, Problem, Workbench
from typed_runner import desktop
from typed_runner.model_setup import LocalDownload


class LocalInstall(unittest.TestCase):
    def test_bounded_fixed_download_no_conversation(self):
        started, finish=threading.Event(),threading.Event()
        calls=[]
        def transfer(host,tag,progress):
            calls.append((host,tag));progress(5,10);started.set();finish.wait(2)
        m=Models(env={});m.download=LocalDownload(m.ollama,DEFAULT_MODEL,True,transfer)
        with tempfile.TemporaryDirectory() as d:
            app=Workbench(Path(d)/"workspace.db",m)
            for body in ({},{"confirm_model":"external/foo"},{"confirm_model":DEFAULT_MODEL,"url":"extra"}):
                with self.assertRaises(Problem):app.act("model-download",body)
            self.assertEqual(calls,[])
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                list(pool.map(lambda _:app.act("model-download",{"confirm_model":DEFAULT_MODEL}), range(2)))
            self.assertTrue(started.wait(2))
            self.assertEqual(m.download.report()["layer_bytes"],5)
            finish.set()
            self.assertEqual(calls,[("http://127.0.0.1:11434",DEFAULT_MODEL)])
            self.assertEqual(app.state()["messages"],[])
    def test_local_pull_response_is_streamed_from_the_documented_api(self):
        log=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                log.append((self.path,self.headers.get("Authorization"),json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                body=b'{"status":"pulling","total":10,"completed":4}\n{"status":"success"}\n'
                self.send_response(200);self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        with ThreadingHTTPServer(("127.0.0.1",0),Handler) as http:
            thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            try:
                progress=[]
                LocalDownload._transfer("http://127.0.0.1:"+str(http.server_port),DEFAULT_MODEL,lambda a,b:progress.append((a,b)))
                self.assertEqual(log,[("/api/pull",None,{"model":DEFAULT_MODEL,"stream":True})])
                self.assertEqual(progress,[(4,10)])
            finally:http.shutdown();thread.join(2)

    def test_custom_local_configuration_is_never_overwritten(self):
        for env in ({"DAYMARK_LOCAL_MODEL":"custom"},{"DAYMARK_GGUF_FILE":"model.gguf"}):
            m=Models(env=env);self.assertFalse(m.download.report()["available"])
            self.assertFalse(m.download.start())
    def test_failure_hides_external_service_messages(self):
        d=LocalDownload("local","tag",True,lambda *_: (_ for _ in ()).throw(ValueError("SECRET_BAD_DETAIL")))
        d._work()
        self.assertEqual(d.report(),{"state":"failed","available":True})


class PrivateEditor(unittest.TestCase):
    def test_disabled_worker_is_not_offered_or_silently_emulated(self):
        with tempfile.TemporaryDirectory() as d,mock.patch.object(desktop,"runtime",return_value=None):
            app=Workbench(Path(d)/"app.db"); self.assertFalse(app.state()["private_display"]["installed"])
            with self.assertRaises(Problem) as e:app.act("jobs",{"bot_id":1,"kind":"desktop-list","text":"First","idempotency_key":"first-0001"})
            self.assertEqual(e.exception.status,503)
            self.assertEqual(app.state()["jobs"],[])
    def test_review_input_source_and_cancel_are_binding(self):
        with tempfile.TemporaryDirectory() as d,mock.patch.object(desktop,"runtime",return_value="installed"),mock.patch.object(desktop,"run",return_value="☐ First") as run:
            app=Workbench(Path(d)/"app.db")
            post=lambda key,text:app.act("jobs",{"bot_id":1,"kind":"desktop-list","text":text,"idempotency_key":key})["job"]
            with self.assertRaises(Problem):post("not-valid", "A"*101)
            for key,decision in [("job-a-001","cancel"),("job-b-001","approve")]:
                j=post(key,"First");self.assertIsNone(app.queue.run_one())
                app.act("job-decision",{"bot_id":1,"id":j["id"],"decision":decision})
            self.assertEqual(app.queue.run_one()["output"],"☐ First")
            run.assert_called_once_with("desktop-list","First")
    def test_external_worker_heartbeat_and_capability_scoped_claim(self):
        from typed_runner import TaskQueue
        with tempfile.TemporaryDirectory() as d:
            clock=[1000]; path=Path(d)/"queue.db"
            host=TaskQueue(path,lambda:clock[0]); worker=TaskQueue(path,lambda:clock[0])
            with mock.patch.object(desktop,"runtime",return_value="worker"):self.assertTrue(worker.announce_display())
            with mock.patch.object(desktop,"runtime",return_value=None):
                self.assertTrue(host.display_available())
                normal=host.submit(1,"brief","Text","normal-0001")
                editor=host.submit(1,"desktop-list","Text","editor-0001")
                for job in (normal,editor):host.decide(1,job["id"],"approve")
                self.assertEqual(host.run_one()["id"],normal["id"])
                self.assertIsNone(host.run_one())
                clock[0]+=16
                self.assertFalse(host.display_available())
                with self.assertRaises(ValueError):host.submit(1,"desktop-list","Later","editor-0002")
            with mock.patch.object(desktop,"runtime",return_value="worker"),mock.patch.object(desktop,"run",return_value="☐ Text"):
                self.assertEqual(worker.run_one(display_only=True)["id"],editor["id"])
    def test_new_compose_service_cannot_see_the_operator_and_has_no_network(self):
        spec=(Path(__file__).parents[1]/"deploy"/"compose.editor.yaml").read_text()
        service=spec.split("  private-editor:",1)[1].split("\nvolumes:",1)[0]
        for word in ("network_mode: none","read_only: true","cap_drop: [ALL]","no-new-privileges:true","daymark-editor-jobs:/jobs","pids_limit: 32"):
            self.assertIn(word,service)
        for word in ("/data","/dev/","/var/run","ports:","privileged:","DISPLAY"):
            self.assertNotIn(word,service)

    @unittest.skipUnless(os.environ.get("DAYMARK_REAL_DISPLAY")=="1","Enable real private Xvfb display in Linux CI.")
    def test_real_editor_does_not_touch_operator_display(self):
        # Starting without virtual display deps must fail CI, not skip.
        self.assertIsNotNone(desktop.runtime())
        with tempfile.TemporaryDirectory() as d,mock.patch.dict(os.environ,{"DISPLAY":":dead-operator-display"}):
            app=Workbench(Path(d)/"app.db")
            for idx,(kind,source,expected) in enumerate([
                ("desktop-list","Confirm location\nRead the résumé","☐ Confirm location\n☐ Read the résumé"),
                ("desktop-order","zeta\nAlpha\nalpha\nβeta","Alpha\nalpha\nzeta\nβeta")
            ]):
                j=app.act("jobs",{"bot_id":1,"kind":kind,"text":source,"idempotency_key":"realjob-000"+str(idx)})["job"]
                self.assertIsNone(app.queue.run_one())
                app.act("job-decision",{"bot_id":1,"id":j["id"],"decision":"approve"})
                self.assertEqual(app.queue.run_one()["output"],expected)
                self.assertEqual(app.jobs("job-decision",{"bot_id":1,"id":j["id"],"decision":"approve"})["job"]["status"],"done")
