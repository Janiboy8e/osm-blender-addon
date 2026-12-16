"""OSM download in a separate process.

Started by importer.py with Blender's Python interpreter:

    python -I download_worker.py <job dir>

Reads <job dir>/job.json, writes progress text to <job dir>/progress.json
and the result (or an error) to <job dir>/result.json. Does not import bpy.
"""

import importlib
import os
import sys
import traceback
import types


def _load_modules():
    # Load overpass.py (and geo.py, which it imports) from this folder as a
    # small stand-alone package, without running the add-on's __init__.py
    # (which needs bpy).
    here = os.path.dirname(os.path.abspath(__file__))
    pkg = types.ModuleType("_osm_download")
    pkg.__path__ = [here]
    sys.modules["_osm_download"] = pkg
    overpass = importlib.import_module("_osm_download.overpass")
    subproc = importlib.import_module("_osm_download.subproc")
    return overpass, subproc


def main():
    job_dir = sys.argv[1]
    overpass, subproc = _load_modules()
    result_path = os.path.join(job_dir, "result.json")
    progress_path = os.path.join(job_dir, "progress.json")

    def progress(text):
        try:
            subproc.write_json_atomic(progress_path, {"phase": str(text)})
        except Exception:
            pass

    try:
        job = subproc.read_json(os.path.join(job_dir, "job.json"))
        points = [(float(p[0]), float(p[1])) for p in job["points"]]
        bbox = tuple(float(v) for v in job["bbox"])
        payload = overpass.fetch_area(points, bbox, progress=progress)
        result = {"payload": payload}
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        result = {"error": str(exc) or exc.__class__.__name__}
    subproc.write_json_atomic(result_path, result)


if __name__ == "__main__":
    main()
