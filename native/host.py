#!/usr/bin/env python3
import datetime as dt
import fcntl
import ipaddress
import json
import os
import secrets
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

# Desktop browsers may not inherit the user's interactive shell PATH.
os.environ["PATH"] = os.pathsep.join((os.environ.get("PATH") or os.defpath,
                                     str(Path.home() / ".local/bin"), "/usr/local/bin"))

VERSION = "0.2.0"  # Legacy wire protocol; existing 0.2.x add-ons depend on this value.
RELEASE = "0.3.2"
ROOT = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "universal-media-downloader"
JOBS = ROOT / "jobs"
PREVIEWS = ROOT / "previews"
FOLDER = Path.home() / "Downloads/UniversalMediaDownloader"
ACTIVE = {"queued", "preparing", "downloading", "processing"}
FORMATS = {"mp4", "mkv", "mp3"}
MAX_REQUEST = 65536

def init():
    for p in (JOBS, PREVIEWS):
        p.mkdir(parents=True, exist_ok=True, mode=0o700)

def now():
    return time.time()

def read_state(path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError, OSError):
        return None

def save(path, obj):
    temp = path.with_name(path.name + "." + secrets.token_hex(5) + ".tmp")
    with temp.open("w") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.chmod(temp, 0o600)
    os.replace(temp, path)

def update(path, **changes):
    obj = read_state(path) or {}
    obj.update(changes, updated=now())
    save(path, obj)
    return obj

def validate_url(value):
    if not isinstance(value, str) or len(value.encode("utf-8")) > 4096 or any(ord(c) < 32 for c in value):
        raise ValueError("Enter a valid public media URL.")
    u = urlsplit(value.strip())
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise ValueError("Enter a public HTTP(S) media URL.")
    host = u.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith((".local", ".localhost", ".internal")) or "." not in host and ":" not in host:
        raise ValueError("Local network addresses are not supported.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if not address.is_global:
            raise ValueError("Local network addresses are not supported.")
    return value.strip()

def dependency(name):
    value = shutil.which(name)
    if not value:
        raise ValueError(f"{name} is missing. Install it using your distribution's package manager; see the backend README.")
    return value

def tidy(value, limit=320):
    return " ".join(str(value or "").split())[:limit]

def safe_thumb(value):
    try:
        u = urlsplit(value or "")
        if u.scheme == "https" and u.hostname and not u.username and not u.password:
            return value[:2048]
    except (ValueError, TypeError):
        pass
    return ""

def platform(url):
    host = (urlsplit(url).hostname or "").lower()
    for domain, label in [("tiktok.com","TikTok"),("instagram.com","Instagram"),("youtube.com","YouTube"),("youtu.be","YouTube"),("facebook.com","Facebook"),("fb.watch","Facebook"),("x.com","X"),("twitter.com","X"),("reddit.com","Reddit"),("vimeo.com","Vimeo"),("twitch.tv","Twitch"),("snapchat.com","Snapchat")]:
        if host == domain or host.endswith("." + domain):
            return label
    return host

def metadata(data, url):
    if data.get("_type") in ("playlist", "multi_video"):
        raise ValueError("Open a single video instead of a playlist or collection.")
    formats = data.get("formats") or []
    heights = set()
    for f in formats:
        h = f.get("height")
        if isinstance(h, int) and 0 < h <= 10000 and f.get("vcodec") not in (None, "none") and not f.get("has_drm"):
            heights.add(h)
    return {"title": tidy(data.get("title"), 240) or "Untitled media",
            "creator": tidy(data.get("uploader") or data.get("channel") or data.get("creator"), 120),
            "thumbnail": safe_thumb(data.get("thumbnail")), "platform": platform(url),
            "duration": data.get("duration") if isinstance(data.get("duration"), (int, float)) else None,
            "heights": sorted(heights, reverse=True)[:24],
            "containers": sorted({tidy(f.get("ext"), 12).upper() for f in formats if f.get("ext") and not f.get("has_drm")})[:12]}

def base_args():
    return [dependency("yt-dlp"), "--ignore-config", "--no-playlist", "--playlist-items", "1", "--no-color",
            "--socket-timeout", "20", "--retries", "3", "--no-warnings"]

def friendly_error(message):
    s = tidy(message, 500)
    low = s.lower()
    if "sign in" in low or "login" in low or "cookies" in low or "private video" in low:
        return "This media requires login or is private. Only accessible, authorized public media is supported."
    if "requested format" in low or "no video formats" in low:
        return "This quality or format is unavailable. Try Best available or a lower resolution."
    if "unsupported url" in low:
        return "This URL is not supported by the installed yt-dlp version."
    if "429" in low:
        return "The website is rate-limiting requests. Try again later."
    if "403" in low or "forbidden" in low:
        return "The website refused access (403). Try another public URL or update yt-dlp."
    if "drm" in low:
        return "Protected media is not supported."
    return s or "The download could not finish. View the log for details."

def worker_preview(path, state):
    url = state["url"]
    update(path, status="preparing", worker_pid=os.getpid())
    try:
        p = subprocess.run(base_args() + ["--dump-single-json", "--skip-download", "--", url],
                           capture_output=True, text=True, errors="replace", timeout=65)
        if p.returncode:
            raise ValueError(friendly_error(p.stderr))
        obj = json.loads(p.stdout)
        update(path, status="completed", metadata=metadata(obj, url))
    except subprocess.TimeoutExpired:
        update(path, status="failed", error="Media lookup timed out. You can retry or choose Best available.")
    except Exception as e:
        update(path, status="failed", error=friendly_error(str(e)))

def make_filename():
    # Local PC date and time, with a nine-digit cryptographically random serial.
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    while True:
        stem = f"{stamp}_{100000000 + secrets.randbelow(900000000)}"
        if not any(FOLDER.glob(stem + ".*")) and not any(
            (read_state(p) or {}).get("stem") == stem for p in JOBS.glob("*.json")
        ):
            return stem

def number(x):
    try:
        value = float(x)
        return value if 0 <= value < 1e16 else None
    except (ValueError, TypeError):
        return None

def download_args(state):
    fmt, quality = state["format"], state["quality"]
    args = base_args() + ["--no-overwrites", "--newline", "--progress", "--progress-delta", "0.5",
                         "--no-simulate", "-P", str(FOLDER), "-o", state["stem"] + ".%(ext)s",
                         "--progress-template", "download:UMD_PROGRESS\t%(progress.status)s\t%(progress.downloaded_bytes)s\t%(progress.total_bytes,progress.total_bytes_estimate)s\t%(progress.speed)s\t%(progress.eta)s\t%(info.format_id)s",
                         "--progress-template", "postprocess:UMD_PROCESS",
                         "--print", "before_dl:UMD_META\t%(title)j\t%(uploader,channel,creator)j",
                         "--print", "after_move:UMD_FILE\t%(filepath)j"]
    if fmt == "mp3":
        args += ["-x", "--audio-format", "mp3"]
    else:
        limit = "" if quality == "best" else f"[height<={quality}]"
        # Preserve the proven original selection and remux behavior.
        args += ["-f", f"bv*{limit}+ba/b{limit}", "--merge-output-format", fmt, "--remux-video", fmt]
    return args + ["--", state["url"]]

def worker_download(path, state):
    update(path, status="preparing", worker_pid=os.getpid())
    logpath = JOBS / (state["id"] + ".log")
    last_error = ""
    final_file = None
    try:
        FOLDER.mkdir(parents=True, exist_ok=True)
        with logpath.open("w", encoding="utf-8") as log:
            p = subprocess.Popen(download_args(state), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, errors="replace", bufsize=1)
            assert p.stdout is not None
            for line in p.stdout:
                log.write(line)
                log.flush()
                line = line.rstrip("\r\n")
                if line.startswith("UMD_PROGRESS\t"):
                    parts = line.split("\t")
                    if len(parts) == 7:
                        _, status, downloaded, total, speed, eta, stream = parts
                        d, t = number(downloaded), number(total)
                        percent = min(100, d / t * 100) if d is not None and t else None
                        update(path, status="downloading", percent=percent, downloaded=d, total=t,
                               speed=number(speed), eta=number(eta), stream=tidy(stream, 40),
                               stream_done=status == "finished")
                elif line.startswith("UMD_PROCESS"):
                    update(path, status="processing", speed=None, eta=None, percent=None)
                elif line.startswith("UMD_META\t"):
                    try:
                        _, title, creator = line.split("\t", 2)
                        update(path, title=tidy(json.loads(title), 240), creator=tidy(json.loads(creator), 120))
                    except (ValueError, TypeError):
                        pass
                elif line.startswith("UMD_FILE\t"):
                    try:
                        f = Path(json.loads(line.split("\t", 1)[1])).resolve()
                        if f.parent == FOLDER.resolve() and f.name.startswith(state["stem"] + ".") and f.is_file():
                            final_file = f
                    except (ValueError, TypeError, OSError):
                        pass
                elif "ERROR:" in line or "Error:" in line:
                    last_error = line
            rc = p.wait()
        if rc == 0 and final_file:
            update(path, status="completed", percent=100, file=str(final_file), size=final_file.stat().st_size,
                   speed=None, eta=None, finished=now())
        else:
            update(path, status="failed", error=friendly_error(last_error or ("No completed file was reported. Check the log." if rc == 0 else f"yt-dlp exited with code {rc}.")),
                   speed=None, eta=None, finished=now())
    except Exception as e:
        update(path, status="failed", error=friendly_error(str(e)), speed=None, eta=None, finished=now())

def job_path(directory, ident):
    if not isinstance(ident, str) or len(ident) != 24 or any(c not in "0123456789abcdef" for c in ident):
        raise ValueError("Invalid job ID.")
    return directory / (ident + ".json")

def checked_state(path):
    state = read_state(path)
    if not state:
        raise ValueError("Job not found.")
    if state.get("status") in ACTIVE and now() - state.get("updated", 0) > 12:
        pid = state.get("worker_pid")
        try:
            cmd = Path(f"/proc/{int(pid)}/cmdline").read_bytes().split(b"\0")
            alive = state["id"].encode() in cmd and b"--worker" in cmd
        except (OSError, TypeError, ValueError):
            alive = False
        if not alive:
            state = update(path, status="failed", error="The previous session ended before this job finished.", finished=now())
    return state

def start_worker(directory, kind, state):
    ident = secrets.token_hex(12)
    path = job_path(directory, ident)
    state.update(id=ident, status="queued", created=now(), updated=now())
    save(path, state)
    try:
        # The worker runs independently of Opera and the native messaging host.
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--worker", kind, ident],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, close_fds=True)
    except OSError as e:
        update(path, status="failed", error=str(e))
        raise
    return state

def list_jobs():
    states = []
    for path in JOBS.glob("*.json"):
        try:
            states.append(checked_state(path))
        except ValueError:
            pass
    states.sort(key=lambda x: x.get("created", 0), reverse=True)
    # Keep active jobs visible even if history is long.
    active = [s for s in states if s.get("status") in ACTIVE]
    recent = [s for s in states if s.get("status") not in ACTIVE][:100]
    return sorted(active + recent, key=lambda x: x.get("created", 0), reverse=True)

def open_path(path, directory):
    p = Path(path).resolve()
    if p != directory.resolve() and directory.resolve() not in p.parents:
        raise ValueError("File is outside the allowed download directory.")
    if not p.exists():
        raise ValueError("This file is no longer on disk.")
    subprocess.Popen([dependency("xdg-open"), str(p)], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

def dispatch(req):
    if not isinstance(req, dict):
        raise ValueError("Invalid request.")
    action = req.get("action")
    if action == "ping":
        return {"version": VERSION, "release": RELEASE, "ready": bool(shutil.which("yt-dlp") and shutil.which("ffmpeg")),
                "folder": str(FOLDER), "missing": [x for x in ("yt-dlp", "ffmpeg") if not shutil.which(x)]}
    if action == "list":
        states = list_jobs()
        # Chromium limits native host responses to 1 MiB.
        while states and len(json.dumps(states, ensure_ascii=False).encode()) > 900000:
            states.pop()
        return {"jobs": states}
    if action == "inspect":
        url = validate_url(req.get("url"))
        dependency("yt-dlp")
        # Reuse an active lookup for the same URL rather than duplicating requests.
        for p in PREVIEWS.glob("*.json"):
            old = read_state(p)
            if old and now() - old.get("updated", 0) > 86400:
                p.unlink(missing_ok=True)
            elif old and old.get("url") == url:
                current = checked_state(p)
                if current.get("status") in ACTIVE or current.get("status") == "completed" and now() - current["updated"] < 300:
                    return {"preview": current}
        return {"preview": start_worker(PREVIEWS, "preview", {"url": url})}
    if action == "preview":
        return {"preview": checked_state(job_path(PREVIEWS, req.get("id")))}
    if action == "download":
        url = validate_url(req.get("url"))
        fmt, quality = req.get("format"), req.get("quality")
        if not isinstance(fmt, str) or fmt not in FORMATS or not isinstance(quality, str) or (quality != "best" and (not quality.isdigit() or not 1 <= int(quality) <= 10000)):
            raise ValueError("Invalid download options.")
        dependency("yt-dlp")
        dependency("ffmpeg")
        meta = {}
        if req.get("preview_id"):
            preview = read_state(job_path(PREVIEWS, req["preview_id"]))
            if preview and preview.get("url") == url and preview.get("status") == "completed":
                meta = preview.get("metadata", {})
        with (ROOT / "start.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if sum(s.get("status") in ACTIVE for s in list_jobs()) >= 3:
                raise ValueError("Three downloads are already running. Wait for one to finish.")
            FOLDER.mkdir(parents=True, exist_ok=True)
            state = {"url": url, "format": fmt, "quality": quality, "stem": make_filename(),
                     "platform": platform(url), "title": meta.get("title") or "Media download",
                     "creator": meta.get("creator", ""), "thumbnail": meta.get("thumbnail", ""),
                     "percent": None}
            return {"job": start_worker(JOBS, "download", state)}
    if action == "open_folder":
        FOLDER.mkdir(parents=True, exist_ok=True)
        open_path(FOLDER, FOLDER)
        return {}
    if action in ("open_file", "open_log"):
        state = checked_state(job_path(JOBS, req.get("id")))
        if action == "open_file":
            if state.get("status") != "completed" or not state.get("file"):
                raise ValueError("The completed file is not available.")
            open_path(state["file"], FOLDER)
        else:
            open_path(JOBS / (state["id"] + ".log"), JOBS)
        return {}
    if action == "clear_history":
        for p in JOBS.glob("*.json"):
            s = checked_state(p)
            if s.get("status") not in ACTIVE:
                p.unlink(missing_ok=True)
                (JOBS / (s["id"] + ".log")).unlink(missing_ok=True)
        return {}
    raise ValueError("Unknown action. Reload the extension after updating.")

def read_exact(n):
    data = sys.stdin.buffer.read(n)
    if len(data) != n:
        raise ValueError("Incomplete native message.")
    return data

def main():
    init()
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        kind, ident = sys.argv[2:]
        if kind not in ("preview", "download"):
            return
        path = job_path(PREVIEWS if kind == "preview" else JOBS, ident)
        state = read_state(path)
        if state:
            (worker_preview if kind == "preview" else worker_download)(path, state)
        return
    try:
        length = struct.unpack("=I", read_exact(4))[0]
        if length > MAX_REQUEST:
            raise ValueError("Request too large.")
        req = json.loads(read_exact(length))
        result = {"ok": True, **dispatch(req)}
    except Exception as e:
        result = {"ok": False, "error": str(e)[:800]}
    data = json.dumps(result, ensure_ascii=False).encode()
    sys.stdout.buffer.write(struct.pack("=I", len(data)) + data)
    sys.stdout.buffer.flush()

if __name__ == "__main__":
    main()
