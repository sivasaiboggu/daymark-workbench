"""Smoke the installed server entry point, actual scheduler and its persistent queue."""
import json
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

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

if __name__=="__main__":unittest.main()
