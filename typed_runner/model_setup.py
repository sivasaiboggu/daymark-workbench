"""One explicit, fixed-model download via the user's own Ollama service."""
import json
import threading
import time
import urllib.request


class LocalDownload:
    def __init__(self, endpoint, tag, eligible, transport=None):
        self.endpoint, self.tag, self.eligible = endpoint, tag, eligible
        self.transport = transport or self._transfer
        self.lock = threading.Lock()
        self.state = {"state":"idle"}

    def report(self):
        with self.lock:
            return {**self.state,"available":self.eligible}

    def start(self):
        with self.lock:
            if not self.eligible: return False
            if self.state["state"] in ("downloading","downloaded"): return True
            self.state={"state":"downloading"}
        threading.Thread(target=self._work,daemon=True).start()
        return True

    def _progress(self, done, total):
        if type(done) is int and type(total) is int and 0<=done<=total and total>0:
            with self.lock:
                self.state={"state":"downloading","layer_bytes":done,"layer_total":total}

    def _work(self):
        try:
            self.transport(self.endpoint,self.tag,self._progress)
            new={"state":"downloaded"}
        except Exception:
            new={"state":"failed"}
        with self.lock: self.state=new

    @staticmethod
    def _transfer(endpoint, tag, progress):
        # Only the admin-configured local service receives this fixed tag. No text or secrets.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl): return None
        req=urllib.request.Request(endpoint+"/api/pull",data=json.dumps({"model":tag,"stream":True}).encode(),
                headers={"Content-Type":"application/json"},method="POST")
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        until=time.monotonic()+1800
        with opener.open(req,timeout=60) as response:
            while time.monotonic()<until:
                line=response.readline(8193)
                if not line or len(line)>8192:break
                record=json.loads(line)
                if not isinstance(record,dict) or record.get("error"):break
                if record.get("status")=="success":return
                progress(record.get("completed"),record.get("total"))
        raise ValueError("Incomplete local pull")
