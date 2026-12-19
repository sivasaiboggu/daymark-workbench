"""Optional separate worker process; no sockets, cloud credentials, or remote control."""
import argparse
import json
import signal
import threading
from pathlib import Path
from . import TaskQueue

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True,help="Same local Linux filesystem and runner database as the workbench")
    p.add_argument("--once",action="store_true",help="Process at most one approved job, then exit")
    p.add_argument("--interval",type=int,default=3,choices=range(1,61),metavar="SECONDS")
    opts=p.parse_args()
    stop=threading.Event()
    signal.signal(signal.SIGINT,lambda *_:stop.set())
    signal.signal(signal.SIGTERM,lambda *_:stop.set())
    q=TaskQueue(opts.db)
    while not stop.is_set():
        job=q.run_one()
        if job:
            print(json.dumps({"id":job["id"],"state":job["state"],"attempt":job["attempt"]}),flush=True)
        if opts.once: break
        if job is None: stop.wait(opts.interval)

if __name__=="__main__":main()
