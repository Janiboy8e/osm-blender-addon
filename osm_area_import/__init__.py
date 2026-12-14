bl_info = {
    "name": "OSM Bereichsimport",
    "author": "Janiboy8e",
    "version": (1, 1, 0),
    "blender": (3, 6, 0),
    "location": "3D Viewport > Sidebar (N) > OSM",
    "description": "OpenStreetMap-Bereich auf einer Karte einzeichnen und detailliert als 3D-Szene importieren",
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
