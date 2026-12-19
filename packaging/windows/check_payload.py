"""Check extracted EXE files and smoke the delivered app offline (host Python)."""
import argparse,hashlib,http.client,json,os,socket,struct,subprocess,sys,tempfile,time,zipfile
from pathlib import Path
def call(port,path,post=None,headers=None):
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=3)
    try:
        c.request("GET" if post is None else "POST",path,None if post is None else json.dumps(post),{"Content-Type":"application/json","X-Daymark-Request":"1",**(headers or {})})
        r=c.getresponse();return r.status,r.read()
    finally:c.close()
def smoke(app):
    with tempfile.TemporaryDirectory() as data:
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        args=[sys.executable,"-B",str(app/"launcher.py"),"--no-browser","--port",str(port),"--data",data]
        def start():
            p=subprocess.Popen(args,env={**os.environ,"DAYMARK_CONTAINER":"1"},stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            for _ in range(100):
                if p.poll() is not None:break
                try:
                    if call(port,"/")[0]==200:return p
                except OSError:pass
                time.sleep(.05)
            p.terminate();raise RuntimeError(p.communicate(3))
        p=start()
        try:
            for file in ["/","/app.js","/style.css","/favicon.svg"]:assert call(port,file)[0]==200
            state=lambda:json.loads(call(port,"/api/state")[1])
            assert len(state()["bots"])==3
            assert call(port,"/api/state",headers={"Host":"outside.invalid"})[0]==403
            assert call(port,"/api/chat",{"bot_id":1,"provider":"worksheet","text":"Prepare tea"})[0]==200
            assert "no AI model used" in state()["messages"][-1]["content"]
            job=json.loads(call(port,"/api/jobs",{"bot_id":1,"kind":"brief","text":"A locally supplied sentence about trays.","idempotency_key":"desktop-smoke-001"})[1])["job"]
            assert job["status"]=="pending"
            assert call(port,"/api/job-decision",{"bot_id":1,"id":job["id"],"decision":"approve"})[0]==200
            for _ in range(80):
                if state()["jobs"][0]["status"]=="done":break
                time.sleep(.1)
            else:raise AssertionError("Approved local job never finished")
            collision=subprocess.run([*args[:-1],data+"/unused"],capture_output=True,timeout=6)
            assert collision.returncode==1 and not (Path(data)/"unused").exists()
        finally:p.terminate();p.wait(5)
        # Windows may reserve the old TCP port in TIME_WAIT. On the actual
        # desktop the default launcher picks a free loopback port automatically.
        if os.name=="nt":
            with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
            args[args.index("--port")+1]=str(port)
        p=start()
        try:assert state()["messages"][-1]["role"]=="assistant" and state()["jobs"][0]["status"]=="done"
        finally:p.terminate();p.wait(5)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ["extracted","dist","source-zip","runtime"]:p.add_argument("--"+name,required=True,type=Path)
    a=p.parse_args();d=a.extracted.resolve();rows=(a.dist/"installed-manifest.sha256").read_text().splitlines()
    for row in rows:
        digest,f=row.split("  ");assert hashlib.sha256((d/f).read_bytes()).hexdigest()==digest,f
    print(f"{len(rows)} installed payload file hashes OK.")
    with zipfile.ZipFile(a.source_zip) as z:
        names=[p for p in (d/"app").rglob("*") if p.is_file() and p.name!="launcher.py" and "__pycache__" not in p.parts]
        for p in names:assert z.read("daymark-workbench/"+p.relative_to(d/"app").as_posix())==p.read_bytes()
        print(f"{len(names)} original shipped app and asset files equal the release source.")
    with zipfile.ZipFile(a.runtime) as z:
        for name in z.namelist():
            if name!="python314._pth":assert (d/"runtime"/name).read_bytes()==z.read(name)
        assert set(p.name for p in (d/"runtime").iterdir())==set(z.namelist())
        print(f"{len(z.namelist())-1} original runtime files equal PSF package; only ._pth changed.")
    def machine(exe):
        b=exe.read_bytes();hdr=struct.unpack_from("<I",b,0x3c)[0]
        assert b[hdr:hdr+4]==b"PE\0\0",exe
        return struct.unpack_from("<H",b,hdr+4)[0]
    setup=a.dist/"Daymark-Workbench-0.2.0-Windows-x64-Setup.exe"
    assert machine(setup)==0x014C,setup
    for f in ("python.exe","python314.dll","_sqlite3.pyd","sqlite3.dll"):
        assert machine(d/"runtime"/f)==0x8664, f
    print("Standard x86 setup stub; interpreter, CPython and SQLite are native PE AMD64.")
    smoke(d/"app")
    print("Extracted app passed: page/assets, actors, host rejection, worksheet, approvals, execution, port collision, immediate relaunch and SQLite persistence.")
if __name__=="__main__":main()
