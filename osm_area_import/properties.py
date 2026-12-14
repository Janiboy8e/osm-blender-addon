"""Settings of the OSM import add-on (stored per scene)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, StringProperty


def _bbox_changed(self, context):
    # Editing the BBox manually invalidates the drawn area.
    self.area_source = "bbox"
    self.poly_json = ""


class OSMSettings(bpy.types.PropertyGroup):
    bbox_text: StringProperty(
        name="BBox / OSM Link",
        description="e.g. 52.5200, 13.4050, 52.5215, 13.4070 or an OpenStreetMap link",
        default="",
        update=_bbox_changed,
    )
    poly_json: StringProperty(default="")
    area_source: StringProperty(default="")
    area_info: StringProperty(name="Area", default="No area selected yet")
    status: StringProperty(default="")

    last_lat: FloatProperty(default=51.0)
    last_lon: FloatProperty(default=10.0)
    last_zoom: IntProperty(default=6, min=2, max=20)

    include_buildings: BoolProperty(name="Buildings", default=True)
    include_windows: BoolProperty(
        name="Facade Details",
        description="Windows with frames and sills, doors, shop windows, plinths and cornices",
        default=True,
    )
    include_roads: BoolProperty(name="Roads & Paths", default=True)
    include_railways: BoolProperty(name="Railways", default=True)
    include_water: BoolProperty(name="Water", default=True)
    include_areas: BoolProperty(name="Land Use", default=True)
    include_trees: BoolProperty(name="Trees", default=True)
    include_barriers: BoolProperty(name="Walls & Hedges", default=True)
    include_furniture: BoolProperty(
        name="Street Furniture",
        description="Street lamps, benches, traffic lights, bollards, bike racks, signs and more from OSM points",
        default=True,
    )
    create_ground: BoolProperty(
        name="Ground Plane",
        description="Add a ground plane below the scene",
        default=True,
    )
    guess_roofs: BoolProperty(
        name="Estimate Roof Shapes",
        description="If roof:shape is missing, derive a gabled roof from building type and footprint",
        default=True,
    )
    use_textures: BoolProperty(
        name="Textures",
        description="Surface textures for facades, roofs, roads, grass, water and trees",
        default=True,
    )
    separate_buildings: BoolProperty(
        name="Buildings as Separate Objects",
        description="Each building becomes its own object (slower, but editable)",
        default=False,
    )
    replace_previous: BoolProperty(
        name="Replace Previous Import",
        description="Remove existing objects from previous OSM imports",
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
