"""Preview: sun, sky, camera and rendering for the OSM import."""

from __future__ import annotations

import math
import os

import bpy
from mathutils import Vector

COLLECTION_NAME = "OSM Preview"
SUN_NAME = "OSM Sun"
CAMERA_NAME = "OSM Camera"
WORLD_NAME = "OSM Preview Sky"
HAZE_NAME = "OSM Haze"

# View direction of the preview camera (from front right, above).
VIEW_DIRECTION = Vector((0.7, -1.0, 0.5))


def _osm_meshes():
    collection = bpy.data.collections.get("OSM Import")
    if collection is not None:
        meshes = [o for o in collection.all_objects if o.type == "MESH"]
        if meshes:
            return meshes
    return [o for o in bpy.data.objects if o.type == "MESH" and o.get("osm_import")]


def world_bounds(objects):
    """World-space bounding box over all objects."""
    bpy.context.view_layer.update()
    low = Vector((float("inf"),) * 3)
    high = Vector((float("-inf"),) * 3)
    for obj in objects:
        try:
            matrix = obj.matrix_world
            for corner in obj.bound_box:
                point = matrix @ Vector(corner)
                for axis in range(3):
                    low[axis] = min(low[axis], point[axis])
                    high[axis] = max(high[axis], point[axis])
        except Exception:
            continue
    if low.x == float("inf"):
        return None
    return low, high


def _remove_old(scene):
    collection = bpy.data.collections.get(COLLECTION_NAME)
    if collection is None:
        return
    for obj in list(collection.objects):
        data = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if isinstance(data, (bpy.types.Light, bpy.types.Camera)):
            try:
                if data.users == 0:
                    (bpy.data.lights if isinstance(data, bpy.types.Light) else bpy.data.cameras).remove(data)
            except Exception:
                pass
    try:
        bpy.data.collections.remove(collection)
    except Exception:
        pass


def _new_collection(scene):
    collection = bpy.data.collections.new(COLLECTION_NAME)
    scene.collection.children.link(collection)
    return collection


def _make_world(scene, sun=None, size=500.0):
    """Physical sky (Nishita) plus light haze for depth."""
    world = bpy.data.worlds.get(WORLD_NAME)
    if world is None:
        world = bpy.data.worlds.new(WORLD_NAME)
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputWorld")
    background = nodes.new("ShaderNodeBackground")
    links.new(background.outputs["Background"], output.inputs["Surface"])
    try:
        sky = nodes.new("ShaderNodeTexSky")
        types = [e.identifier for e in sky.bl_rna.properties["sky_type"].enum_items]
        # Blender 5: MULTIPLE_SCATTERING, earlier NISHITA
        sky.sky_type = next(t for t in ("MULTIPLE_SCATTERING", "NISHITA") if t in types)
        sky.sun_disc = False
        if sun is not None:
            # Align the sky with the sun lamp
            to_sun = sun.matrix_world.to_quaternion() @ Vector((0.0, 0.0, 1.0))
            sky.sun_elevation = math.asin(max(-1.0, min(1.0, to_sun.z)))
            sky.sun_rotation = math.atan2(to_sun.x, to_sun.y)
        for prop, value in (("air_density", 1.0), ("dust_density", 1.5), ("aerosol_density", 1.5)):
            if hasattr(sky, prop):
                setattr(sky, prop, value)
        links.new(sky.outputs["Color"], background.inputs["Color"])
        background.inputs["Strength"].default_value = 0.3
    except Exception:
        background.inputs["Color"].default_value = (0.55, 0.68, 0.85, 1.0)
        background.inputs["Strength"].default_value = 1.0
    scene.world = world
    return world


def _make_haze(collection, low, high, size):
    """Haze as a bounded volume (a world volume would swallow the sky in
    EEVEE). Visibility scales with the scene size."""
    margin = size * 0.6
    lo = Vector((low.x - margin, low.y - margin, low.z - 1.0))
    hi = Vector((high.x + margin, high.y + margin, high.z + size * 0.4))
    verts = [(x, y, z) for z in (lo.z, hi.z) for y in (lo.y, hi.y) for x in (lo.x, hi.x)]
    faces = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    mesh = bpy.data.meshes.new(HAZE_NAME)
    mesh.from_pydata(verts, [], faces)
    obj = bpy.data.objects.new(HAZE_NAME, mesh)
    collection.objects.link(obj)
    mat = bpy.data.materials.get(HAZE_NAME) or bpy.data.materials.new(HAZE_NAME)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    vol = nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.8, 0.86, 0.95, 1.0)
    vol.inputs["Density"].default_value = max(0.00005, min(0.0008, 0.12 / max(size, 50.0)))
    vol.inputs["Anisotropy"].default_value = 0.5
    links.new(vol.outputs["Volume"], out.inputs["Volume"])
    mesh.materials.append(mat)
    obj.hide_select = True
    try:
        obj.visible_shadow = False
    except Exception:
        pass
    return obj


def _set_engine(scene):
    if bpy.app.background:
        # In background mode Cycles CPU is reliably available.
        candidates = ("CYCLES", "BLENDER_EEVEE", "BLENDER_EEVEE_NEXT")
    else:
        candidates = ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES")
    for engine in candidates:
        try:
            scene.render.engine = engine
            break
        except Exception:
            continue
    try:
        if scene.render.engine.startswith("BLENDER_EEVEE"):
            scene.eevee.taa_render_samples = 64
            scene.eevee.use_raytracing = True
        else:
            scene.cycles.samples = 64
            scene.cycles.use_denoising = True
            scene.cycles.volume_step_rate = 4.0
    except Exception:
        pass
    try:
        scene.view_settings.view_transform = "AgX"
        for look in ("AgX - Medium High Contrast", "Medium High Contrast"):
            try:
                scene.view_settings.look = look
                break
            except Exception:
                continue
    except Exception:
        try:
            scene.view_settings.view_transform = "Filmic"
        except Exception:
            pass


def _material_preview(context):
    """Switches visible 3D views to material preview (textures visible)."""
    try:
        screen = context.screen
        if screen is None:
            return
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.shading.type = "MATERIAL"
    except Exception:
        pass


def remove_preview(scene):
    """Removes the sun, camera and preview collection."""
    _remove_old(scene)


def default_render_path(context):
    """Sensible save location for the preview image."""
    try:
        blend = bpy.data.filepath
        if blend:
            folder = os.path.dirname(blend)
        else:
            folder = bpy.app.tempdir or os.path.expanduser("~")
        return os.path.join(folder, "OSM Preview.png")
    except Exception:
        return ""


def setup_preview(context):
    """Sets up lighting, sky, camera and render options."""
    scene = context.scene
    meshes = _osm_meshes()
    if not meshes:
        return False, "No OSM import found. Please import an area first."

    bounds = world_bounds(meshes)
    if bounds is None:
        return False, "The imported objects contain no geometry."
    low, high = bounds
    center = (low + high) * 0.5
    size = max(high.x - low.x, high.y - low.y, 8.0)
    height = high.z - low.z

    _remove_old(scene)
    collection = _new_collection(scene)

    # Sun
    sun_data = bpy.data.lights.new(SUN_NAME, type="SUN")
    sun_data.energy = 4.5
    sun_data.angle = math.radians(3.0)
    sun_data.color = (1.0, 0.97, 0.92)
    sun = bpy.data.objects.new(SUN_NAME, sun_data)
    collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50), math.radians(5), math.radians(40))

    # Sky
    bpy.context.view_layer.update()
    _make_world(scene, sun, size)
    _make_haze(collection, low, high, size)
    try:
        scene.eevee.volumetric_end = max(200.0, size * 3.0)
        scene.eevee.volumetric_tile_size = "8"
    except Exception:
        pass

    # Camera
    camera_data = bpy.data.cameras.new(CAMERA_NAME)
    camera_data.lens = 35.0
    camera_data.clip_start = 0.5
    camera_data.clip_end = max(5000.0, size * 12.0)
    camera = bpy.data.objects.new(CAMERA_NAME, camera_data)
    collection.objects.link(camera)

    distance = size * 1.5
    target = Vector((center.x, center.y, low.z + min(12.0, max(2.0, height * 0.1))))
    location = target + VIEW_DIRECTION.normalized() * distance
    camera.location = location
    camera.rotation_euler = (target - location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera

    # Render options
    _set_engine(scene)
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1200
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    try:
        scene.render.filepath = default_render_path(context)
    except Exception:
        pass
    _material_preview(context)

    return True, (
        "Preview ready: sun, sky and camera are set up. "
        "F12 renders the image, Alt+S saves it in the render window."
    )
