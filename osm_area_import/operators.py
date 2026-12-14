"""Operatoren des OSM-Import-Addons."""

from __future__ import annotations

import json

import bpy

from . import importer, preview, session
from .geo import bbox_center, bbox_to_polygon, format_area_info, parse_bbox

OFFLINE_MSG = "Online-Zugriff ist deaktiviert (Einstellungen > System > Netzwerk > Online-Zugriff erlauben)."


def _online(op):
    # Blender < 4.2 kennt online_access nicht
    if getattr(bpy.app, "online_access", True):
        return True
    op.report({"ERROR"}, OFFLINE_MSG)
    return False


class OSM_OT_draw_area(bpy.types.Operator):
    bl_idname = "osm.draw_area"
    bl_label = "Bereich auf Karte zeichnen"
    bl_description = "Öffnet eine OpenStreetMap-Karte im Browser, in der ein Bereich eingezeichnet wird"
    bl_options = {"REGISTER"}

    def execute(self, context):
        if bpy.app.background:
            self.report({"ERROR"}, "Die Kartenauswahl ist im Hintergrundmodus nicht verfügbar.")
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
    bl_label = "BBox übernehmen"
    bl_description = "Übernimmt die eingegebene BBox bzw. den OSM-Link als Importbereich"
    bl_options = {"REGISTER"}

    def execute(self, context):
        settings = context.scene.osm
        bbox = parse_bbox(settings.bbox_text)
        if not bbox:
            settings.status = (
                "Fehler: BBox nicht erkannt. Format: Süd, West, Nord, Ost "
                "(z. B. 52.5200, 13.4050, 52.5215, 13.4070)."
            )
            self.report({"ERROR"}, settings.status)
            return {"CANCELLED"}
        points = bbox_to_polygon(bbox)
        settings.poly_json = json.dumps([[lat, lon] for lat, lon in points])
        settings.area_source = "bbox"
        settings.area_info = format_area_info(points)
        settings.last_lat, settings.last_lon = bbox_center(points)
        settings.status = "BBox übernommen: " + settings.area_info
        return {"FINISHED"}


class OSM_OT_import_area(bpy.types.Operator):
    bl_idname = "osm.import_area"
    bl_label = "Bereich importieren"
    bl_description = "Lädt die OSM-Daten für den gewählten Bereich und baut die Szene auf"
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
    bl_label = "Import entfernen"
    bl_description = "Löscht alle Objekte aus früheren OSM-Importen"
    bl_options = {"REGISTER"}

    def execute(self, context):
        settings = context.scene.osm
        count = importer._remove_existing_collections()
        preview.remove_preview(context.scene)
        if count:
            settings.status = "{} OSM-Import(e) entfernt.".format(count)
        else:
            settings.status = "Kein OSM-Import zum Entfernen gefunden."
        return {"FINISHED"}


class OSM_OT_setup_preview(bpy.types.Operator):
    bl_idname = "osm.setup_preview"
    bl_label = "Vorschau einrichten"
    bl_description = (
        "Erstellt Sonne, Himmel und eine Kamera um den Import und stellt "
        "Materialvorschau sowie Renderoptionen ein"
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
    bl_label = "Vorschau rendern"
    bl_description = "Rendert die Szene mit Licht und Kamera (im Hintergrund als Bilddatei)"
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
                settings.status = "Fehler beim Rendern: {}".format(error)
                self.report({"ERROR"}, settings.status)
                return {"CANCELLED"}
            settings.status = "Vorschau gerendert und gespeichert: {}".format(path)
            self.report({"INFO"}, settings.status)
            return {"FINISHED"}

        settings.status = (
            "Rendering gestartet. F11 zeigt das Bild, im Renderfenster speichert Alt+S."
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
