"""Daymark's allowlisted window tasks. Never connect to an operator's display."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TASKS = {
    "desktop-list": "Create a checklist in the private editor",
    "desktop-order": "Alphabetize lines in the private editor",
}


def runtime():
    if not sys.platform.startswith("linux") or importlib.util.find_spec("tkinter") is None:
        return None
    tools = [shutil.which(s) for s in ("xvfb-run", "Xvfb", "xauth")]
    return tools[0] if all(tools) else None


def validate(source):
    if not isinstance(source, str):
        raise ValueError("Enter one item per line.")
    lines = [line.strip() for line in source.splitlines() if line.strip()]
    if not lines or len(lines) > 24 or any(len(line) > 100 for line in lines):
        raise ValueError("Use 1–24 nonempty lines, up to 100 characters per line.")
    return lines


def run(kind, source):
    if kind not in TASKS:
        raise ValueError("Unknown private editor operation.")
    validate(source)
    launcher = runtime()
    if not launcher:
        raise RuntimeError("The private Linux display worker is unavailable.")
    with tempfile.TemporaryDirectory(prefix="daymark-screen-") as private:
        # No operator DISPLAY, home, API key, DB path or session bus in the child.
        # xvfb-run creates a fresh Xauthority cookie and disables TCP connections.
        env = {"HOME":private, "TMPDIR":private, "LANG":"C.UTF-8",
               "PATH":os.pathsep.join((str(Path(launcher).parent),os.defpath))}
        args = [launcher, "--auto-servernum", "--server-args=-screen 0 900x560x24 -nolisten tcp",
                sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--guest"]
        # A process group lets a blocked Tk or X server be torn down together.
        import signal
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              cwd=private, env=env, start_new_session=True) as worker:
            try:
                out, _ = worker.communicate(json.dumps([kind,source],ensure_ascii=False).encode("utf-8"),timeout=12)
            except subprocess.TimeoutExpired:
                try: os.killpg(worker.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                worker.communicate()
                raise RuntimeError("The private display timed out.") from None
        if worker.returncode or len(out) > 32768:
            raise RuntimeError("The private editor did not finish.")
        result = json.loads(out)
        if (not isinstance(result,dict) or result.get("steps")!=["opened", "entered", "applied", "read_back"] or
                not isinstance(result.get("document"), str) or len(result["document"])>3000):
            raise RuntimeError("The private editor returned an incomplete document.")
        return result["document"]


def guest():
    import tkinter as tk
    kind, source = json.loads(sys.stdin.buffer.read(65536))
    if kind not in TASKS:
        raise ValueError("Unknown operation.")
    lines = validate(source)
    root = tk.Tk(className="DaymarkPrivateEditor")
    try:
        root.title("Daymark · private editor")
        root.geometry("780x440+20+20")
        window=tk.Frame(root)
        window.pack(fill="both",expand=True)
        editor=tk.Text(window,wrap="word",exportselection=False)
        editor.pack(fill="both",expand=True)
        trace=["opened"]
        def apply():
            entered=editor.get("1.0","end-1c").splitlines()
            revised=(["☐ "+line for line in entered] if kind=="desktop-list"
                     else sorted(entered,key=str.casefold))
            editor.delete("1.0","end");editor.insert("1.0","\n".join(revised))
            trace.append("applied")
        button=tk.Button(window,text=TASKS[kind],command=apply);button.pack()
        root.update()
        if not root.winfo_ismapped(): raise RuntimeError("No virtual window")
        editor.focus_set()
        editor.insert("1.0","\n".join(lines))
        trace.append("entered")
        button.invoke();root.update_idletasks()
        document=editor.get("1.0","end-1c");trace.append("read_back")
        sys.stdout.buffer.write(json.dumps({"steps":trace,"document":document}).encode())
    finally:
        root.destroy()


if __name__=="__main__" and sys.argv[1:]==["--guest"]:
    guest()
