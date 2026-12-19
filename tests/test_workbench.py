import http.client
import json
import sys
import tempfile
import threading
import urllib.error
from concurrent.futures import ThreadPoolExecutor
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Models,Problem,Workbench,handler,DEFAULT_MODEL
from typed_runner import _LEASE

class WorkbenchTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"workspace.db"
        self.calls=[]
        def fixture(url,body,headers):
            self.calls.append((url,body,headers))
            if url.startswith("http://127.0.0.1"):return {"message":{"content":"Sample local answer."}}
            return {"output":[{"type":"message","content":[{"type":"output_text","text":"Sample BYOK answer."}]}]}
        self.models=Models({"OPENAI_MODEL":"example-model","OPENAI_API_KEY":"test-only"},fixture)
        self.w=Workbench(self.db,self.models)

    def test_default_models_and_no_keys_or_cloud_without_consent(self):
        self.assertEqual(Models({}).public(),{"local_model":DEFAULT_MODEL,"cloud_available":False,"cloud_model":""})
        self.assertNotIn("test-only",json.dumps(self.w.state()))
        with self.assertRaises(Problem):self.w.act("chat",{"bot_id":1,"provider":"openai","text":"Hello"})
        self.assertFalse(self.calls)

    def test_worksheet_separate_and_no_network(self):
        self.w.act("chat",{"bot_id":1,"provider":"worksheet","text":"Plan a rehearsal\nReopen notes"})
        self.assertIn("☐ Reopen notes",self.w.state()["messages"][-1]["content"]);self.assertFalse(self.calls)
    def test_local_chat_adapter(self):
        self.w.act("chat",{"bot_id":1,"provider":"ollama","text":"Hello"})
        url,payload,headers=self.calls[0]
        self.assertEqual(url,"http://127.0.0.1:11434/api/chat")
        self.assertFalse(payload["stream"]);self.assertEqual(payload["model"],DEFAULT_MODEL);self.assertFalse(headers)
    def test_cloud_context_is_scoped_and_store_off(self):
        self.w.act("memory",{"bot_id":2,"memory":"Unrelated role secret"});self.w.act("memory",{"bot_id":1,"memory":"Use bullet points."})
        self.w.act("chat",{"bot_id":1,"provider":"openai","cloud_consent":True,"text":"Summarize"})
        url,body,headers=self.calls[0];self.assertFalse(body["store"]);self.assertEqual(headers["Authorization"],"Bearer test-only")
        self.assertIn("Use bullet points.",body["instructions"]);self.assertNotIn("Unrelated role secret",json.dumps(body))
    def test_failed_model_does_not_record_reply_or_cloud_fallback(self):
        self.models.fetch=lambda *_: (_ for _ in ()).throw(OSError())
        with self.assertRaises(Problem) as cm:self.w.act("chat",{"bot_id":1,"provider":"ollama","text":"Hello"})
        self.assertEqual(cm.exception.status,503);self.assertFalse(self.w.state()["messages"])
    def test_provider_status_check_has_no_generation_and_classifies_errors(self):
        called=[]
        listing={"models":[{"name":"registry.ollama.ai/library/qwen2.5:0.5b"},{"model":"foo/bar:latest"}]}
        def probe(url):
            called.append(url)
            return listing
        m=Models({"OPENAI_MODEL":"example-model","OPENAI_API_KEY":"test-only"}, self.models.fetch, probe=probe)
        self.assertEqual(m.check_local()["status"],"ready")
        self.assertEqual(called, ["http://127.0.0.1:11434/api/tags"])
        self.assertEqual(Models({"DAYMARK_LOCAL_MODEL":"foo/bar"},probe=probe).check_local()["status"],"ready")
        listing["models"].clear()
        self.assertEqual(m.check_local()["status"],"model_missing")
        m.probe=lambda *_: {"models": "unexpected"}
        self.assertEqual(m.check_local()["status"],"error")
        m.probe=lambda *_: (_ for _ in ()).throw(urllib.error.URLError(ConnectionRefusedError()))
        self.assertEqual(m.check_local()["status"],"unreachable")
        with m.probe_slot:
            self.assertEqual(m.check_local()["status"],"checking")
        self.assertFalse(self.calls)

    def test_partial_native_configuration_never_falls_back_to_ollama(self):
        m=Models({"DAYMARK_GGUF_FILE":"/not/a/model"}, self.models.fetch, probe=lambda *_: self.fail("Ollama was queried"))
        self.assertEqual(m.check_local()["status"],"misconfigured")
        self.assertEqual(m.check_local()["engine"],"gguf")
        with self.assertRaises(Problem) as cm:
            m.answer("ollama","Run",{"name":"x","role":"y","memory":""},[],False)
        self.assertEqual(cm.exception.code,"native_unavailable")
        self.assertFalse(self.calls)

    def test_provider_timeout_and_limits_do_not_store_or_leak(self):
        for provider, exc, status, code in [
            ("ollama", TimeoutError("secret upstream message"), 504, "provider_timeout"),
            ("ollama", urllib.error.URLError(TimeoutError()), 504, "provider_timeout"),
            ("ollama", http.client.IncompleteRead(b"stub"), 503, "local_model_unavailable"),
            ("ollama", urllib.error.HTTPError("fake",404,"secret upstream message",{},None), 503, "local_model_not_found"),
            ("openai", urllib.error.HTTPError("fake",429,"secret upstream message",{},None), 429, "cloud_limit"),
            ("openai", urllib.error.HTTPError("fake",401,"secret upstream message",{},None), 502, "cloud_configuration"),
        ]:
            with self.subTest(provider=provider,status=status,code=code):
                self.models.fetch=lambda *_: (_ for _ in ()).throw(exc)
                with self.assertRaises(Problem) as cm:
                    self.w.act("chat",{"bot_id":1,"text":"Keep this draft","provider":provider,"cloud_consent":True})
                self.assertEqual((cm.exception.status,cm.exception.code),(status,code))
                self.assertNotIn("secret upstream message",str(cm.exception))
                self.assertFalse(self.w.state()["messages"])

    def test_live_local_metadata_uses_get_without_key_or_prompt(self):
        calls=[]
        class Runtime(BaseHTTPRequestHandler):
            def do_GET(handler):
                calls.append((handler.path,handler.headers.get("Authorization"),handler.headers.get("Content-Length")))
                payload=json.dumps({"models":[{"name":DEFAULT_MODEL}]}).encode()
                handler.send_response(200)
                handler.send_header("Content-Length",str(len(payload)))
                handler.end_headers()
                handler.wfile.write(payload)
            def log_message(self,*args): pass
        runtime=ThreadingHTTPServer(("127.0.0.1",0),Runtime)
        t=threading.Thread(target=runtime.serve_forever,daemon=True); t.start()
        try:
            self.models.ollama=f"http://127.0.0.1:{runtime.server_port}"
            self.assertEqual(self.models.check_local()["status"],"ready")
            self.assertEqual(calls,[("/api/tags",None,None)])
        finally:
            runtime.shutdown();runtime.server_close()

    def test_parallel_chats_preserve_context_and_worksheet_availability(self):
        started=threading.Event(); release=threading.Event(); inflight=threading.Lock(); remained=[]
        def waiting(url,body,headers):
            with inflight:
                remained.append(body)
                if len(remained)==2: started.set()
            if not release.wait(4): self.fail("test did not release provider")
            return {"message":{"content":"First reply"}}
        self.models.fetch=waiting
        def chat(bot, provider, text="Test prompt"):
            return self.w.act("chat",{"bot_id":bot,"text":text,"provider":provider})
        with ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(chat,1,"ollama"); b=pool.submit(chat,2,"ollama")
            try:
                self.assertTrue(started.wait(3))
                with self.assertRaises(Problem) as cm:chat(1,"ollama")
                self.assertEqual(cm.exception.code,"conversation_busy")
                with self.assertRaises(Problem) as cm:chat(3,"ollama")
                self.assertEqual(cm.exception.code,"models_busy")
                self.assertEqual(chat(3,"worksheet"),{"ok":True})
            finally:
                release.set()
            self.assertEqual(a.result(),{"ok":True})
            self.assertEqual(b.result(),{"ok":True})
        follow=[]
        def reply(url,body,headers):
            follow.extend(body["messages"])
            return {"message":{"content":"Second reply"}}
        self.models.fetch=reply
        self.assertEqual(chat(1,"ollama","Follow up"),{"ok":True})
        self.assertEqual([m["content"] for m in follow[1:]],["Test prompt","First reply","Follow up"])

    def test_jobs_report_delayed_retry_then_clear_it_on_completion(self):
        now=[2000]
        self.w.queue.clock=lambda: now[0]
        pending=self.w.act("jobs",{"bot_id":1,"kind":"brief","text":"Prepare a short status report.","idempotency_key":"core-lease-test"})["job"]
        self.assertEqual((pending["attempt"],pending["retry_at"]),(0,None))
        self.w.act("job-decision",{"bot_id":1,"id":pending["id"],"decision":"approve"})
        self.assertEqual(self.w.queue._claim()[:2],(pending["id"],1))
        now[0]+=_LEASE
        job=self.w.state()["jobs"][0]
        self.assertEqual((job["status"],job["attempt"]),("queued",1))
        self.assertGreater(job["retry_at"],now[0])
        self.assertIsNone(self.w.queue.run_one())
        now[0]=job["retry_at"]
        self.w.queue.run_one()
        job=self.w.state()["jobs"][0]
        self.assertEqual((job["status"],job["attempt"],job["retry_at"]),("done",2,None))

    def test_older_approval_survives_dashboard_terminal_history_cap(self):
        pending=self.w.act("jobs",{"bot_id":1,"kind":"brief","text":"Old pending approval.","idempotency_key":"header-pending"})["job"]
        for i in range(56):
            row=self.w.act("jobs",{"bot_id":2,"kind":"brief","text":"Routine terminal history.","idempotency_key":f"history-row-{i:02d}"})["job"]
            self.w.act("job-decision",{"bot_id":2,"id":row["id"],"decision":"approve"})
            self.assertEqual(self.w.queue.run_one()["id"],row["id"])
        jobs=self.w.state()["jobs"]
        self.assertEqual(len(jobs),51)
        self.assertEqual(jobs[0]["id"],row["id"])
        self.assertEqual(jobs[-1],pending)
        self.assertEqual(sum(j["status"]=="done" for j in jobs),50)
        approved=self.w.act("job-decision",{"bot_id":1,"id":pending["id"],"decision":"approve"})["job"]
        self.assertEqual(approved["status"],"queued")

    def test_agent_and_memory_survive_restart(self):
        created=self.w.act("bots",{"name":"Build reviewer","role":"Summarize changes."})
        self.w.act("memory",{"bot_id":created["id"],"memory":"Use concrete examples."})
        self.assertEqual(Workbench(self.db).state()["bots"][-1]["memory"],"Use concrete examples.")
    def test_approval_and_rejection(self):
        act={"bot_id":1,"kind":"note","title":"Quiet hour","body":"Set aside an hour."}
        self.w.act("actions",act);self.w.act("actions",act)
        self.assertFalse(self.w.state()["notes"])
        self.w.act("decide",{"id":1,"decision":"reject"})
        self.w.act("decide",{"id":2,"decision":"approve"})
        with self.assertRaises(Problem):self.w.act("decide",{"id":2,"decision":"approve"})
        self.assertEqual(len(self.w.state()["notes"]),1)
        self.assertEqual([x["status"] for x in self.w.state()["actions"]],["rejected","approved"])
    def test_handoff_only_approved_destination(self):
        self.w.act("actions",{"bot_id":1,"target_bot":2,"kind":"handoff","title":"Copy proposal","body":"Use this note."})
        self.w.act("decide",{"id":1,"decision":"approve"});self.assertEqual(self.w.state()["notes"][0]["bot_id"],2)
    def test_concurrent_approval_once(self):
        self.w.act("actions",{"bot_id":1,"kind":"note","title":"Once","body":"Exactly once."})
        errors=[]
        def do():
            try:self.w.act("decide",{"id":1,"decision":"approve"})
            except Problem as e:errors.append(e.status)
        ts=[threading.Thread(target=do) for _ in range(6)]
        for t in ts:t.start()
        for t in ts:t.join()
        self.assertEqual(len(errors),5);self.assertEqual(len(self.w.state()["notes"]),1)
    def test_routine_persists_and_deduplicates_missed_times(self):
        self.w.act("routines",{"bot_id":3,"title":"Study session","body":"Review graph notes","minutes":60})
        due=self.w.state()["routines"][0]["next_due"]
        self.assertEqual(Workbench(self.db).tick(due+3600),1);self.assertEqual(self.w.tick(due+3600),0)
        self.assertEqual(self.w.state()["actions"][0]["status"],"pending")
        self.assertFalse(self.calls);self.w.act("routine-toggle",{"id":1,"enabled":False})
        self.assertEqual(self.w.tick(due+100000),0)
    def test_routine_catchup_keeps_its_cadence_and_replays_are_noops(self):
        self.w.act("routines",{"bot_id":3,"title":"Weekly review","body":"Read the sample note","minutes":60})
        due=self.w.state()["routines"][0]["next_due"]
        wake=due+3*3600+17
        self.assertEqual(self.w.tick(wake),1)
        self.assertEqual(Workbench(self.db).tick(wake),0)
        state=self.w.state()
        self.assertEqual(state["routines"][0]["next_due"],due+4*3600)
        self.assertGreater(state["routines"][0]["next_due"],wake)
        self.assertEqual([review["status"] for review in state["actions"]],["pending"])
        self.assertEqual(state["notes"],[])
        self.assertEqual(state["jobs"],[])
        self.w.act("routine-toggle",{"id":1,"enabled":True})
        self.assertEqual(self.w.state()["routines"],state["routines"])
        self.assertEqual(self.w.state()["events"],state["events"])
        self.assertEqual(Workbench(self.db).tick(due+4*3600-1),0)
        self.assertEqual(self.w.tick(due+4*3600),1)
        self.assertEqual(self.w.state()["routines"][0]["next_due"],due+5*3600)
        checkpoint=self.w.state()
        self.assertEqual([review["status"] for review in checkpoint["actions"]],["pending","pending"])
        self.assertEqual(checkpoint["notes"],[])
        self.assertEqual(checkpoint["jobs"],[])
        review=checkpoint["actions"][0]["id"]
        self.w.act("decide",{"id":review,"decision":"approve"})
        self.assertEqual([note["body"] for note in self.w.state()["notes"]],["Read the sample note"])
        with self.assertRaises(Problem) as repeated:
            self.w.act("decide",{"id":review,"decision":"approve"})
        self.assertEqual(repeated.exception.status,409)
        self.assertEqual(len(self.w.state()["notes"]),1)

    def test_unknown_actions_and_bad_inputs(self):
        for route,data in [("actions",{"bot_id":1,"kind":"external","title":"Example","body":"A"}),("routines",{"bot_id":1,"title":"X","body":"Y","minutes":0}),("memory",{"bot_id":99,"memory":"unknown"}),("other",{})]:
            with self.assertRaises(Problem):self.w.act(route,data)
    def test_http_real_entry_and_host_guards(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),handler(self.w));p=server.server_port
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        def req(method,route,headers={},data=None):
            c=http.client.HTTPConnection("127.0.0.1",p,timeout=3);c.request(method,route,body=json.dumps(data) if data is not None else None,headers=headers)
            r=c.getresponse();body=r.read();c.close();return r.status,body,r.headers
        try:
            self.assertEqual(req("GET","/api/state")[0],200)
            self.assertEqual(req("GET","/api/state",{"Host":"invalid.test"})[0],403)
            self.models.probe=lambda *_: {"models":[]}
            status,body,_=req("GET","/api/providers/check")
            self.assertEqual(status,200)
            self.assertEqual(json.loads(body)["status"],"model_missing")
            self.assertEqual(req("GET","/api/providers/check",{"Sec-Fetch-Site":"cross-site"})[0],403)
            hdr={"X-Daymark-Request":"1","Content-Type":"application/json","Origin":f"http://127.0.0.1:{p}"}
            self.assertEqual(req("POST","/api/chat",hdr,{"bot_id":1,"provider":"worksheet","text":"One"})[0],200)
            s,body,_=req("POST","/api/chat",hdr,{"bot_id":1,"provider":"openai","text":"Do not upload"})
            self.assertEqual(s,403)
            self.assertEqual(json.loads(body)["code"],"cloud_not_allowed")
            self.assertFalse(self.calls)
            self.assertEqual(req("POST","/api/memory",{**hdr,"Origin":"http://other.test"},{"bot_id":1,"memory":"Test"})[0],403)
            self.assertEqual(req("POST","/api/memory",{"Content-Type":"application/json"},{"bot_id":1,"memory":"Test"})[0],403)
            self.assertEqual(req("GET","/.env")[0],404)
        finally:server.shutdown();server.server_close()
if __name__=="__main__":unittest.main()
