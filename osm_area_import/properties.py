"""Einstellungen des OSM-Import-Addons (pro Szene gespeichert)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, StringProperty


def _bbox_changed(self, context):
    # Manuelles Editieren der BBox invalidiert die gezeichnete Flaeche.
    self.area_source = "bbox"
    self.poly_json = ""


class OSMSettings(bpy.types.PropertyGroup):
    bbox_text: StringProperty(
        name="BBox / OSM-Link",
        description="z. B. 52.5200, 13.4050, 52.5215, 13.4070 oder ein OpenStreetMap-Link",
        default="",
        update=_bbox_changed,
    )
    poly_json: StringProperty(default="")
    area_source: StringProperty(default="")
    area_info: StringProperty(name="Bereich", default="Noch keine Fläche gewählt")
    status: StringProperty(default="")

    last_lat: FloatProperty(default=51.0)
    last_lon: FloatProperty(default=10.0)
    last_zoom: IntProperty(default=6, min=2, max=20)

    include_buildings: BoolProperty(name="Gebäude", default=True)
    include_windows: BoolProperty(
        name="Fassadendetails",
        description="Fenster mit Rahmen und Fensterbank, Türen, Schaufenster, Sockel und Gesimse",
        default=True,
    )
    include_roads: BoolProperty(name="Straßen & Wege", default=True)
    include_railways: BoolProperty(name="Bahnen", default=True)
    include_water: BoolProperty(name="Wasser", default=True)
    include_areas: BoolProperty(name="Landnutzung", default=True)
    include_trees: BoolProperty(name="Bäume", default=True)
    include_barriers: BoolProperty(name="Mauern & Hecken", default=True)
    include_furniture: BoolProperty(
        name="Stadtmöbel",
        description="Laternen, Bänke, Ampeln, Poller, Fahrradbügel, Schilder und mehr aus OSM-Punkten",
        default=True,
    )
    create_ground: BoolProperty(
        name="Grundfläche",
        description="Fläche unterhalb der Szene als Boden anlegen",
        default=True,
    )
    guess_roofs: BoolProperty(
        name="Dachformen schätzen",
        description="Wenn roof:shape fehlt, aus Gebäudetyp und Grundriss ein Satteldach ableiten",
        default=True,
    )
    use_textures: BoolProperty(
        name="Texturen",
        description="Prozedurale Oberflächentexturen für Fassaden, Dächer, Straßen, Gras, Wasser und Bäume",
        default=True,
    )
    separate_buildings: BoolProperty(
        name="Gebäude als Einzelobjekte",
        description="Jedes Gebäude wird ein eigenes Objekt (langsamer, aber editierbar)",
        default=False,
    )
    replace_previous: BoolProperty(
        name="Vorherigen Import ersetzen",
        description="Bestehende Objekte aus früheren OSM-Importen entfernen",
        default=True,
    )


CLASSES = (OSMSettings,)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.osm = bpy.props.PointerProperty(type=OSMSettings)


def unregister():
    try:
        del bpy.types.Scene.osm
    except Exception:
        pass
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
