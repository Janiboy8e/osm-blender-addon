bl_info = {
    "name": "OSM Area Import",
    "author": "Janiboy8e",
    "version": (1, 1, 1),
    "blender": (3, 6, 0),
    "location": "3D Viewport > Sidebar (N) > OSM",
    "description": "Draw an OpenStreetMap area on a map and import it as a detailed 3D scene",
    "category": "Import-Export",
}

import bpy

from . import importer, operators, panel, properties, session


def register():
    properties.register()
    operators.register()
    panel.register()


def unregister():
    try:
        session.shutdown()
    except Exception:
        pass
    try:
        importer.shutdown()
    except Exception:
        pass
    panel.unregister()
    operators.unregister()
    properties.unregister()


if __name__ == "__main__":
    register()
