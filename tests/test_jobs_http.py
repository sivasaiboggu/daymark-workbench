"""Smoke the installed server entry point, actual scheduler and its persistent queue."""
import json
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

from server import Models, ThreadingHTTPServer, Workbench, handler
from typed_runner import desktop

class TaskComputerHTTP(unittest.TestCase):
    def test_owner_request_approval_computation_and_restart(self):
        with tempfile.TemporaryDirectory() as data:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port=sock.getsockname()[1]
            base=f"http://127.0.0.1:{port}"
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            def call(path,payload=None):
                req=urllib.request.Request(base+"/api/"+path,
                   data=json.dumps(payload).encode() if payload is not None else None,
                   headers={"Content-Type":"application/json","X-Daymark-Request":"1","Origin":base})
                with opener.open(req,timeout=4) as reply:
                    self.assertEqual(reply.status,200)
                    return json.load(reply)
            def start():
                p=subprocess.Popen([sys.executable,"server.py","--port",str(port),"--data",data],
                   cwd=pathlib.Path(__file__).resolve().parents[1],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                try:
                    for _ in range(50):
                        try: call("state");break
                        except OSError:
                            if p.poll() is not None:raise RuntimeError("Server exited before startup")
                            time.sleep(.03)
                    else: raise RuntimeError("Server did not start")
                except BaseException:
                    if p.poll() is None:p.terminate()
                    p.wait(5);raise
                return p
            job_body={"bot_id":1,"kind":"followups","text":"Please call the venue. The hall is blue.",
                      "idempotency_key":"integration-check-01"}
            p=start()
            try:
                saved=call("jobs",job_body)["job"]
                self.assertEqual(saved["status"],"pending")
                duplicate=call("jobs",job_body)["job"]
                self.assertEqual(duplicate["id"],saved["id"])
                self.assertIsNone(call("state")["jobs"][0]["output"])
                i=saved["id"]
                self.assertEqual(call("job-decision",{"bot_id":1,"id":i,"decision":"approve"})["job"]["status"],"queued")
                for _ in range(150):
                    job=call("state")["jobs"][0]
                    if job["status"]=="done":break
                    time.sleep(.05)
                self.assertEqual(job["status"],"done")
                self.assertEqual(job["output"],"Explicit follow-ups\n☐ Please call the venue.")
                self.assertEqual([h["event"] for h in job["history"]],["submitted for review","approved by operator","worker started","result ready"])
            finally: p.terminate();p.wait(5)
            p=start()
            try:
                self.assertEqual(call("state")["jobs"][0],job)
                j=call("jobs",{**job_body,"idempotency_key":"integration-check-02"})["job"]
                self.assertEqual(call("job-decision",{"bot_id":1,"id":j["id"],"decision":"cancel"})["job"]["status"],"cancelled")
            finally: p.terminate();p.wait(5)

    def test_private_editor_replay_keeps_existing_result_without_a_worker(self):
        with tempfile.TemporaryDirectory() as data:
            app=Workbench(pathlib.Path(data)/"workspace.sqlite3", Models(env={}))
            clock=[1000]
            app.queue.clock=lambda:clock[0]
            with ThreadingHTTPServer(("127.0.0.1",0),handler(app)) as http:
                base=f"http://127.0.0.1:{http.server_port}"
                thread=threading.Thread(target=http.serve_forever,daemon=True)
                thread.start()
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                def call(route,body):
                    req=urllib.request.Request(base+"/api/"+route,data=json.dumps(body).encode(),
                        headers={"Content-Type":"application/json","X-Daymark-Request":"1","Origin":base})
                    try:
                        response=opener.open(req,timeout=4)
                    except urllib.error.HTTPError as error:
                        response=error
                    with response:
                        return response.status,json.load(response)
                try:
                    submitted={"bot_id":1,"kind":"desktop-order","text":"Tide chart\nCompass card",
                               "idempotency_key":"editor-replay-01"}
                    with mock.patch.object(desktop,"runtime",return_value="fixture"):
                        self.assertTrue(app.queue.announce_display())
                    with mock.patch.object(desktop,"runtime",return_value=None):
                        status,reply=call("jobs",submitted)
                    self.assertEqual(status,200)
                    job=reply["job"]
                    self.assertEqual(job["status"],"pending")
                    self.assertIsNone(job["output"])
                    clock[0]+=16
                    with mock.patch.object(desktop,"runtime",return_value=None):
                        self.assertFalse(app.queue.display_available())
                        self.assertEqual(call("jobs",submitted),(200,{"ok":True,"job":job}))
                    with mock.patch.object(desktop,"runtime",return_value="fixture"),mock.patch.object(
                            desktop,"run",return_value="Compass card\nTide chart") as editor:
                        self.assertIsNone(app.queue.run_one(display_only=True))
                        self.assertEqual(call("job-decision",{"bot_id":1,"id":job["id"],"decision":"approve"})[0],200)
                        self.assertEqual(app.queue.run_one(display_only=True)["state"],"done")
                        editor.assert_called_once_with("desktop-order",submitted["text"])
                        status,reply=call("jobs",submitted)
                        self.assertEqual(status,200)
                        finished=reply["job"]
                    self.assertEqual(finished["status"],"done")
                    self.assertEqual(finished["output"],"Compass card\nTide chart")
                    clock[0]+=16
                    with mock.patch.object(desktop,"runtime",return_value=None):
                        self.assertFalse(app.queue.display_available())
                        self.assertEqual(call("jobs",submitted),(200,{"ok":True,"job":finished}))
                        self.assertEqual(call("jobs",{**submitted,"text":"Different"})[0],409)
                        self.assertEqual(call("jobs",{**submitted,"idempotency_key":"editor-new-001"})[0],503)
                        self.assertEqual(app.state()["jobs"],[finished])
                finally:
                    http.shutdown()
                    thread.join(3)

if __name__=="__main__":unittest.main()
