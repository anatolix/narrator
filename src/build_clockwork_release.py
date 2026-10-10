#!/usr/bin/env python3
"""Frozen, resumable Clockwork Rocket audio release; run on the YC VM."""
import fcntl, hashlib, json, os, re, shutil, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

root = Path(sys.argv[1]).resolve()
root.mkdir(parents=True, exist_ok=True)
lock = open(root / "build.lock", "a")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
manifest = json.loads((root / "input-manifest.json").read_text())
out = root / "audio"; out.mkdir(exist_ok=True)
status_path = root / "status.json"
state = {"release": "cr-v1", "phase": "starting", "completed": []}
if status_path.exists():
    state.update(json.loads(status_path.read_text()))
def save(**kw):
    state.update(kw, checked_at=datetime.now(timezone.utc).isoformat())
    p = status_path.with_suffix(".tmp")
    p.write_text(json.dumps(state, ensure_ascii=False, indent=2)); p.replace(status_path)
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1024*1024), b""): h.update(b)
    return h.hexdigest()
def duration(p):
    r = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration",
        "-of","csv=p=0",str(p)], capture_output=True, text=True, timeout=40)
    if r.returncode: raise RuntimeError("ffprobe failed: " + p.name)
    n = float(r.stdout.strip())
    if n <= 0: raise RuntimeError("Empty audio: " + p.name)
    return n
def verify(entry, mp3, srt):
    d = duration(mp3)
    cues = len(re.findall(r"(?m)^\d+\n\d\d:\d\d:\d\d,\d{3} --> ", srt.read_text()))
    if cues != entry["segments"]: raise RuntimeError("Subtitle cue mismatch: " + mp3.name)
    subprocess.run(["ffmpeg","-v","error","-xerror","-nostdin","-i",str(mp3),
        "-f","null","-"], check=True, stdout=subprocess.DEVNULL, timeout=240)
    return {"chapter":entry["chapter"],"duration":d,"cues":cues,
        "files":[{"name":p.name,"size":p.stat().st_size,"sha256":sha(p)}
                 for p in (mp3,srt)]}
try:
    chapters = manifest["chapters"]
    assert len(chapters) == 24
    for entry in chapters:
        src = root / "scripts" / entry["script"]
        if sha(src) != entry["sha256"]: raise RuntimeError("Frozen source changed")
    assert sha(root/"voice_script.py") == manifest["engine_sha256"]
    for entry in chapters:
        ch = entry["chapter"]
        stem = f"clockwork-rocket-v1-ch{ch:02d}"
        mp3, srt = out/(stem+".mp3"), out/(stem+".srt")
        save(phase="synthesizing", current_chapter=ch)
        cached = next((x for x in state["completed"] if x["chapter"] == ch), None)
        if not cached or not mp3.exists() or not srt.exists():
            if shutil.disk_usage(root).free < 350*1024**2:
                raise RuntimeError("Less than 350MiB disk space")
            rc = 1
            for attempt in range(1,4):
                save(attempt=attempt)
                env = dict(os.environ, YANDEX_API_KEY_FILE="/home/ubuntu/api_key",
                    PYTHONUNBUFFERED="1")
                rc = subprocess.run([sys.executable,str(root/"voice_script.py"),
                    str(root/"scripts"/entry["script"]),str(mp3),"--keep-work"],
                    env=env).returncode
                if rc == 0: break
                if attempt < 3: time.sleep(30*attempt)
            if rc: raise RuntimeError("Synthesis failed: part " + str(ch))
        verified = verify(entry, mp3, srt)
        state["completed"] = [x for x in state["completed"] if x["chapter"] != ch] + [verified]
        save()
        print("CHAPTER_DONE", ch, round(verified["duration"],2), flush=True)
    save(phase="synth_done", total_duration=sum(x["duration"] for x in state["completed"]))
    print("ALL_DONE", flush=True)
except Exception as e:
    save(phase="failed", error=type(e).__name__+": "+str(e))
    raise
