"""Import flow: download OSM data in a separate process, then build geometry."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import traceback

import bpy

from . import builder, overpass, subproc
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
    """Determines the import area from polygon data or the BBox."""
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
            # Remove duplicates at the end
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
    """One import. The download runs in a child process (download_worker.py);
    Blender polls its result file from a timer."""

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
        self.phase = "Loading OSM data ..."
        self.proc = None
        self.job_dir = None

    def start(self):
        self.job_dir = tempfile.mkdtemp(prefix="osm_import_")
        subproc.write_json_atomic(
            os.path.join(self.job_dir, "job.json"),
            {"points": [list(p) for p in self.points], "bbox": list(self.bbox)},
        )
        self.proc = subproc.spawn("download_worker.py", [self.job_dir])

    def update(self):
        """Reads progress/result of the child process. Returns True when done."""
        if self.done:
            return True
        try:
            prog = subproc.read_json(os.path.join(self.job_dir, "progress.json"))
            if prog and prog.get("phase"):
                self.phase = prog["phase"]
        except Exception:
            pass

        finished = self.proc.poll() is not None
        result = None
        try:
            result = subproc.read_json(os.path.join(self.job_dir, "result.json"))
        except Exception as exc:  # noqa: BLE001
            if finished:
                self.error = "Could not read downloaded data: " + str(exc)
        if result is not None:
            if result.get("error"):
                self.error = result["error"]
            else:
                self.payload = result.get("payload")
        elif finished and self.error is None:
            self.error = "Download process ended unexpectedly (exit code {}).".format(
                self.proc.returncode
            )
        if result is not None or finished:
            self.done = True
            self.cleanup()
        return self.done

    def cleanup(self):
        subproc.stop_process(self.proc)
        if self.job_dir:
            shutil.rmtree(self.job_dir, ignore_errors=True)
            self.job_dir = None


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
    """Starts download + build. Returns True if started."""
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
        settings.status = "An import is already running. Please wait ..."
        _redraw()
        return False

    pts = list(points) if points else get_area_points(settings)
    if len(pts) < 3:
        settings.status = "Error: Please draw an area on the map or enter a BBox first."
        _redraw()
        return False

    area = polygon_area_m2(pts)
    if area > MAX_AREA_M2:
        settings.status = "Error: The area is too large (max. 20 km²)."
        _redraw()
        return False
    if area < 4.0:
        settings.status = "Error: The area is too small."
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
        settings.status = "Loading OSM data ..."
        try:
            job.payload = overpass.fetch_area(pts, bbox)
            job.done = True
            _build(job)
        except Exception as exc:  # noqa: BLE001
            settings.status = "Error: " + str(exc)
        finally:
            _job = None
        return True

    try:
        job.start()
    except Exception as exc:  # noqa: BLE001
        _job = None
        job.cleanup()
        settings.status = "Error: Could not start download: " + str(exc)
        _redraw()
        return False
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.25)
    settings.status = "Loading OSM data ... (0 s)"
    _redraw()
    return True


def _tick():
    global _job
    job = _job
    if job is None:
        return None

    try:
        finished = job.update()
    except Exception as exc:  # noqa: BLE001
        job.error = str(exc) or exc.__class__.__name__
        job.cleanup()
        finished = True

    if not finished:
        settings = _settings_from_job(job)
        if settings is not None:
            settings.status = "{} ({} s)".format(job.phase, int(time.time() - job.started))
        _redraw()
        return 0.35

    _job = None
    if job.error:
        settings = _settings_from_job(job)
        if settings is not None:
            settings.status = "Error: " + job.error
        _redraw()
        return None

    try:
        _build(job)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        settings = _settings_from_job(job)
        if settings is not None:
            settings.status = "Error while building: " + str(exc)
    _redraw()
    return None


def _summary(stats):
    parts = []
    if stats.get("buildings"):
        parts.append("{} buildings".format(stats["buildings"]))
    if stats.get("roads"):
        parts.append("{} roads".format(stats["roads"]))
    if stats.get("areas"):
        parts.append("{} areas".format(stats["areas"]))
    if stats.get("water") or stats.get("waterways"):
        parts.append("{} water features".format(stats.get("water", 0) + stats.get("waterways", 0)))
    if stats.get("trees"):
        parts.append("{} trees".format(stats["trees"]))
    if stats.get("railways"):
        parts.append("{} railways".format(stats["railways"]))
    if stats.get("barriers"):
        parts.append("{} walls".format(stats["barriers"]))
    if stats.get("furniture"):
        parts.append("{} street furniture".format(stats["furniture"]))
    if not parts:
        return "Done – no objects found in the area."
    text = "Done: " + ", ".join(parts) + "."
    if stats.get("windows"):
        text += " {} windows.".format(stats["windows"])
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
    settings.status = "Building scene ..."
    _redraw()

    dataset = Dataset.from_payload(job.payload, job.points)
    if not dataset.nodes:
        settings.status = "Done – no geometry received."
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
        settings.status = "Done – no objects found in the area."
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
    job = _job
    _job = None
    if job is not None:
        job.cleanup()
    try:
        if bpy.app.timers.is_registered(_tick):
            bpy.app.timers.unregister(_tick)
    except Exception:
        pass
