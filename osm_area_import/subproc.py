"""Helpers for running work in a separate Python process.

Blender does not allow threads in add-ons, so slow work (network
download, the local map server) runs in a child process started with
Blender's own Python interpreter. Data is exchanged through files in a
temporary directory; Blender polls them from a timer.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

ADDON_DIR = os.path.dirname(os.path.abspath(__file__))


def python_executable():
    """Returns the path of Blender's bundled Python interpreter."""
    exe = sys.executable
    if exe and os.path.isfile(exe):
        return exe
    raise RuntimeError("Python interpreter not found (sys.executable is not set).")


def spawn(script_name, args, stdin=None, stderr=None):
    """Starts one of the add-on's worker scripts in a new process."""
    script = os.path.join(ADDON_DIR, script_name)
    cmd = [python_executable(), "-I", script] + [str(a) for a in args]
    kwargs = {}
    if sys.platform == "win32":
        # No console window popping up on Windows.
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(
        cmd,
        stdin=stdin if stdin is not None else subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=stderr if stderr is not None else subprocess.DEVNULL,
        close_fds=True,
        **kwargs,
    )


def write_json_atomic(path, data):
    """Writes JSON so that a reader never sees a half-written file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


def read_json(path):
    """Reads a JSON file; returns None if it does not exist (yet)."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None


def stop_process(proc, timeout=1.0):
    """Ends a child process: terminate first, kill if it does not exit."""
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=timeout)
    except Exception:
        pass
