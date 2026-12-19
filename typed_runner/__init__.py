"""A durable, single-operator task computer for explicitly approved text transforms.

All inputs are text by value. Three transforms are pure text operations; two optionally
run a fixed private editor on Linux. No general-purpose command or browser interface.
"""
import re
import sqlite3
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from . import desktop

KINDS = {"brief": "Extract a short brief", "followups": "Find explicit follow-ups",
         "digest": "Format a reading digest", **desktop.TASKS}
ACTIVE = ("pending", "queued", "running")
TERMINAL = ("done", "cancelled", "expired", "failed")
MAX_TEXT = 12000
_RETENTION = 7*86400
_LEASE = 30
_RETRY_DELAYS = (5, 20)
_KEY = re.compile(r"[A-Za-z0-9._:-]{8,100}\Z")
_SENTENCE = re.compile(r"(?<=[.!?])\s+|[\r\n]+")
_WORD = re.compile(r"[^\W\d_]{3,}", re.UNICODE)
_STOP = set("the and but that with from this not their they you for are can have has was will our your into should were would said".split())
_ACTION = re.compile(r"(?i)(?:^\s*(?:\[ \]|☐|→)|\b(?:todo|to-do|follow[- ]?up|action item|need(?:s)? to|must|will|please|owner|due|by (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|next))\b)")
_ITEM = re.compile(r"^\s*(?:[-*•]+\s+|\d+[.)]\s+)")

class QueueError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status

def _positive(value):
    return type(value) is int and 1 <= value <= 2**40

def _parts(text):
    return [s for p in _SENTENCE.split(text) if (s := _ITEM.sub("",p.strip()).strip())]

def transform(kind, text):
    """Deterministic, extractive output. These operations do not use a language model."""
    if not isinstance(kind,str) or kind not in KINDS:
        raise QueueError(400,"Unknown work unit.")
    if not isinstance(text,str) or not text.strip() or len(text)>MAX_TEXT or "\0" in text:
        raise QueueError(400,"Supply 1–12,000 characters of text, not a path or an attachment.")
    if kind in desktop.TASKS:
        return desktop.run(kind, text)
    parts = _parts(text)
    if not parts:
        return "There were no text passages to extract."
    if kind == "followups":
        found = [s for s in parts if _ACTION.search(s)]
        return ("Explicit follow-ups\n" + "\n".join("☐ "+s[:420] for s in found[:10])
                if found else "No explicit follow-up language was found. Nothing was scheduled or assigned.")
    if kind == "brief":
        words=[set(w.casefold() for w in _WORD.findall(s)) - _STOP for s in parts]
        freq=Counter(w for row in words for w in row)
        # Keep the lead; select remaining representative sentences, in source order.
        others=sorted(range(1,len(parts)),key=lambda i:(-sum(freq[w] for w in words[i])/max(1,len(words[i])),i))
        selected=sorted([0]+others[:3])
        return "Extracted brief\n" + "\n".join("• "+parts[i][:420] for i in selected)
    return "Reading digest\n" + "\n".join(f"{i}. {s[:420]}" for i,s in enumerate(parts[:12],1)) + (
            f"\n({len(parts)-12} additional passages not included.)" if len(parts)>12 else "")

class TaskQueue:
    def __init__(self,path,clock=time.time):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.clock=clock
        with self._db() as db:
            db.execute("""
            CREATE TABLE IF NOT EXISTS runner_jobs(
              id INTEGER PRIMARY KEY AUTOINCREMENT, bot_id INTEGER NOT NULL, key TEXT NOT NULL,
              kind TEXT NOT NULL, input TEXT NOT NULL, state TEXT NOT NULL,
              created INTEGER NOT NULL, ttl INTEGER NOT NULL, deadline INTEGER NOT NULL,
              attempt INTEGER NOT NULL DEFAULT 0, lease_until INTEGER NOT NULL DEFAULT 0,
              output TEXT, updated INTEGER NOT NULL, ready_at INTEGER NOT NULL DEFAULT 0,
              UNIQUE(bot_id,key));
            """)
            # The immediate transaction serializes startup of application and standalone workers.
            if not any(c["name"]=="ready_at" for c in db.execute("PRAGMA table_info(runner_jobs)")):
                db.execute("ALTER TABLE runner_jobs ADD COLUMN ready_at INTEGER NOT NULL DEFAULT 0")
            db.execute("CREATE INDEX IF NOT EXISTS runner_next ON runner_jobs(state,id)")
            db.execute("CREATE INDEX IF NOT EXISTS runner_scope ON runner_jobs(bot_id,id)")
            db.execute("""
            CREATE TABLE IF NOT EXISTS runner_events(
              id INTEGER PRIMARY KEY,job_id INTEGER NOT NULL REFERENCES runner_jobs(id) ON DELETE CASCADE,
              at INTEGER NOT NULL,event TEXT NOT NULL);
            """)
            db.execute("CREATE INDEX IF NOT EXISTS runner_history ON runner_events(job_id,id)")
            db.execute("CREATE TABLE IF NOT EXISTS runner_presence(role TEXT PRIMARY KEY, seen INTEGER NOT NULL)")
        if self.path.is_file():
            self.path.chmod(0o600)

    @contextmanager
    def _db(self):
        db=sqlite3.connect(self.path,timeout=8,isolation_level=None)
        try:
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally: db.close()

    @staticmethod
    def _event(db,j,now,what):
        db.execute("INSERT INTO runner_events(job_id,at,event) VALUES(?,?,?)",(j,now,what))

    def _housekeep(self,db,now):
        # Expired work must never be approved, dispatched, nor committed on a late response.
        for row in db.execute("SELECT id FROM runner_jobs WHERE state IN ('pending','queued','running') AND deadline<=?",(now,)).fetchall():
            db.execute("UPDATE runner_jobs SET state='expired',updated=?,lease_until=0,ready_at=0 WHERE id=?",(now,row["id"]))
            self._event(db,row["id"],now,"expired")
        for row in db.execute("SELECT id,attempt,lease_until,deadline FROM runner_jobs WHERE state='running' AND lease_until<=?",(now,)).fetchall():
            attempt=row["attempt"]
            ready_at=0
            if 1<=attempt<=len(_RETRY_DELAYS):
                ready_at=row["lease_until"]+_RETRY_DELAYS[attempt-1]
            if 0<ready_at<row["deadline"]:
                state,event="queued","worker lease expired; retry scheduled"
            else:
                state,event="failed","worker lease expired; no retry remains" if not ready_at else "worker lease expired; retry would miss deadline"
                ready_at=0
            db.execute("UPDATE runner_jobs SET state=?,updated=?,lease_until=0,ready_at=? WHERE id=?",(state,now,ready_at,row["id"]))
            self._event(db,row["id"],now,event)
        db.execute("DELETE FROM runner_jobs WHERE state IN ('done','cancelled','expired','failed') AND updated<?",(now-_RETENTION,))

    @staticmethod
    def _present(db,row,history=None):
        if row is None: raise QueueError(404,"Task not found for this teammate.")
        return {"id":row["id"],"bot_id":row["bot_id"],"kind":row["kind"],"text":row["input"],
                "state":row["state"],"created":row["created"],"deadline":row["deadline"],
                "attempt":row["attempt"],"output":row["output"],"retry_at":row["ready_at"] or None,
                "history":history if history is not None else [dict(e) for e in db.execute("SELECT at,event FROM runner_events WHERE job_id=? ORDER BY id",(row["id"],))]}
    def announce_display(self):
        if not desktop.runtime(): return False
        with self._db() as db:
            db.execute("INSERT INTO runner_presence(role,seen) VALUES('private_editor',?) ON CONFLICT(role) DO UPDATE SET seen=excluded.seen",(int(self.clock()),))
        return True

    @staticmethod
    def _recent_editor(db,now):
        return db.execute("SELECT 1 FROM runner_presence WHERE role='private_editor' AND seen BETWEEN ? AND ?",(now-15,now)).fetchone() is not None

    def display_available(self):
        if desktop.runtime(): return True
        with self._db() as db:
            return self._recent_editor(db,int(self.clock()))

    def submit(self,bot_id,kind,text,idempotency_key,ttl=3600):
        if not _positive(bot_id):raise QueueError(400,"Choose a teammate.")
        if not isinstance(kind,str) or kind not in KINDS:raise QueueError(400,"Unsupported task. Choose a listed text operation.")
        if (not isinstance(text,str) or not text.strip() or len(text)>MAX_TEXT or
            any(ord(c)<32 and c not in "\r\n\t" for c in text)):
            raise QueueError(400,"Supply 1–12,000 characters of plain text.")
        if kind in desktop.TASKS:
            try: desktop.validate(text)
            except ValueError as ex: raise QueueError(400,str(ex))
        if not isinstance(idempotency_key,str) or _KEY.fullmatch(idempotency_key) is None:
            raise QueueError(400,"A stable request identifier (8–100 characters) is required.")
        if type(ttl) is not int or not 30<=ttl<=86400:raise QueueError(400,"Task lifetime must be 30 seconds to one day.")
        with self._db() as db:
            now=int(self.clock())
            self._housekeep(db,now)
            found=db.execute("SELECT * FROM runner_jobs WHERE bot_id=? AND key=?",(bot_id,idempotency_key)).fetchone()
            if found:
                if (found["kind"],found["input"],found["ttl"])!=(kind,text,ttl):
                    raise QueueError(409,"This request identifier already refers to different input.")
                return self._present(db,found)
            # A replay returns the durable record even after its worker goes offline.
            # Availability still gates new editor jobs, inside the same transaction.
            if kind in desktop.TASKS and not (desktop.runtime() or self._recent_editor(db,now)):
                raise QueueError(503,"Private editor needs Linux with Xvfb, xauth and Tk. Other local tasks still work.")
            active="state IN ('pending','queued','running')"
            if (db.execute("SELECT COUNT(*) FROM runner_jobs WHERE "+active+" AND bot_id=?",(bot_id,)).fetchone()[0]>=12
                or db.execute("SELECT COUNT(*) FROM runner_jobs WHERE "+active).fetchone()[0]>=96
                or db.execute("SELECT COUNT(*) FROM runner_jobs").fetchone()[0]>=2000):
                raise QueueError(429,"Task capacity reached. Finish or cancel open tasks and retry later.")
            j=db.execute("INSERT INTO runner_jobs(bot_id,key,kind,input,state,created,ttl,deadline,updated) VALUES(?,?,?,?,'pending',?,?,?,?)",
                         (bot_id,idempotency_key,kind,text,now,ttl,now+ttl,now)).lastrowid
            self._event(db,j,now,"submitted for review")
            return self._present(db,db.execute("SELECT * FROM runner_jobs WHERE id=?",(j,)).fetchone())
    def decide(self,bot_id,job_id,decision):
        if not _positive(bot_id) or not _positive(job_id) or decision not in ("approve","cancel"):
            raise QueueError(400,"Invalid task decision.")
        with self._db() as db:
            now=int(self.clock())
            self._housekeep(db,now)
            sel="SELECT * FROM runner_jobs WHERE id=? AND bot_id=?"
            row=db.execute(sel,(job_id,bot_id)).fetchone()
            if row is None:raise QueueError(404,"Task not found for this teammate.")
            state=row["state"]
            if decision=="approve":
                if state!="pending":
                    if state in ("queued","running","done"):return self._present(db,row)
                    raise QueueError(409,"This task cannot be approved.")
                new="queued"
            else:
                if state=="cancelled":return self._present(db,row)
                if state not in ACTIVE:raise QueueError(409,"This task has already finished.")
                new="cancelled"
            db.execute("UPDATE runner_jobs SET state=?,updated=?,lease_until=0,ready_at=0 WHERE id=?",(new,now,job_id))
            self._event(db,job_id,now,"approved by operator" if decision=="approve" else "cancelled by operator")
            return self._present(db,db.execute(sel,(job_id,bot_id)).fetchone())
    def list_for(self,bot_id,limit=20):
        if not _positive(bot_id) or type(limit) is not int or not 1<=limit<=50:raise QueueError(400,"Invalid task listing.")
        with self._db() as db:
            self._housekeep(db,int(self.clock()))
            return [self._present(db,r) for r in db.execute("SELECT * FROM runner_jobs WHERE bot_id=? ORDER BY id DESC LIMIT ?",(bot_id,limit))]
    def list_recent(self,limit=50):
        """Latest tasks for the authenticated single owner, across all their teammates."""
        if type(limit) is not int or not 1<=limit<=100:raise QueueError(400,"Invalid task listing.")
        with self._db() as db:
            self._housekeep(db,int(self.clock()))
            rows=db.execute("SELECT * FROM runner_jobs ORDER BY id DESC LIMIT ?",(limit,)).fetchall()
            return self._present_many(db,rows)
    def list_for_dashboard(self,terminal_limit=50):
        """Return all active tasks (queue capped) plus recent terminal history."""
        if type(terminal_limit) is not int or not 0<=terminal_limit<=50:
            raise QueueError(400,"Invalid task listing.")
        with self._db() as db:
            self._housekeep(db,int(self.clock()))
            rows=db.execute("""
                SELECT * FROM runner_jobs WHERE state IN (?,?,?)
                UNION ALL
                SELECT * FROM (SELECT * FROM runner_jobs WHERE state IN (?,?,?,?) ORDER BY id DESC LIMIT ?)
                ORDER BY id DESC
                """,(*ACTIVE,*TERMINAL,terminal_limit)).fetchall()
            return self._present_many(db,rows)
    def _present_many(self,db,rows):
        # A single bounded history query takes the same snapshot as the task list.
        if not rows:return []
        history={r["id"]:[] for r in rows}
        slots=",".join("?" for _ in rows)
        for event in db.execute("SELECT job_id,at,event FROM runner_events WHERE job_id IN ("+slots+") ORDER BY id",tuple(history)):
            history[event["job_id"]].append({"at":event["at"],"event":event["event"]})
        return [self._present(db,r,history[r["id"]]) for r in rows]
    def _claim(self,display_only=False):
        with self._db() as db:
            now=int(self.clock())
            self._housekeep(db,now)
            available=tuple(KINDS) if desktop.runtime() else tuple(k for k in KINDS if k not in desktop.TASKS)
            if display_only: available=tuple(k for k in available if k in desktop.TASKS)
            if not available: return None
            slots=",".join("?" for _ in available)
            row=db.execute(f"SELECT id,kind,input,attempt FROM runner_jobs WHERE state='queued' AND ready_at<=? AND kind IN ({slots}) ORDER BY id LIMIT 1",(now,*available)).fetchone()
            if row is None:return None
            i=row["id"];n=row["attempt"]+1
            db.execute("UPDATE runner_jobs SET state='running',attempt=?,updated=?,lease_until=?,ready_at=0 WHERE id=?",(n,now,now+_LEASE,i))
            self._event(db,i,now,"worker started")
            return i,n,row["kind"],row["input"]
    def _finish(self,job_id,attempt,output,error=False):
        with self._db() as db:
            now=int(self.clock())
            self._housekeep(db,now)
            row=db.execute("SELECT * FROM runner_jobs WHERE id=?",(job_id,)).fetchone()
            if row is None or row["state"]!="running" or row["attempt"]!=attempt:return None
            db.execute("UPDATE runner_jobs SET state=?,output=?,updated=?,lease_until=0 WHERE id=?",
                       ("failed" if error else "done",None if error else output[:5600],now,job_id))
            self._event(db,job_id,now,"worker failed" if error else "result ready")
            return self._present(db,db.execute("SELECT * FROM runner_jobs WHERE id=?",(job_id,)).fetchone())
    def run_one(self,display_only=False):
        item=self._claim(display_only=True) if display_only else self._claim()
        if item is None:return None
        i,n,kind,source=item
        try: result=transform(kind,source)
        except Exception: return self._finish(i,n,None,True)
        return self._finish(i,n,result)
