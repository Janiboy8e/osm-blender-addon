"""Operators of the OSM import add-on."""

from __future__ import annotations

import json

import bpy

from . import importer, preview, session
from .geo import bbox_center, bbox_to_polygon, format_area_info, parse_bbox

OFFLINE_MSG = "Online access is disabled (Preferences > System > Network > Allow Online Access)."


def _online(op):
    # Blender < 4.2 has no online_access
    if getattr(bpy.app, "online_access", True):
        return True
    op.report({"ERROR"}, OFFLINE_MSG)
    return False


class OSM_OT_draw_area(bpy.types.Operator):
    bl_idname = "osm.draw_area"
    bl_label = "Draw Area on Map"
    bl_description = "Opens an OpenStreetMap map in the browser to draw an area"
    bl_options = {"REGISTER"}

    def execute(self, context):
        if bpy.app.background:
            self.report({"ERROR"}, "Map selection is not available in background mode.")
            return {"CANCELLED"}
        if not _online(self):
            return {"CANCELLED"}
        settings = context.scene.osm
        if session.open_map(settings):
            return {"FINISHED"}
        self.report({"ERROR"}, settings.status)
        return {"CANCELLED"}


class OSM_OT_apply_bbox(bpy.types.Operator):
    bl_idname = "osm.apply_bbox"
    bl_label = "Apply BBox"
    bl_description = "Uses the entered BBox or OSM link as the import area"
    bl_options = {"REGISTER"}

    def execute(self, context):
        settings = context.scene.osm
        bbox = parse_bbox(settings.bbox_text)
        if not bbox:
            settings.status = (
                "Error: BBox not recognised. Format: south, west, north, east "
                "(e.g. 52.5200, 13.4050, 52.5215, 13.4070)."
            )
            self.report({"ERROR"}, settings.status)
            return {"CANCELLED"}
        points = bbox_to_polygon(bbox)
        settings.poly_json = json.dumps([[lat, lon] for lat, lon in points])
        settings.area_source = "bbox"
        settings.area_info = format_area_info(points)
        settings.last_lat, settings.last_lon = bbox_center(points)
        settings.status = "BBox applied: " + settings.area_info
        return {"FINISHED"}


class OSM_OT_import_area(bpy.types.Operator):
    bl_idname = "osm.import_area"
    bl_label = "Import Area"
    bl_description = "Downloads the OSM data for the selected area and builds the scene"
    bl_options = {"REGISTER"}

    def execute(self, context):
        if not _online(self):
            return {"CANCELLED"}
        if importer.start_import(context):
            return {"FINISHED"}
        self.report({"ERROR"}, context.scene.osm.status)
        return {"CANCELLED"}


class OSM_OT_clear_import(bpy.types.Operator):
    bl_idname = "osm.clear_import"
    bl_label = "Remove Import"
    bl_description = "Deletes all objects from previous OSM imports"
    bl_options = {"REGISTER"}

    def execute(self, context):
        settings = context.scene.osm
        count = importer._remove_existing_collections()
        preview.remove_preview(context.scene)
        if count:
            settings.status = "Removed {} OSM import(s).".format(count)
        else:
            settings.status = "No OSM import found to remove."
        return {"FINISHED"}


class OSM_OT_setup_preview(bpy.types.Operator):
    bl_idname = "osm.setup_preview"
    bl_label = "Set Up Preview"
    bl_description = (
        "Creates a sun, sky and camera around the import and sets up "
        "material preview and render options"
    )
    bl_options = {"REGISTER"}

    def execute(self, context):
        settings = context.scene.osm
        ok, message = preview.setup_preview(context)
        settings.status = message
        if ok:
            self.report({"INFO"}, message)
            return {"FINISHED"}
        self.report({"ERROR"}, message)
        return {"CANCELLED"}


class OSM_OT_render_preview(bpy.types.Operator):
    bl_idname = "osm.render_preview"
    bl_label = "Render Preview"
    bl_description = "Renders the scene with light and camera (as an image file in background mode)"
    bl_options = {"REGISTER"}

    def execute(self, context):
        scene = context.scene
        settings = scene.osm
        if scene.camera is None or not preview._osm_meshes():
            ok, message = preview.setup_preview(context)
            if not ok:
                settings.status = message
                self.report({"ERROR"}, message)
                return {"CANCELLED"}

        path = preview.default_render_path(context)
        if bpy.app.background:
            try:
                scene.render.filepath = path
                bpy.ops.render.render(write_still=True)
            except Exception as error:
                settings.status = "Error while rendering: {}".format(error)
                self.report({"ERROR"}, settings.status)
                return {"CANCELLED"}
            settings.status = "Preview rendered and saved: {}".format(path)
            self.report({"INFO"}, settings.status)
            return {"FINISHED"}

        settings.status = (
            "Rendering started. F11 shows the image, Alt+S saves it in the render window."
        )
        bpy.ops.render.render("INVOKE_DEFAULT")
        return {"FINISHED"}


CLASSES = (
    OSM_OT_draw_area,
    OSM_OT_apply_bbox,
    OSM_OT_import_area,
    OSM_OT_clear_import,
    OSM_OT_setup_preview,
    OSM_OT_render_preview,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
