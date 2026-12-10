"""Verbindung zwischen Browser-Karte und Blender."""

from __future__ import annotations

import json
import time
import webbrowser

import bpy

from .geo import bbox_center, bbox_of, format_area_info
from .mapserver import MapServer
from .mappage import build_page

_server = None
_deadline = 0.0
TIMEOUT_S = 1800.0
POLL_INTERVAL = 0.35


def _get_settings():
    try:
        scene = bpy.context.scene
    except Exception:
        scene = None
    if scene is None:
        return None
    return getattr(scene, "osm", None)


def _redraw():
    try:
        wm = bpy.context.window_manager
        for window in wm.windows:
            for area in window.screen.areas:
                if area.type in ("VIEW_3D", "PROPERTIES", "OUTLINER"):
                    area.tag_redraw()
    except Exception:
        pass


def _start_timer():
    if not bpy.app.timers.is_registered(_poll):
        bpy.app.timers.register(_poll, first_interval=POLL_INTERVAL)


def open_map(settings=None):
    """Startet den lokalen Kartenserver und öffnet die Zeichenkarte."""
    global _server, _deadline

    if settings is None:
        settings = _get_settings()
    if settings is None:
        return False

    # Falls schon eine Karte offen ist: sauber neu starten.
    stop_map()

    try:
        page = build_page(settings.last_lat, settings.last_lon, settings.last_zoom)
        server = MapServer()
        server.start(page)
    except Exception as exc:  # noqa: BLE001
        settings.status = "Fehler: Karten-Server konnte nicht starten: {}".format(exc)
        return False

    _server = server
    _deadline = time.time() + TIMEOUT_S
    url = server.url(settings.last_lat, settings.last_lon, settings.last_zoom)

    opened = False
    try:
        opened = webbrowser.open(url, new=2)
    except Exception:
        opened = False

    if not opened:
        copied = False
        try:
            bpy.context.window_manager.clipboard = url
            copied = True
        except Exception:
            copied = False
        if copied:
            settings.status = (
                "Die Karte konnte nicht automatisch geöffnet werden. "
                "Der Link liegt in der Zwischenablage – bitte im Browser einfügen: " + url
            )
        else:
            settings.status = "Karte konnte nicht automatisch geöffnet werden. Bitte diesen Link öffnen: " + url
    else:
        settings.status = "Karte geöffnet. Bitte im Browser einen Bereich einzeichnen."
    _start_timer()
    return True


def _apply_area(points):
    settings = _get_settings()
    if settings is None:
        return
    if len(points) < 3:
        settings.status = "Fehler: Ungültige Fläche empfangen."
        return

    south, west, north, east = bbox_of(points)
    bbox_text = "{:.6f}, {:.6f}, {:.6f}, {:.6f}".format(south, west, north, east)

    # Reihenfolge wichtig: bbox_text setzt area_source auf "bbox".
    settings.bbox_text = bbox_text
    settings.poly_json = json.dumps([[float(a), float(b)] for a, b in points])
    settings.area_source = "map"
    settings.area_info = format_area_info(points)
    settings.last_lat, settings.last_lon = bbox_center(points)
    settings.status = "Bereich übernommen. Import startet ..."

    from . import importer

    importer.start_import(points=points)


def _poll():
    global _server
    if _server is None:
        return None

    if time.time() > _deadline:
        server = _server
        _server = None
        server.stop()
        settings = _get_settings()
        if settings is not None:
            settings.status = "Zeitüberschreitung: Die Karte war zu lange geöffnet."
        _redraw()
        return None

    try:
        message = _server.poll()
    except Exception:
        message = None

    if message is None:
        return POLL_INTERVAL

    action = message.get("action")
    if action == "cancel":
        stop_map()
        settings = _get_settings()
        if settings is not None:
            settings.status = "Auswahl abgebrochen."
        _redraw()
        return None

    if action == "area":
        points = message.get("points") or []
        try:
            points = [(float(p[0]), float(p[1])) for p in points if len(p) >= 2]
        except Exception:
            points = []
        stop_map()
        _apply_area(points)
        _redraw()
        return None

    return POLL_INTERVAL


def stop_map():
    global _server
    server = _server
    _server = None
    if server is not None:
        server.stop()


def shutdown():
    stop_map()
    try:
        if bpy.app.timers.is_registered(_poll):
            bpy.app.timers.unregister(_poll)
    except Exception:
        pass
