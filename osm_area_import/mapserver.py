"""Kleiner lokaler HTTP-Server für die Zeichenkarte.

Der Server laeuft nur auf 127.0.0.1, liefert die Karte aus und nimmt die
gezeichnete Fläche per POST entgegen.
"""

from __future__ import annotations

import json
import queue
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class _MapHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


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
        # Die Karte kann seitlich ueber die Weltkopien hinaus verschoben werden
        # (z. B. New York als 286 statt -74 Grad): auf -180..180 zurueckrechnen.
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
    protocol_version = "HTTP/1.1"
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
            self._send(404, "text/plain; charset=utf-8", "Nicht gefunden")

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except Exception:
            length = 0
        if length <= 0 or length > 2_000_000:
            self._json(413, {"ok": False, "error": "Ungueltige Anfrage"})
            return
        try:
            body = self.rfile.read(length)
            data = json.loads(body.decode("utf-8"))
        except Exception:
            self._json(400, {"ok": False, "error": "Ungueltiges JSON"})
            return

        q = getattr(self.server, "osm_queue", None)
        if path == "/area":
            points = _clean_points(data.get("points"))
            if points is None:
                self._json(400, {"ok": False, "error": "Ungueltige Flaeche"})
                return
            if q is not None:
                q.put({"action": "area", "points": [[p[0], p[1]] for p in points]})
            self._json(200, {"ok": True, "count": len(points)})
        elif path == "/cancel":
            if q is not None:
                q.put({"action": "cancel"})
            self._json(200, {"ok": True})
        else:
            self._json(404, {"ok": False, "error": "Nicht gefunden"})


class MapServer:
    def __init__(self):
        self.queue = queue.Queue()
        self.httpd = None
        self.thread = None
        self.port = None

    @property
    def running(self):
        return self.httpd is not None

    def start(self, page_html):
        if self.httpd is not None:
            return
        self.httpd = _MapHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.page_html = page_html.encode("utf-8")
        self.httpd.osm_queue = self.queue
        self.port = int(self.httpd.server_address[1])
        self.thread = threading.Thread(
            target=self.httpd.serve_forever,
            kwargs={"poll_interval": 0.2},
            name="OSM-MapServer",
            daemon=True,
        )
        self.thread.start()

    def url(self, lat, lon, zoom):
        return "http://127.0.0.1:{}/?lat={:.6f}&lon={:.6f}&z={}".format(
            self.port, float(lat), float(lon), int(zoom)
        )

    def poll(self):
        try:
            return self.queue.get_nowait()
        except queue.Empty:
            return None

    def stop(self):
        httpd = self.httpd
        thread = self.thread
        self.httpd = None
        self.thread = None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass
        if thread is not None and thread.is_alive():
            try:
                thread.join(timeout=1.0)
            except Exception:
                pass
