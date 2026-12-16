"""Small local HTTP server for the drawing map.

The server runs in its own process (Blender add-ons must not use threads):

    python -I mapserver.py <session dir>

It only listens on 127.0.0.1, serves <session dir>/page.html and writes the
drawn area (or a cancel) to <session dir>/message.json. Blender starts it
with MapServer.start() and polls that file from a timer. The process ends
by itself when Blender stops refreshing <session dir>/heartbeat, so it
never outlives Blender. This module does not import bpy.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

if __package__:
    from . import subproc
else:  # started as a script in the child process
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import subproc  # noqa: E402

PAGE_FILE = "page.html"
PORT_FILE = "port.json"
MESSAGE_FILE = "message.json"
HEARTBEAT_FILE = "heartbeat"
HEARTBEAT_TIMEOUT_S = 15.0
MAX_LIFETIME_S = 1900.0


def _clean_points(raw):
    if not isinstance(raw, list) or not (3 <= len(raw) <= 1000):
        return None
    pts = []
    for item in raw:
        try:
            if isinstance(item, dict):
                lat, lon = item.get("lat"), item.get("lon")
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                lat, lon = item[0], item[1]
            else:
                return None
            lat = float(lat)
            lon = float(lon)
        except Exception:
            return None
        if not (-90.0 <= lat <= 90.0 and abs(lon) < 100000.0):
            return None
        # The map can be panned sideways past the world copies
        # (e.g. New York as 286 instead of -74 degrees): wrap back to -180..180.
        lon = ((lon + 180.0) % 360.0) - 180.0
        if pts:
            if abs(pts[-1][0] - lat) < 1e-9 and abs(pts[-1][1] - lon) < 1e-9:
                continue
        pts.append((lat, lon))
    if len(pts) >= 3:
        if abs(pts[0][0] - pts[-1][0]) < 1e-9 and abs(pts[0][1] - pts[-1][1]) < 1e-9:
            pts.pop()
    return pts if len(pts) >= 3 else None


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    timeout = 3  # seconds; an idle connection must not block the server
    server_version = "OSMBlenderMap/1.0"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, content_type, body, extra_headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, code, data):
        self._send(code, "application/json; charset=utf-8", json.dumps(data))

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path in ("/", "/index.html"):
            page = getattr(self.server, "page_html", b"")
            self._send(200, "text/html; charset=utf-8", page)
        elif path == "/favicon.ico":
            self._send(204, "image/x-icon", b"")
        else:
            self._send(404, "text/plain; charset=utf-8", "Not found")

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except Exception:
            length = 0
        if length <= 0 or length > 2_000_000:
            self._json(413, {"ok": False, "error": "Invalid request"})
            return
        try:
            body = self.rfile.read(length)
            data = json.loads(body.decode("utf-8"))
        except Exception:
            self._json(400, {"ok": False, "error": "Invalid JSON"})
            return

        if path == "/area":
            points = _clean_points(data.get("points") if isinstance(data, dict) else None)
            if points is None:
                self._json(400, {"ok": False, "error": "Invalid area"})
                return
            self.server.post_message({"action": "area", "points": [[p[0], p[1]] for p in points]})
            self._json(200, {"ok": True, "count": len(points)})
        elif path == "/cancel":
            self.server.post_message({"action": "cancel"})
            self._json(200, {"ok": True})
        else:
            self._json(404, {"ok": False, "error": "Not found"})


class _MapHTTPServer(HTTPServer):
    allow_reuse_address = True

    def __init__(self, session_dir):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.session_dir = session_dir
        with open(os.path.join(session_dir, PAGE_FILE), "rb") as fh:
            self.page_html = fh.read()
        self.finished = False

    def post_message(self, message):
        subproc.write_json_atomic(os.path.join(self.session_dir, MESSAGE_FILE), message)
        self.finished = True


def _blender_alive(session_dir):
    try:
        age = time.time() - os.path.getmtime(os.path.join(session_dir, HEARTBEAT_FILE))
    except OSError:
        return False
    return age < HEARTBEAT_TIMEOUT_S


def serve(session_dir):
    """Child process: serves requests until done or Blender is gone."""
    httpd = _MapHTTPServer(session_dir)
    httpd.timeout = 0.5
    subproc.write_json_atomic(
        os.path.join(session_dir, PORT_FILE), {"port": int(httpd.server_address[1])}
    )
    started = time.time()
    try:
        while not httpd.finished:
            httpd.handle_request()
            if time.time() - started > MAX_LIFETIME_S or not _blender_alive(session_dir):
                break
    finally:
        httpd.server_close()


class MapServer:
    """Blender side: starts the server process and reads its messages."""

    def __init__(self):
        self.proc = None
        self.session_dir = None
        self.port = None

    @property
    def running(self):
        return self.proc is not None

    def _heartbeat(self):
        path = os.path.join(self.session_dir, HEARTBEAT_FILE)
        try:
            with open(path, "a"):
                pass
            os.utime(path, None)
        except OSError:
            pass

    def start(self, page_html, startup_timeout=10.0):
        if self.proc is not None:
            return
        import tempfile

        self.session_dir = tempfile.mkdtemp(prefix="osm_map_")
        with open(os.path.join(self.session_dir, PAGE_FILE), "wb") as fh:
            fh.write(page_html.encode("utf-8"))
        self._heartbeat()
        self.proc = subproc.spawn("mapserver.py", [self.session_dir])

        # Wait until the server reports its port (normally well under a second).
        deadline = time.time() + startup_timeout
        while time.time() < deadline:
            info = subproc.read_json(os.path.join(self.session_dir, PORT_FILE))
            if info and info.get("port"):
                self.port = int(info["port"])
                return
            if self.proc.poll() is not None:
                break
            time.sleep(0.05)
        self.stop()
        raise RuntimeError("map server process did not start")

    def url(self, lat, lon, zoom):
        return "http://127.0.0.1:{}/?lat={:.6f}&lon={:.6f}&z={}".format(
            self.port, float(lat), float(lon), int(zoom)
        )

    def poll(self):
        """Returns the next message from the map, or None. Call regularly."""
        if self.proc is None:
            return None
        self._heartbeat()
        exited = self.proc.poll() is not None
        path = os.path.join(self.session_dir, MESSAGE_FILE)
        try:
            message = subproc.read_json(path)
        except Exception:
            message = None
        if message is not None:
            try:
                os.remove(path)
            except OSError:
                pass
            return message
        if exited:
            return {"action": "error"}
        return None

    def stop(self):
        proc = self.proc
        session_dir = self.session_dir
        self.proc = None
        self.session_dir = None
        subproc.stop_process(proc)
        if session_dir:
            import shutil

            shutil.rmtree(session_dir, ignore_errors=True)


if __name__ == "__main__":
    serve(sys.argv[1])
