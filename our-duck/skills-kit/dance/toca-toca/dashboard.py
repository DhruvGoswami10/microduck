"""Local screen for previewing and starting the Toca Toca routine."""

import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import signal
import subprocess
import sys
import threading
import webbrowser


ROOT = Path(__file__).resolve().parent
VIDEO = ROOT / "preview.mp4"
PREVIEW_CHECK = ROOT / "preview-check.json"
ROUTINE = ROOT / "choreography.py"
RUNNER = ROOT / "run_live.py"


def preview_verified():
    try:
        check = json.loads(PREVIEW_CHECK.read_text(encoding="utf-8"))
        return (VIDEO.stat().st_size > 0
                and check.get("passed") is True
                and check.get("choreography_sha256") == hashlib.sha256(ROUTINE.read_bytes()).hexdigest())
    except (OSError, ValueError):
        return False


class Dance:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.phase = "idle"
        self.message = ""
        self.stopping = False

    def status(self):
        with self.lock:
            ready = preview_verified()
            return {"phase": self.phase, "message": self.message,
                    "preview_ready": ready, "live_ready": ready and RUNNER.is_file()}

    def start(self):
        with self.lock:
            if self.process is not None:
                return "A dance is already in progress."
            if not preview_verified() or not RUNNER.is_file():
                return "The preview and live controller must be ready before starting."
            try:
                process = subprocess.Popen(
                    [sys.executable, "-u", str(RUNNER)], cwd=ROOT,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                )
            except OSError as error:
                return f"Could not start the dance controller. {error}"
            self.process = process
            self.stopping = False
            self.phase, self.message = "waiting", "Checking the duck."
            threading.Thread(target=self.monitor, args=(process,), daemon=True).start()
            return None

    def stop(self):
        with self.lock:
            process = self.process
            if process is not None and not self.stopping:
                self.stopping = True
                self.message = "Stopping and returning to Stand."
                if process.poll() is None:
                    process.terminate()
            return process

    def monitor(self, process):
        with process.stdout:
            for line in process.stdout:
                line = line.strip()
                if not line:
                    continue
                with self.lock:
                    if not self.stopping:
                        self.message = line[:450]
                        if self.phase == "waiting" and line.lower().startswith(("dancing", "dance started")):
                            self.phase = "running"
        code = process.wait()
        with self.lock:
            self.process = None
            if self.stopping:
                restored = code in (0, 130)
                self.phase = "idle" if restored else "error"
                self.message = ("Stopped and returned to Stand." if restored else
                                "Stop requested. Check the duck is standing still.")
            elif code == 0:
                self.phase = "complete"
            else:
                self.phase = "error"


class Dashboard(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, data, kind, status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def reply_json(self, data, status=200):
        self.reply(json.dumps(data).encode(), "application/json", status)

    def host_ok(self):
        return self.headers.get("Host") == self.server.host

    def do_GET(self):
        if not self.host_ok():
            self.send_error(403)
        elif self.path == "/":
            page = (ROOT / "dashboard.html").read_text(encoding="utf-8")
            self.reply(page.replace("__DANCE_TOKEN__", self.server.token).encode(), "text/html; charset=utf-8")
        elif self.path == "/status":
            self.reply_json(self.server.dance.status())
        elif self.path.split("?", 1)[0] == "/preview.mp4":
            self.serve_preview()
        else:
            self.send_error(404)

    def do_POST(self):
        token = self.headers.get("X-Dance-Token", "")
        if (not self.host_ok() or self.headers.get("Origin") != self.server.origin
                or not secrets.compare_digest(token, self.server.token)):
            self.send_error(403)
            return
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or len(length) > 2 or not 0 < int(length) <= 16:
            self.send_error(400)
            return
        try:
            body = json.loads(self.rfile.read(int(length)))
        except ValueError:
            self.send_error(400)
            return
        if body != {}:
            self.send_error(400)
            return
        if self.path == "/start":
            error = self.server.dance.start()
            if error:
                self.reply_json({"error": error}, 409)
                return
        elif self.path == "/stop":
            self.server.dance.stop()
        else:
            self.send_error(404)
            return
        self.reply_json(self.server.dance.status())

    def serve_preview(self):
        if not preview_verified():
            self.send_error(404)
            return
        total = VIDEO.stat().st_size
        start, end, status = 0, total - 1, 200
        requested = self.headers.get("Range")
        if requested is not None:
            match = re.fullmatch(r"bytes=(\d{0,16})-(\d{0,16})", requested)
            if not match or not any(match.groups()):
                self.send_error(416)
                return
            first, last = match.groups()
            if first:
                start = int(first)
                end = min(end, int(last)) if last else end
            else:
                start = max(0, total - int(last))
            if start > end:
                self.send_error(416)
                return
            status = 206
        self.send_response(status)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        remaining = end - start + 1
        self.send_header("Content-Length", str(remaining))
        if requested is not None:
            self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
        self.end_headers()
        try:
            with VIDEO.open("rb") as video:
                video.seek(start)
                while remaining and (chunk := video.read(min(remaining, 65536))):
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8768)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Dashboard) as server:
        server.host = f"127.0.0.1:{server.server_port}"
        server.origin = f"http://{server.host}"
        server.token = secrets.token_urlsafe(32)
        server.dance = Dance()
        print(server.origin, flush=True)
        if args.open:
            webbrowser.open(server.origin)
        signal.signal(signal.SIGTERM, signal.default_int_handler)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            process = server.dance.stop()
            if process:
                try:
                    process.wait(timeout=7)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    main()
