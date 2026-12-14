"""Sidebar panel of the OSM import add-on."""

from __future__ import annotations

import textwrap

import bpy


def _wrapped_labels(layout, text, width=42, max_lines=6, icon="NONE"):
    lines = textwrap.wrap(text, width=width) or [text]
    for i, line in enumerate(lines[:max_lines]):
        layout.label(text=line, icon=icon if i == 0 else "NONE")


class OSM_PT_main(bpy.types.Panel):
    bl_label = "OSM Import"
    bl_idname = "OSM_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "OSM"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.osm

        # -- Area ----------------------------------------------------------
        box = layout.box()
        box.label(text="1 · Select Area", icon="WORLD")
        col = box.column(align=True)
        col.scale_y = 1.2
        col.operator("osm.draw_area", icon="GREASEPENCIL", text="Draw on Map")

        col = box.column(align=True)
        col.label(text="or BBox / OSM link:")
        col.prop(settings, "bbox_text", text="")
        col.operator("osm.apply_bbox", icon="CHECKMARK", text="Apply BBox")
        if settings.area_info:
            box.label(text=settings.area_info, icon="INFO")

        # -- Content -------------------------------------------------------
        box = layout.box()
        box.label(text="2 · Content", icon="MESH_CUBE")
        col = box.column(align=True)
        col.prop(settings, "include_buildings")
        if settings.include_buildings:
            sub = col.column(align=True)
            sub.separator(factor=0.4)
            sub.prop(settings, "include_windows")
            sub.prop(settings, "separate_buildings")
        col.prop(settings, "include_roads")
        col.prop(settings, "include_railways")
        col.prop(settings, "include_water")
        col.prop(settings, "include_areas")
        col.prop(settings, "include_trees")
        col.prop(settings, "include_barriers")
        col.prop(settings, "include_furniture")

        # -- Options ------------------------------------------------------
        box = layout.box()
        box.label(text="3 · Options", icon="PREFERENCES")
        col = box.column(align=True)
        col.prop(settings, "guess_roofs")
        col.prop(settings, "use_textures")
        col.prop(settings, "create_ground")
        col.separator(factor=0.4)
        col.prop(settings, "replace_previous")

        # -- Import --------------------------------------------------------
        layout.separator(factor=0.6)
        row = layout.row()
        row.scale_y = 1.55
        row.operator("osm.import_area", icon="IMPORT", text="Import Area")

        row = layout.row()
        row.operator("osm.clear_import", icon="TRASH", text="Remove Import")

        # -- Preview ------------------------------------------------------
        box = layout.box()
        box.label(text="View Textures", icon="MATERIAL")
        col = box.column(align=True)
        col.operator("osm.setup_preview", icon="LIGHT_SUN", text="Set Up Light & Camera")
        col.operator("osm.render_preview", icon="RENDER_STILL", text="Render Image (F12)")
        box.label(text="Quick: Z → Material Preview", icon="INFO")

        if settings.status:
            icon = "INFO"
            if settings.status.startswith("Error"):
                icon = "ERROR"
            elif settings.status.startswith("Done"):
                icon = "CHECKMARK"
            status_box = layout.box()
            _wrapped_labels(status_box, settings.status, width=40, max_lines=7, icon=icon)

        layout.separator(factor=0.5)
        layout.label(text="Data: © OpenStreetMap contributors", icon="NONE")


CLASSES = (OSM_PT_main,)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
