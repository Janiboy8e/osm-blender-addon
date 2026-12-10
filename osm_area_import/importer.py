"""Import-Ablauf: Overpass im Hintergrund laden, dann Geometrie aufbauen."""

from __future__ import annotations

import json
import threading
import time
import traceback

import bpy

from . import builder, overpass
from .dataset import Dataset
from .geo import (
    bbox_center,
    bbox_of,
    bbox_to_polygon,
    format_area_info,
    parse_bbox,
    polygon_area_m2,
)

MAX_AREA_M2 = 20_000_000.0  # 20 km²

_job = None


def _settings_from_job(job):
    scene = bpy.data.scenes.get(job.scene_name)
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


def get_area_points(settings):
    """Ermittelt die Import-Flaeche aus Polygondaten oder BBox."""
    text = (settings.bbox_text or "").strip()
    if settings.area_source == "bbox" and text:
        bb = parse_bbox(text)
        if bb:
            return bbox_to_polygon(bb)

    raw = settings.poly_json
    if raw:
        try:
            data = json.loads(raw)
            pts = []
            for item in data:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    lat, lon = float(item[0]), float(item[1])
                    if -90 <= lat <= 90 and -180 <= lon <= 180:
                        pts.append((lat, lon))
            # Duplikate am Ende entfernen
            cleaned = []
            for p in pts:
                if not cleaned or abs(cleaned[-1][0] - p[0]) > 1e-9 or abs(cleaned[-1][1] - p[1]) > 1e-9:
                    cleaned.append(p)
            if len(cleaned) >= 3:
                if abs(cleaned[0][0] - cleaned[-1][0]) < 1e-9 and abs(cleaned[0][1] - cleaned[-1][1]) < 1e-9:
                    cleaned.pop()
            if len(cleaned) >= 3:
                return cleaned
        except Exception:
            pass

    if text:
        bb = parse_bbox(text)
        if bb:
            return bbox_to_polygon(bb)
    return []


class ImportJob:
    def __init__(self, points, bbox, options, scene_name, area_info):
        self.points = points
        self.bbox = bbox
        self.options = options
        self.scene_name = scene_name
        self.area_info = area_info
        self.payload = None
        self.error = None
        self.done = False
        self.started = time.time()
        self.phase = "Lade OSM-Daten ..."
        self.thread = threading.Thread(target=self._download, name="OSM-Download", daemon=True)

    def start(self):
        self.thread.start()

    def _progress(self, text):
        self.phase = text

    def _download(self):
        try:
            self.payload = overpass.fetch_area(self.points, self.bbox, progress=self._progress)
        except Exception as exc:  # noqa: BLE001
            self.error = str(exc) or exc.__class__.__name__
        finally:
            self.done = True


def _collect_options(settings):
    return {
        "buildings": settings.include_buildings,
        "windows": settings.include_windows,
        "roads": settings.include_roads,
        "railways": settings.include_railways,
        "water": settings.include_water,
        "areas": settings.include_areas,
        "trees": settings.include_trees,
        "barriers": settings.include_barriers,
        "furniture": settings.include_furniture,
        "ground": settings.create_ground,
        "guess_roofs": settings.guess_roofs,
        "textures": settings.use_textures,
        "separate_buildings": settings.separate_buildings,
        "replace_previous": settings.replace_previous,
    }


def start_import(context=None, points=None):
    """Startet Download + Aufbau. Rueckgabe: True wenn gestartet."""
    global _job
    if context is None:
        context = bpy.context
    scene = getattr(context, "scene", None)
    if scene is None:
        scene = bpy.context.scene
    if scene is None:
        return False
    settings = scene.osm

    if _job is not None:
        settings.status = "Es läuft bereits ein Import. Bitte warten ..."
        _redraw()
        return False

    pts = list(points) if points else get_area_points(settings)
    if len(pts) < 3:
        settings.status = "Fehler: Bitte zuerst einen Bereich auf der Karte zeichnen oder eine BBox eingeben."
        _redraw()
        return False

    area = polygon_area_m2(pts)
    if area > MAX_AREA_M2:
        settings.status = "Fehler: Der Bereich ist zu groß (maximal 20 km²)."
        _redraw()
        return False
    if area < 4.0:
        settings.status = "Fehler: Der Bereich ist zu klein."
        _redraw()
        return False

    settings.area_info = format_area_info(pts)
    center_lat, center_lon = bbox_center(pts)
    settings.last_lat = center_lat
    settings.last_lon = center_lon

    bbox = bbox_of(pts)
    options = _collect_options(settings)
    job = ImportJob(pts, bbox, options, scene.name, settings.area_info)
    _job = job

    if bpy.app.background:
        settings.status = "Lade OSM-Daten ..."
        try:
            job.payload = overpass.fetch_area(pts, bbox)
            job.done = True
            _build(job)
        except Exception as exc:  # noqa: BLE001
            settings.status = "Fehler: " + str(exc)
        finally:
            _job = None
        return True

    job.start()
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.25)
    settings.status = "Lade OSM-Daten ... (0 s)"
    _redraw()
    return True


def _tick():
    global _job
    job = _job
    if job is None:
        return None

    if not job.done:
        settings = _settings_from_job(job)
        if settings is not None:
            settings.status = "{} ({} s)".format(job.phase, int(time.time() - job.started))
        _redraw()
        return 0.35

    _job = None
    if job.error:
        settings = _settings_from_job(job)
        if settings is not None:
            settings.status = "Fehler: " + job.error
        _redraw()
        return None

    try:
        _build(job)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        settings = _settings_from_job(job)
        if settings is not None:
            settings.status = "Fehler beim Aufbau: " + str(exc)
    _redraw()
    return None


def _summary(stats):
    parts = []
    if stats.get("buildings"):
        parts.append("{} Gebäude".format(stats["buildings"]))
    if stats.get("roads"):
        parts.append("{} Straßen".format(stats["roads"]))
    if stats.get("areas"):
        parts.append("{} Flächen".format(stats["areas"]))
    if stats.get("water") or stats.get("waterways"):
        parts.append("{} Gewässer".format(stats.get("water", 0) + stats.get("waterways", 0)))
    if stats.get("trees"):
        parts.append("{} Bäume".format(stats["trees"]))
    if stats.get("railways"):
        parts.append("{} Bahnen".format(stats["railways"]))
    if stats.get("barriers"):
        parts.append("{} Mauern".format(stats["barriers"]))
    if stats.get("furniture"):
        parts.append("{} Stadtmöbel".format(stats["furniture"]))
    if not parts:
        return "Fertig – keine Objekte im Bereich gefunden."
    text = "Fertig: " + ", ".join(parts) + "."
    if stats.get("windows"):
        text += " {} Fenster.".format(stats["windows"])
    return text


def _remove_existing_collections():
    removed = 0
    for coll in list(bpy.data.collections):
        if coll.name != "OSM Import" and not coll.name.startswith("OSM Import."):
            continue
        for obj in list(coll.objects):
            data = obj.data if getattr(obj, "type", "") == "MESH" else None
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:
                pass
            if data is not None and data.users == 0:
                try:
                    bpy.data.meshes.remove(data)
                except Exception:
                    pass
        try:
            bpy.data.collections.remove(coll)
            removed += 1
        except Exception:
            pass
    return removed


def _build(job):
    scene = bpy.data.scenes.get(job.scene_name)
    if scene is None:
        return
    settings = scene.osm
    settings.status = "Baue Szene ..."
    _redraw()

    dataset = Dataset.from_payload(job.payload, job.points)
    if not dataset.nodes:
        settings.status = "Fertig – keine Geometrie erhalten."
        return

    if job.options.get("replace_previous", True):
        _remove_existing_collections()

    collection = bpy.data.collections.new("OSM Import")
    scene.collection.children.link(collection)

    area_xy = [dataset.proj.xy(lat, lon) for lat, lon in job.points]
    stats = builder.build(dataset, job.options, collection, area_xy)

    if stats.get("objects", 0) == 0:
        try:
            bpy.data.collections.remove(collection)
        except Exception:
            pass
        settings.status = "Fertig – keine Objekte im Bereich gefunden."
        return

    try:
        collection["osm_area_info"] = job.area_info
        collection["osm_lat"] = bbox_center(job.points)[0]
        collection["osm_lon"] = bbox_center(job.points)[1]
    except Exception:
        pass

    settings.status = _summary(stats)
    settings.area_info = job.area_info
    settings.last_lat, settings.last_lon = bbox_center(job.points)


def shutdown():
    global _job
    _job = None
    try:
        if bpy.app.timers.is_registered(_tick):
            bpy.app.timers.unregister(_tick)
    except Exception:
        pass
