"""Materialien und Stil-Tabellen fuer den OSM-Import.

Die Materialien nutzen prozedurale PBR-Texturen (Putz, Ziegel, Dachziegel,
Asphalt, Pflaster, Gras, Sand, Wasser, Stein, Holz, Laub). Dadurch braucht das
Add-on keine externen Bilddateien; die Texturen funktionieren in Cycles und
EEVEE und bleiben in jeder Aufloesung scharf.
"""

from __future__ import annotations

import json
import os

import bpy

from .geo import hex_to_rgba, parse_color

FACADE_PALETTE = [
    ("Creme", "#ded6c6"),
    ("Beige", "#cbbca6"),
    ("Hellgrau", "#b8b8b3"),
    ("Grau", "#969691"),
    ("Ziegel", "#a35a43"),
    ("Terrakotta", "#c47a55"),
    ("Weiss", "#e9e5db"),
    ("Taupe", "#9f9280"),
    ("Altbau", "#d3c3a4"),
    ("Schiefer", "#7c8a91"),
    ("Sandstein", "#cdb894"),
    ("Backstein", "#8f4f3a"),
]

ROOF_PALETTE = [
    ("Dunkelgrau", "#454545"),
    ("Grau", "#5d5d5c"),
    ("Anthrazit", "#35383a"),
    ("Ziegelrot", "#8d4632"),
    ("Rotbraun", "#7a3d2c"),
    ("Braun", "#5f4a3a"),
    ("Hellgrau", "#8b8b87"),
]

# CC0-Texturen von Poly Haven (https://polyhaven.com, CC0).
TEXTURE_DIR = os.path.join(os.path.dirname(__file__), "textures")

_PATTERN_TEXTURE = {
    "plaster": "plaster",
    "brick": "brick",
    "stone": "stone",
    "wood": "wood",
    "concrete": "concrete",
    "roof_red": "roof_red",
    "roof_grey": "roof_grey",
    "roof_slate": "roof_slate",
    "asphalt": "asphalt",
    "paving": "paving",
    "grass": "grass",
    "soil": "soil",
    "sand": "soil",
    "gravel": "soil",
    "ground": "concrete",
}

# Wiederholgroesse der Textur in Metern (Box-UVs sind in Metern).
_PATTERN_TILE = {
    "plaster": 2.4,
    "brick": 2.0,
    "stone": 2.6,
    "wood": 1.8,
    "concrete": 3.0,
    "roof_red": 2.0,
    "roof_grey": 2.0,
    "roof_slate": 1.8,
    "asphalt": 6.0,
    "paving": 3.0,
    "grass": 6.0,
    "soil": 8.0,
}

# (Key, Anzeigename, Hex, Z-Offset)
AREA_RULES = [
    (("landuse", "residential"), ("Wohngebiet", "#c2bcae", 0.0040)),
    (("landuse", "industrial"), ("Industrie", "#a9a9a5", 0.0045)),
    (("landuse", "commercial"), ("Gewerbe", "#b4b1aa", 0.0045)),
    (("landuse", "retail"), ("Einzelhandel", "#bcb7ad", 0.0045)),
    (("landuse", "railway"), ("Bahnflaeche", "#9b978f", 0.0040)),
    (("landuse", "construction"), ("Baustelle", "#b9a98c", 0.0040)),
    (("landuse", "brownfield"), ("Brachflaeche", "#a99e88", 0.0040)),
    (("landuse", "greenfield"), ("Gruenland", "#9aa878", 0.0062)),
    (("landuse", "farmland"), ("Ackerland", "#b7a97a", 0.0060)),
    (("landuse", "farmyard"), ("Hof", "#b3a489", 0.0055)),
    (("landuse", "meadow"), ("Wiese", "#8aa66a", 0.0068)),
    (("landuse", "grass"), ("Gras", "#82a064", 0.0068)),
    (("landuse", "orchard"), ("Obstgarten", "#8ca36a", 0.0066)),
    (("landuse", "vineyard"), ("Weinberg", "#92a268", 0.0066)),
    (("landuse", "allotments"), ("Kleingaerten", "#94a274", 0.0064)),
    (("landuse", "cemetery"), ("Friedhof", "#8d9b7c", 0.0070)),
    (("landuse", "quarry"), ("Steinbruch", "#9d988e", 0.0060)),
    (("landuse", "landfill"), ("Deponie", "#9b9588", 0.0055)),
    (("landuse", "village_green"), ("Dorngruen", "#86a165", 0.0070)),
    (("landuse", "recreation_ground"), ("Freizeitflaeche", "#8ca56b", 0.0068)),
    (("landuse", "plant_nursery"), ("Baumschule", "#95a574", 0.0064)),
    (("natural", "wood"), ("Wald", "#4f6b3f", 0.0080)),
    (("natural", "scrub"), ("Gebuesch", "#62784c", 0.0076)),
    (("natural", "heath"), ("Heide", "#8a8f5e", 0.0072)),
    (("natural", "grassland"), ("Gruenland", "#8ba36c", 0.0070)),
    (("natural", "wetland"), ("Feuchtgebiet", "#6f8060", 0.0072)),
    (("natural", "sand"), ("Sand", "#d3c296", 0.0064)),
    (("natural", "beach"), ("Strand", "#d8c79c", 0.0064)),
    (("natural", "shingle"), ("Kies", "#b9b2a3", 0.0064)),
    (("natural", "bare_rock"), ("Fels", "#8e8a83", 0.0060)),
    (("natural", "glacier"), ("Gletscher", "#c7d8dd", 0.0060)),
    (("natural", "mud"), ("Schlamm", "#7e765f", 0.0064)),
    (("leisure", "park"), ("Park", "#79a05f", 0.0082)),
    (("leisure", "garden"), ("Garten", "#7fa262", 0.0080)),
    (("leisure", "pitch"), ("Sportplatz", "#649150", 0.0086)),
    (("leisure", "playground"), ("Spielplatz", "#a8a173", 0.0082)),
    (("leisure", "golf_course"), ("Golfplatz", "#76a05e", 0.0080)),
    (("leisure", "common"), ("Allmende", "#82a267", 0.0080)),
    (("leisure", "nature_reserve"), ("Naturschutz", "#6f8c5a", 0.0080)),
    (("leisure", "sports_centre"), ("Sportzentrum", "#7a9a63", 0.0078)),
    (("leisure", "track"), ("Sportbahn", "#b06a4f", 0.0078)),
    (("leisure", "dog_park"), ("Hundepark", "#8b9d6a", 0.0080)),
    (("amenity", "parking"), ("Parkplatz", "#77787a", 0.0052)),
    (("railway", "platform"), ("Bahnsteig", "#a8a7a2", 0.0060)),
    (("highway", "pedestrian"), ("Fussgaengerzone", "#b5ac9c", 0.0056)),
]


def area_style(tags):
    """Liefert (style_key, label, rgba, z_offset) oder None."""
    for (key, value), (label, color, z) in AREA_RULES:
        if tags.get(key) == value:
            rgba = hex_to_rgba(color)
            if rgba is None:
                continue
            return ("area_" + key + "_" + value, label, rgba, z)
    return None


ROAD_STYLES = {
    "motorway": (13.0, "Autobahn", "#3d3d40"),
    "motorway_link": (7.0, "Autobahnauffahrt", "#3d3d40"),
    "trunk": (11.5, "Schnellstrasse", "#414144"),
    "trunk_link": (7.0, "Auffahrt", "#414144"),
    "primary": (10.0, "Hauptstrasse", "#454548"),
    "primary_link": (6.5, "Auffahrt", "#454548"),
    "secondary": (9.0, "Nebenstrasse", "#48484b"),
    "secondary_link": (6.0, "Auffahrt", "#48484b"),
    "tertiary": (8.0, "Strasse", "#4b4b4e"),
    "tertiary_link": (5.5, "Auffahrt", "#4b4b4e"),
    "unclassified": (6.5, "Strasse", "#515154"),
    "residential": (6.2, "Wohnstrasse", "#515154"),
    "living_street": (5.5, "Spielstrasse", "#5a5a5c"),
    "service": (4.0, "Weg", "#555557"),
    "pedestrian": (5.0, "Fussweg", "#8f887a"),
    "footway": (2.0, "Gehweg", "#a49d90"),
    "sidewalk": (2.0, "Gehweg", "#a49d90"),
    "path": (1.6, "Pfad", "#8a7a5d"),
    "cycleway": (2.2, "Radweg", "#7b5548"),
    "steps": (2.2, "Treppe", "#8d8c88"),
    "track": (3.0, "Feldweg", "#95876a"),
    "bridleway": (2.0, "Reitweg", "#8a7a5d"),
    "corridor": (2.0, "Durchgang", "#a09a90"),
    "busway": (5.0, "Busspur", "#4c4c4f"),
    "raceway": (7.0, "Rennbahn", "#49494c"),
    "escape": (4.0, "Notspur", "#8a8172"),
    "road": (5.0, "Strasse", "#555557"),
    "construction": (5.0, "Baustrasse", "#857a66"),
    "proposed": (5.0, "Geplant", "#77776f"),
}

ROAD_DEFAULT = (4.5, "Weg", "#6b675f")

RAIL_COLOR = "#4a4643"
RAIL_DEFAULT_WIDTH = 2.8

WATER_COLOR = "#31596e"
WATERWAY_COLOR = "#2f566b"
WATERWAY_WIDTHS = {
    "river": 12.0,
    "canal": 8.0,
    "stream": 3.0,
    "drain": 1.5,
    "ditch": 1.5,
    "brook": 2.0,
}

BARRIER_STYLES = {
    "wall": ("Mauer", "#a09a8e", 0.35, 1.5),
    "retaining_wall": ("Stuetzmauer", "#8f8a80", 0.45, 1.8),
    "city_wall": ("Stadtmauer", "#948e82", 0.8, 4.0),
    "fence": ("Zaun", "#5f5c56", 0.08, 1.3),
    "guard_rail": ("Leitplanke", "#8c8f92", 0.12, 0.8),
    "hedge": ("Hecke", "#4d6a3c", 1.1, 1.6),
}

WINDOW_COLOR = (0.018, 0.028, 0.045, 1.0)
WINDOW_ROUGHNESS = 0.08
WINDOW_METALLIC = 0.35

CURTAIN_TINTS = [
    ("Blaugrau", "#1b2733"), ("Gruengrau", "#1c2a28"), ("Graphit", "#202326"),
    ("Bronze", "#2b241d"), ("Silberblau", "#2a3540"),
]
FRAME_COLORS = [
    ("Weiss", "#e9e7e1"), ("Weiss", "#e9e7e1"), ("Anthrazit", "#383b3e"),
    ("Grau", "#8e9092"), ("Braun", "#5a4433"),
]
DOOR_COLORS = [
    ("Eiche", "#6e4f33"), ("Nuss", "#4a3525"), ("Gruen", "#2f4a3b"),
    ("Anthrazit", "#33363a"), ("Rot", "#6d2a24"), ("Blau", "#2c3d55"),
]
FASCIA_COLORS = [
    ("Schwarz", "#1e1f21"), ("Weiss", "#e4e2dc"), ("Bordeaux", "#5e1f24"),
    ("Dunkelgruen", "#1f3a2c"), ("Marine", "#1d2c45"),
]
# kind: (Materialname, Farbe, Rauheit, Metallic, Muster)
FURNITURE_MATERIALS = {
    "metal_dark": ("Metall lackiert", "#2e3235", 0.45, 0.6, None),
    "steel": ("Stahl verzinkt", "#9a9ea1", 0.35, 1.0, None),
    "wood": ("Holz Bank", "#7a5a3a", 0.7, 0.0, "wood"),
    "red": ("Hydrant", "#a3241d", 0.4, 0.2, None),
    "yellow": ("Briefkasten", "#f2c200", 0.35, 0.1, None),
    "cabinet": ("Schaltkasten", "#a7ab9f", 0.55, 0.3, None),
    "glass": ("Glas Wartehalle", "#7f8e93", 0.05, 0.0, None),
    "concrete": ("Beton Moebel", "#a19d95", 0.85, 0.0, "concrete"),
    "lamp_light": ("Lampenlicht", "#fff1d6", 0.3, 0.0, None),
    "signal_red": ("Ampel Rot", "#c81e14", 0.3, 0.0, None),
    "signal_green": ("Ampel Gruen", "#1fa83c", 0.3, 0.0, None),
    "sign_red": ("Schild Rot", "#c8211a", 0.4, 0.0, None),
    "sign_white": ("Schild Weiss", "#f0efea", 0.4, 0.0, None),
    "green": ("Gruen lackiert", "#2a5a3a", 0.45, 0.2, None),
    "usps": ("Briefkasten USPS", "#1f3b73", 0.4, 0.2, None),
    "tank_wood": ("Holz Wassertank", "#6b5641", 0.85, 0.0, "wood"),
    "tank_roof": ("Dach Wassertank", "#2f2c29", 0.7, 0.3, None),
    "subway_hole": ("Treppenschacht", "#050505", 0.9, 0.0, None),
    "subway_globe": ("Laterne Gruen", "#3fbf5a", 0.3, 0.0, None),
    "flag_us": ("Fahne", "#b0262f", 0.8, 0.0, None),
    "bike_blue": ("Leihrad Station", "#0d5ea8", 0.4, 0.3, None),
    "manhole": ("Gusseisen", "#3a3a3a", 0.6, 0.8, None),
}

TREE_TRUNK = "#5a4632"
TREE_LEAVES = ["#3f5d33", "#496b39", "#547440", "#3a5530", "#617c46"]
GROUND_COLOR = "#8b8a7f"

# Muster, die pro Kategorie verwendet werden.
ROAD_ASPHALT = {
    "motorway", "motorway_link", "trunk", "trunk_link", "primary",
    "primary_link", "secondary", "secondary_link", "tertiary",
    "tertiary_link", "unclassified", "residential", "living_street",
    "service", "busway", "raceway", "escape", "road", "construction",
    "proposed", "cycleway",
}
ROAD_PAVING = {"pedestrian", "footway", "sidewalk", "corridor"}
ROAD_GRAVEL = {"path", "track", "bridleway"}

GRASS_KEYS = (
    "grass", "park", "wood", "meadow", "orchard", "vineyard", "allotments",
    "cemetery", "village_green", "recreation", "plant_nursery", "scrub",
    "heath", "wetland", "golf", "common", "nature_reserve", "sports_centre",
    "dog_park", "garden", "greenfield",
)
SAND_KEYS = ("sand", "beach", "shingle", "quarry", "glacier", "bare_rock")
SOIL_KEYS = ("farmland", "farmyard", "brownfield", "construction", "landfill")

# Bump-Staerke und -Distanz je Muster (in Metern).
_PATTERN_BUMP = {
    "plaster": (0.14, 0.012),
    "brick": (0.28, 0.015),
    "roof_tiles": (0.32, 0.018),
    "metal": (0.12, 0.012),
    "asphalt": (0.18, 0.012),
    "paving": (0.22, 0.014),
    "grass": (0.35, 0.03),
    "foliage": (0.22, 0.02),
    "sand": (0.2, 0.015),
    "water": (0.3, 0.12),
    "stone": (0.3, 0.02),
    "wood": (0.25, 0.01),
    "bark": (0.4, 0.03),
    "hedge": (0.45, 0.04),
    "gravel": (0.25, 0.015),
    "soil": (0.16, 0.02),
    "bitumen": (0.1, 0.01),
    "ground": (0.18, 0.015),
}


def _shade(rgba, factor):
    """Helligkeitsvariante einer linearen Farbe."""
    r = min(1.0, max(0.0, float(rgba[0]) * factor))
    g = min(1.0, max(0.0, float(rgba[1]) * factor))
    b = min(1.0, max(0.0, float(rgba[2]) * factor))
    a = rgba[3] if len(rgba) > 3 else 1.0
    return (r, g, b, a)


def _out(node, *names):
    for name in names:
        sock = node.outputs.get(name)
        if sock is not None:
            return sock
    return node.outputs[0]


def _in(node, *names):
    for name in names:
        sock = node.inputs.get(name)
        if sock is not None:
            return sock
    return node.inputs[0]


def _set_input(node, name, value):
    sock = node.inputs.get(name)
    if sock is not None:
        try:
            sock.default_value = value
        except Exception:
            pass


def _set_input_any(node, names, value):
    for name in names:
        sock = node.inputs.get(name)
        if sock is not None:
            try:
                sock.default_value = value
                return
            except Exception:
                pass


class MaterialLibrary:
    """Erzeugt und cached Blender-Materialien nach Namen."""

    def __init__(self, textures=True):
        self._cache = {}
        self.textures = bool(textures)

    # -- Basismaterial -----------------------------------------------------

    def solid(
        self,
        name,
        color,
        roughness=0.78,
        metallic=0.0,
        bump=0.0,
        bump_scale=3.0,
        emission=None,
        emission_strength=0.0,
        pattern=None,
        pattern_scale=1.0,
        pattern_space="uv",
        tint_strength=0.0,
    ):
        cached = self._cache.get(name)
        if cached is not None:
            return cached

        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = bpy.data.materials.new(name)
        try:
            mat.use_nodes = True
        except Exception:
            pass

        if not mat.node_tree:
            self._cache[name] = mat
            return mat

        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        bsdf = nodes.get("Principled BSDF")
        if bsdf is None:
            for node in nodes:
                if node.type == "BSDF_PRINCIPLED":
                    bsdf = node
                    break
        if bsdf is None:
            bsdf = nodes.new("ShaderNodeBsdfPrincipled")

        # Alte selbst erzeugte Nodes entfernen, damit Muster beim erneuten
        # Import sauber neu aufgebaut werden. Vergleich ueber den Namen, weil
        # Blender fuer denselben Node neue Python-Wrapper liefern kann.
        keep_names = {bsdf.name}
        for node in list(nodes):
            if node.type == "OUTPUT_MATERIAL":
                continue
            if node.name in keep_names:
                continue
            try:
                nodes.remove(node)
            except Exception:
                pass
        output = None
        for node in nodes:
            if node.type == "OUTPUT_MATERIAL":
                output = node
                break
        if output is not None:
            try:
                links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
            except Exception:
                pass

        if isinstance(color, str):
            rgba = parse_color(color) or (0.5, 0.5, 0.5, 1.0)
        else:
            rgba = tuple(color)
            if len(rgba) == 3:
                rgba = (rgba[0], rgba[1], rgba[2], 1.0)

        _set_input(bsdf, "Base Color", rgba)
        _set_input(bsdf, "Roughness", float(roughness))
        _set_input(bsdf, "Metallic", float(metallic))
        if emission is not None:
            _set_input(bsdf, "Emission Color", emission)
            _set_input(bsdf, "Emission", emission)
            _set_input(bsdf, "Emission Strength", float(emission_strength))
        try:
            mat.diffuse_color = rgba
        except Exception:
            pass

        if self.textures and pattern:
            image_result = self._build_image_pattern(
                nodes, links, rgba, pattern, pattern_scale, pattern_space, tint_strength
            )
            if image_result is not None:
                color_socket, normal_socket, rough_socket = image_result
                if color_socket is not None:
                    try:
                        links.new(color_socket, _in(bsdf, "Base Color"))
                    except Exception:
                        pass
                if normal_socket is not None:
                    try:
                        links.new(normal_socket, _in(bsdf, "Normal"))
                    except Exception:
                        pass
                if rough_socket is not None:
                    try:
                        links.new(rough_socket, _in(bsdf, "Roughness"))
                    except Exception:
                        pass
            else:
                color_socket, height_socket = self._build_pattern(
                    nodes, links, rgba, pattern, pattern_scale, pattern_space
                )
                if color_socket is not None:
                    try:
                        links.new(color_socket, _in(bsdf, "Base Color"))
                    except Exception:
                        pass
                if height_socket is not None:
                    strength, distance = _PATTERN_BUMP.get(pattern, (0.15, 0.015))
                    try:
                        bmp = nodes.new("ShaderNodeBump")
                        _set_input(bmp, "Strength", strength)
                        _set_input(bmp, "Distance", distance)
                        links.new(height_socket, _in(bmp, "Height"))
                        links.new(bmp.outputs["Normal"], _in(bsdf, "Normal"))
                    except Exception:
                        pass
        elif self.textures and bump > 0.0:
            try:
                tex = nodes.new("ShaderNodeTexNoise")
                _set_input(tex, "Scale", float(bump_scale))
                _set_input(tex, "Detail", 4.0)
                _set_input(tex, "Roughness", 0.55)
                coord = nodes.new("ShaderNodeTexCoord")
                links.new(coord.outputs["Object"], _in(tex, "Vector"))
                bmp = nodes.new("ShaderNodeBump")
                _set_input(bmp, "Strength", float(bump))
                _set_input(bmp, "Distance", 0.03)
                links.new(_out(tex, "Factor", "Fac"), _in(bmp, "Height"))
                links.new(bmp.outputs["Normal"], _in(bsdf, "Normal"))
            except Exception:
                pass

        try:
            mat["osm_textured"] = bool(self.textures and pattern)
            # Parameter fuer andere Engines (glTF kann die Knotenbaeume nicht uebertragen)
            texture = _PATTERN_TEXTURE.get(pattern) if pattern else None
            mat["osm_props"] = json.dumps({
                "color": [round(float(c), 5) for c in rgba],
                "roughness": float(roughness),
                "metallic": float(metallic),
                "pattern": pattern or "",
                "texture": texture or "",
                "tile": (_PATTERN_TILE.get(texture, 3.0) / max(0.05, float(pattern_scale or 1.0))) if texture else 0.0,
                "tint": float(tint_strength),
                "space": pattern_space,
                "emission": [round(float(c), 5) for c in emission] if emission is not None else None,
                "emission_strength": float(emission_strength),
            })
        except Exception:
            pass
        self._cache[name] = mat
        return mat

    # -- Muster ------------------------------------------------------------

    def _image(self, name, kind):
        filename = "{}_{}.jpg".format(name, kind)
        path = os.path.join(TEXTURE_DIR, filename)
        if not os.path.isfile(path):
            return None
        image = bpy.data.images.get(filename)
        if image is None:
            try:
                image = bpy.data.images.load(path, check_existing=True)
            except Exception:
                return None
        if image is None:
            return None
        try:
            image.colorspace_settings.name = "sRGB" if kind == "diff" else "Non-Color"
        except Exception:
            pass
        return image

    def _build_image_pattern(self, nodes, links, rgba, pattern, scale, space,
                             tint_strength):
        """Foto-Textur (Diffuse, Normal, Rauheit) oder None, falls nicht vorhanden."""
        texture = _PATTERN_TEXTURE.get(pattern)
        if not texture:
            return None
        diffuse = self._image(texture, "diff")
        if diffuse is None:
            return None

        tile = _PATTERN_TILE.get(texture, 3.0) / max(0.05, float(scale or 1.0))
        vec = self._uv_vector(nodes, links, 1.0 / tile, space)

        tex = nodes.new("ShaderNodeTexImage")
        tex.image = diffuse
        tex.extension = "REPEAT"
        tex.interpolation = "Linear"
        links.new(vec, _in(tex, "Vector"))
        color = _out(tex, "Color")

        if tint_strength > 0.0:
            mix = nodes.new("ShaderNodeMixRGB")
            mix.blend_type = "MULTIPLY"
            mix.inputs[0].default_value = float(min(1.0, tint_strength))
            links.new(color, mix.inputs[1])
            mix.inputs[2].default_value = rgba
            color = mix.outputs[0]

        normal_socket = None
        normal_image = self._image(texture, "nor")
        if normal_image is not None:
            ntex = nodes.new("ShaderNodeTexImage")
            ntex.image = normal_image
            ntex.extension = "REPEAT"
            links.new(vec, _in(ntex, "Vector"))
            nmap = nodes.new("ShaderNodeNormalMap")
            _set_input(nmap, "Strength", 1.0)
            links.new(_out(ntex, "Color"), _in(nmap, "Color"))
            normal_socket = nmap.outputs["Normal"]

        rough_socket = None
        rough_image = self._image(texture, "rough")
        if rough_image is not None:
            rtex = nodes.new("ShaderNodeTexImage")
            rtex.image = rough_image
            rtex.extension = "REPEAT"
            links.new(vec, _in(rtex, "Vector"))
            rough_socket = _out(rtex, "Color")

        return color, normal_socket, rough_socket

    def _uv_vector(self, nodes, links, scale, space="uv"):
        coord = nodes.new("ShaderNodeTexCoord")
        mapping = nodes.new("ShaderNodeMapping")
        _set_input(mapping, "Scale", (scale, scale, scale))
        socket = coord.outputs.get("UV" if space == "uv" else "Object")
        if socket is None:
            socket = coord.outputs["UV"]
        links.new(socket, _in(mapping, "Vector"))
        return _out(mapping, "Vector")

    def _ramp(self, nodes, links, fac, dark, light, p0=0.3, p1=0.7):
        ramp = nodes.new("ShaderNodeValToRGB")
        elements = ramp.color_ramp.elements
        elements[0].position = p0
        elements[0].color = dark
        elements[1].position = p1
        elements[1].color = light
        links.new(fac, _in(ramp, "Factor", "Fac"))
        return _out(ramp, "Color")

    def _noise(self, nodes, links, vec, scale, detail=4.0, roughness=0.55,
               distortion=0.0):
        node = nodes.new("ShaderNodeTexNoise")
        _set_input(node, "Scale", float(scale))
        _set_input(node, "Detail", float(detail))
        _set_input(node, "Roughness", float(roughness))
        _set_input(node, "Distortion", float(distortion))
        links.new(vec, _in(node, "Vector"))
        return _out(node, "Factor", "Fac")

    def _brick(self, nodes, links, vec, rgba, mortar_factor, width, height,
               brick_scale=1.0):
        node = nodes.new("ShaderNodeTexBrick")
        _set_input(node, "Color1", _shade(rgba, 1.05))
        _set_input(node, "Color2", _shade(rgba, 0.87))
        _set_input(node, "Mortar", _shade(rgba, mortar_factor))
        _set_input(node, "Scale", float(brick_scale))
        _set_input(node, "Mortar Size", 0.012)
        _set_input(node, "Mortar Smooth", 0.2)
        _set_input(node, "Brick Width", float(width))
        _set_input(node, "Row Height", float(height))
        try:
            node.offset = 0.5
        except Exception:
            pass
        links.new(vec, _in(node, "Vector"))
        return _out(node, "Color"), _out(node, "Factor", "Fac")

    def _build_pattern(self, nodes, links, rgba, pattern, scale, space="uv"):
        """Liefert (Farbsocket oder None, Hoehensocket oder None)."""
        vec = self._uv_vector(nodes, links, scale, space)

        if pattern == "plaster":
            fac = self._noise(nodes, links, vec, 7.0, 4.0, 0.55)
            return self._ramp(nodes, links, fac, _shade(rgba, 0.90),
                              _shade(rgba, 1.07), 0.3, 0.7), fac

        if pattern == "brick":
            return self._brick(nodes, links, vec, rgba, 0.55, 0.5, 0.22)

        if pattern == "roof_tiles":
            return self._brick(nodes, links, vec, rgba, 0.45, 0.45, 0.18)

        if pattern == "paving":
            return self._brick(nodes, links, vec, rgba, 0.62, 0.5, 0.5)

        if pattern == "metal":
            wave = nodes.new("ShaderNodeTexWave")
            try:
                wave.bands_direction = "X"
            except Exception:
                pass
            _set_input(wave, "Scale", 3.0)
            _set_input(wave, "Distortion", 0.8)
            _set_input(wave, "Detail", 2.0)
            links.new(vec, _in(wave, "Vector"))
            fac = _out(wave, "Factor", "Fac")
            return self._ramp(nodes, links, fac, _shade(rgba, 0.88),
                              _shade(rgba, 1.10), 0.25, 0.75), fac

        if pattern == "asphalt":
            fac = self._noise(nodes, links, vec, 38.0, 3.0, 0.6)
            color = self._ramp(nodes, links, fac, _shade(rgba, 0.82),
                               _shade(rgba, 1.18), 0.25, 0.75)
            return color, fac

        if pattern == "gravel":
            vor = nodes.new("ShaderNodeTexVoronoi")
            _set_input(vor, "Scale", 34.0)
            _set_input(vor, "Randomness", 1.0)
            links.new(vec, _in(vor, "Vector"))
            fac = _out(vor, "Distance")
            color = self._ramp(nodes, links, fac, _shade(rgba, 0.78),
                               _shade(rgba, 1.15), 0.05, 0.55)
            return color, fac

        if pattern == "grass":
            fac = self._noise(nodes, links, vec, 16.0, 6.0, 0.7)
            color = self._ramp(nodes, links, fac, _shade(rgba, 0.74),
                               _shade(rgba, 1.16), 0.25, 0.75)
            fine = self._noise(nodes, links, vec, 55.0, 3.0, 0.6)
            return color, fine

        if pattern == "foliage":
            fac = self._noise(nodes, links, vec, 24.0, 8.0, 0.72)
            color = self._ramp(nodes, links, fac, _shade(rgba, 0.72),
                               _shade(rgba, 1.2), 0.3, 0.7)
            fine = self._noise(nodes, links, vec, 70.0, 4.0, 0.65)
            return color, fine

        if pattern == "sand":
            fac = self._noise(nodes, links, vec, 55.0, 3.0, 0.5)
            return self._ramp(nodes, links, fac, _shade(rgba, 0.88),
                              _shade(rgba, 1.10), 0.3, 0.7), fac

        if pattern == "stone":
            vor = nodes.new("ShaderNodeTexVoronoi")
            _set_input(vor, "Scale", 5.0)
            _set_input(vor, "Randomness", 1.0)
            links.new(vec, _in(vor, "Vector"))
            fac = _out(vor, "Distance")
            color = self._ramp(nodes, links, fac, _shade(rgba, 0.78),
                               _shade(rgba, 1.15), 0.02, 0.5)
            return color, fac

        if pattern == "wood":
            wave = nodes.new("ShaderNodeTexWave")
            try:
                wave.bands_direction = "X"
            except Exception:
                pass
            _set_input(wave, "Scale", 7.0)
            _set_input(wave, "Distortion", 4.0)
            _set_input(wave, "Detail", 2.0)
            links.new(vec, _in(wave, "Vector"))
            fac = _out(wave, "Factor", "Fac")
            return self._ramp(nodes, links, fac, _shade(rgba, 0.8),
                              _shade(rgba, 1.12), 0.2, 0.8), fac

        if pattern == "bark":
            wave = nodes.new("ShaderNodeTexWave")
            try:
                wave.bands_direction = "X"
            except Exception:
                pass
            _set_input(wave, "Scale", 16.0)
            _set_input(wave, "Distortion", 6.0)
            _set_input(wave, "Detail", 2.0)
            links.new(vec, _in(wave, "Vector"))
            fac = _out(wave, "Factor", "Fac")
            return self._ramp(nodes, links, fac, _shade(rgba, 0.78),
                              _shade(rgba, 1.12), 0.2, 0.8), fac

        if pattern == "hedge":
            fac = self._noise(nodes, links, vec, 14.0, 8.0, 0.75)
            color = self._ramp(nodes, links, fac, _shade(rgba, 0.75),
                               _shade(rgba, 1.15), 0.3, 0.7)
            fine = self._noise(nodes, links, vec, 60.0, 5.0, 0.7)
            return color, fine

        if pattern == "bitumen":
            fac = self._noise(nodes, links, vec, 20.0, 3.0, 0.55)
            return self._ramp(nodes, links, fac, _shade(rgba, 0.94),
                              _shade(rgba, 1.05), 0.3, 0.7), fac

        if pattern == "water":
            fac = self._noise(nodes, links, vec, 1.5, 4.0, 0.55, 2.0)
            color = self._ramp(nodes, links, fac, _shade(rgba, 0.9),
                               _shade(rgba, 1.08), 0.3, 0.7)
            return color, fac

        if pattern == "curtain":
            node = nodes.new("ShaderNodeTexBrick")
            _set_input(node, "Color1", (0.20, 0.31, 0.39, 1.0))
            _set_input(node, "Color2", (0.12, 0.21, 0.28, 1.0))
            _set_input(node, "Mortar", (0.16, 0.17, 0.18, 1.0))
            _set_input(node, "Scale", 1.0)
            _set_input(node, "Mortar Size", 0.035)
            _set_input(node, "Brick Width", 1.6)
            _set_input(node, "Row Height", 0.9)
            try:
                node.offset = 0.0
            except Exception:
                pass
            links.new(vec, _in(node, "Vector"))
            return _out(node, "Color"), _out(node, "Factor", "Fac")

        # soil / ground
        fac = self._noise(nodes, links, vec, 8.0, 4.0, 0.6)
        color = self._ramp(nodes, links, fac, _shade(rgba, 0.86),
                           _shade(rgba, 1.08), 0.3, 0.7)
        return color, fac

    # -- Spezialisierte Materialien ---------------------------------------

    def facade(self, tags, seed, grid=None):
        """Fassadenmaterial; grid = "punched" / "curtain" malt Fenster ins Material."""
        if grid == "curtain":
            return self._curtain_wall(tags, seed)
        custom = parse_color(tags.get("building:colour"))
        material = (tags.get("building:material") or "").lower()
        palette_name = None
        tint_strength = 0.0
        if custom is not None:
            hexcode = str(tags.get("building:colour")).strip().lower()
            safe = "".join(c for c in hexcode if c.isalnum())[:24]
            base_name = "OSM Fassade " + safe
            base_color = custom
            tint_strength = 0.45
        else:
            palette_name, hexcode = FACADE_PALETTE[seed % len(FACADE_PALETTE)]
            base_name = "OSM Fassade " + palette_name
            base_color = _srgb_hex_to_tuple(hexcode)

        pattern = "plaster"
        roughness = 0.82
        metallic = 0.0
        if material in ("glass", "mirror", "curtain_wall"):
            pattern = "curtain"
            roughness = 0.16
            metallic = 0.45
        elif material in ("brick", "brickwork", "clay", "terracotta"):
            pattern = "brick"
        elif material in ("stone", "sandstone", "limestone", "marble", "granite"):
            pattern = "stone"
        elif material in ("wood", "timber"):
            pattern = "wood"
        elif material in ("concrete", "cement"):
            pattern = "concrete"
        elif palette_name == "Backstein":
            pattern = "brick"
        elif palette_name in ("Ziegel", "Terrakotta"):
            pattern = "brick"
        elif palette_name == "Sandstein":
            pattern = "stone"
        elif palette_name in ("Grau", "Hellgrau", "Schiefer"):
            pattern = "concrete"
            tint_strength = max(tint_strength, 0.3)
        else:
            pattern = "plaster"
            tint_strength = max(tint_strength, 0.5)

        name = base_name
        if pattern == "brick" and palette_name != "Backstein":
            name += " Ziegel"
        elif pattern == "stone":
            name += " Stein"
        elif pattern == "wood":
            name += " Holz"
        elif pattern == "concrete":
            name += " Beton"
        elif pattern == "curtain":
            name += " Glas"

        if grid == "punched":
            name += " Fensterraster"
        mat = self.solid(
            name,
            base_color,
            roughness=roughness,
            metallic=metallic,
            pattern=pattern,
            tint_strength=tint_strength,
        )
        if grid == "punched":
            self._window_grid(mat, "punched")
        return mat

    def _curtain_wall(self, tags, seed):
        custom = parse_color(tags.get("building:colour"))
        if custom is not None:
            safe = "".join(c for c in str(tags.get("building:colour")).lower() if c.isalnum())[:24]
            # Getagte Farbe = Toenung des Glases (dunkel, damit es spiegelt)
            glass = tuple(c * 0.35 for c in custom[:3]) + (1.0,)
            name = "OSM Vorhangfassade " + safe
        else:
            label, hexcode = CURTAIN_TINTS[seed % len(CURTAIN_TINTS)]
            glass = _srgb_hex_to_tuple(hexcode)
            name = "OSM Vorhangfassade " + label
        # Pfosten und Bruestungen: dunkles, opakes Glas bzw. eloxiertes Aluminium
        mat = self.solid(name, tuple(c * 0.6 for c in glass[:3]) + (1.0,), roughness=0.3, metallic=0.85)
        self._window_grid(mat, "curtain", glass)
        return mat

    def _window_grid(self, mat, kind, glass_rgba=None):
        """Fensterraster im Shader (UV: u = Meter entlang der Wand, v = Hoehe).

        Fuer hohe Gebaeude statt Einzelgeometrie: kostet keine Polygone.
        """
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        if nodes.get("OSM Fensterraster"):
            return
        bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            return
        curtain = kind == "curtain"
        try:
            props = json.loads(mat.get("osm_props", "{}"))
            props["grid"] = kind
            props["glass"] = [round(float(c), 5) for c in (glass_rgba or (0.03, 0.05, 0.07, 1.0))]
            mat["osm_props"] = json.dumps(props)
        except Exception:
            pass
        col_w, floor_h = (1.5, 4.0) if curtain else (3.0, 3.5)
        x0, x1 = (0.035, 0.965) if curtain else (0.29, 0.71)
        y0, y1 = (0.17, 0.99) if curtain else (0.27, 0.8)
        ground = 3.8  # Erdgeschoss bekommt echte Geometrie (Tueren, Schaufenster)

        def math_node(op, a, b=None):
            node = nodes.new("ShaderNodeMath")
            node.operation = op
            for idx, val in enumerate((a, b)):
                if val is None:
                    continue
                if isinstance(val, (int, float)):
                    node.inputs[idx].default_value = float(val)
                else:
                    links.new(val, node.inputs[idx])
            return node.outputs[0]

        def band(value, lo, hi):
            return math_node("MULTIPLY", math_node("GREATER_THAN", value, lo), math_node("LESS_THAN", value, hi))

        def linked(name):
            sock = _in(bsdf, name)
            return sock.links[0].from_socket if sock is not None and sock.is_linked else None

        try:
            coord = nodes.new("ShaderNodeTexCoord")
            coord.name = "OSM Fensterraster"
            sep = nodes.new("ShaderNodeSeparateXYZ")
            links.new(coord.outputs["UV"], sep.inputs[0])
            u, v = sep.outputs[0], sep.outputs[1]
            cu = math_node("DIVIDE", u, col_w)
            cv = math_node("DIVIDE", v, floor_h)
            fu, fv = math_node("FRACT", cu), math_node("FRACT", cv)
            above = math_node("GREATER_THAN", v, ground)
            win = math_node("MULTIPLY", math_node("MULTIPLY", band(fu, x0, x1), band(fv, y0, y1)), above)

            cell = nodes.new("ShaderNodeCombineXYZ")
            links.new(math_node("FLOOR", cu), cell.inputs[0])
            links.new(math_node("FLOOR", cv), cell.inputs[1])
            noise = nodes.new("ShaderNodeTexWhiteNoise")
            try:
                noise.noise_dimensions = "3D"
            except Exception:
                pass
            links.new(cell.outputs[0], _in(noise, "Vector"))
            ramp = nodes.new("ShaderNodeValToRGB")
            links.new(_out(noise, "Value"), ramp.inputs["Fac"])
            elems = ramp.color_ramp.elements
            if curtain:
                g = glass_rgba or (0.03, 0.05, 0.07, 1.0)
                elems[0].color = g
                elems[1].color = tuple(c * 1.35 for c in g[:3]) + (1.0,)
            else:
                elems[0].color = (0.012, 0.016, 0.022, 1.0)
                elems[1].color = (0.05, 0.055, 0.06, 1.0)
                mid = elems.new(0.82)
                mid.color = (0.03, 0.035, 0.045, 1.0)
                warm = elems.new(0.93)  # Vorhaenge / Jalousien
                warm.color = (0.16, 0.14, 0.115, 1.0)
            ramp.color_ramp.interpolation = "CONSTANT"

            wall_color = linked("Base Color")
            mix = nodes.new("ShaderNodeMixRGB")
            if wall_color is not None:
                links.new(wall_color, mix.inputs[1])
            else:
                mix.inputs[1].default_value = tuple(_in(bsdf, "Base Color").default_value)
            if not curtain:
                # heller Fensterrahmen um jede Oeffnung
                outer = math_node("MULTIPLY", math_node("MULTIPLY", band(fu, x0 - 0.012, x1 + 0.012),
                                                        band(fv, y0 - 0.02, y1 + 0.01)), above)
                frame = nodes.new("ShaderNodeMixRGB")
                links.new(outer, frame.inputs[0])
                if wall_color is not None:
                    links.new(wall_color, frame.inputs[1])
                else:
                    frame.inputs[1].default_value = mix.inputs[1].default_value
                frame.inputs[2].default_value = (0.32, 0.31, 0.29, 1.0)
                links.new(frame.outputs[0], mix.inputs[1])
            links.new(win, mix.inputs[0])
            links.new(ramp.outputs["Color"], mix.inputs[2])
            links.new(mix.outputs[0], _in(bsdf, "Base Color"))

            wall_rough = linked("Roughness")
            r_wall = wall_rough if wall_rough is not None else float(_in(bsdf, "Roughness").default_value)
            keep = math_node("SUBTRACT", 1.0, win)
            rough = math_node("ADD", math_node("MULTIPLY", r_wall, keep), math_node("MULTIPLY", win, 0.03))
            links.new(rough, _in(bsdf, "Roughness"))
            wall_metal = float(_in(bsdf, "Metallic").default_value)
            metal = math_node("ADD", math_node("MULTIPLY", keep, wall_metal),
                              math_node("MULTIPLY", win, 0.85 if curtain else 0.4))
            links.new(metal, _in(bsdf, "Metallic"))

            # Normale: Wandstruktur nur auf der Wand; Glasscheiben leicht verkippt
            wall_normal = linked("Normal")
            geo_node = nodes.new("ShaderNodeNewGeometry")
            tilt = math_node("ADD",
                             math_node("MULTIPLY", math_node("SUBTRACT", _out(noise, "Value"), 0.5), fu),
                             math_node("MULTIPLY", math_node("SUBTRACT", _out(noise, "Color"), 0.5), fv))
            bump = nodes.new("ShaderNodeBump")
            _set_input(bump, "Strength", 1.0)
            _set_input(bump, "Distance", 0.012 if curtain else 0.006)
            links.new(tilt, _in(bump, "Height"))
            nmix = nodes.new("ShaderNodeMixRGB")
            links.new(win, nmix.inputs[0])
            links.new(wall_normal if wall_normal is not None else geo_node.outputs["Normal"], nmix.inputs[1])
            links.new(bump.outputs["Normal"], nmix.inputs[2])
            links.new(nmix.outputs[0], _in(bsdf, "Normal"))
        except Exception as exc:  # noqa: BLE001
            print("OSM Fensterraster:", exc)

    def roof(self, tags, seed, shape="gabled"):
        custom = parse_color(tags.get("roof:colour"))
        material = (tags.get("roof:material") or "").lower()
        palette_name = None
        tint_strength = 0.0
        if custom is not None:
            safe = "".join(c for c in str(tags.get("roof:colour")).lower() if c.isalnum())[:24]
            base_name = "OSM Dach " + safe
            base_color = custom
            tint_strength = 0.45
        else:
            palette_name, hexcode = ROOF_PALETTE[seed % len(ROOF_PALETTE)]
            base_name = "OSM Dach " + palette_name
            base_color = _srgb_hex_to_tuple(hexcode)

        if shape == "flat":
            pattern = "asphalt"
            roughness = 0.92
            metallic = 0.0
        elif material in ("tiles", "roof_tiles", "clay", "ceramic", "terracotta"):
            pattern = "roof_red"
            roughness = 0.78
            metallic = 0.0
        elif material in ("slate",):
            pattern = "roof_slate"
            roughness = 0.68
            metallic = 0.0
        elif material in ("metal", "copper", "zinc", "steel", "tin"):
            pattern = "roof_grey"
            roughness = 0.45
            metallic = 0.35
        elif material in ("grass",):
            pattern = "grass"
            roughness = 0.95
            metallic = 0.0
        elif material in ("gravel", "concrete", "asphalt"):
            pattern = "roof_slate"
            roughness = 0.85
            metallic = 0.0
        else:
            if palette_name in ("Ziegelrot", "Rotbraun", "Terrakotta", "Braun"):
                pattern = "roof_red"
                tint_strength = max(tint_strength, 0.3)
            elif palette_name in ("Hellgrau", "Grau"):
                pattern = "roof_slate"
            else:
                pattern = "roof_grey"
            roughness = 0.75
            metallic = 0.0

        if pattern == "asphalt":
            base_name += " Flach"
        elif pattern == "roof_red":
            base_name += " Ziegel"
        elif pattern == "roof_slate":
            base_name += " Schiefer"
        elif pattern == "roof_grey":
            base_name += " Grau"

        return self.solid(
            base_name,
            base_color,
            roughness=roughness,
            metallic=metallic,
            pattern=pattern,
            tint_strength=tint_strength,
        )

    def window(self):
        mat = self.solid(
            "OSM Fenster",
            WINDOW_COLOR,
            roughness=WINDOW_ROUGHNESS,
            metallic=WINDOW_METALLIC,
        )
        if self.textures:
            self._glass_variation(mat)
        return mat

    def _glass_variation(self, mat):
        """Pro Fenster leicht andere Toenung (Vorhaenge, Innenraum, Spiegelung)."""
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        if nodes.get("OSM Glas Variation"):
            return
        bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            return
        try:
            coord = nodes.new("ShaderNodeTexCoord")
            vor = nodes.new("ShaderNodeTexVoronoi")
            vor.name = "OSM Glas Variation"
            _set_input(vor, "Scale", 0.75)
            links.new(coord.outputs["Object"], _in(vor, "Vector"))
            ramp = nodes.new("ShaderNodeValToRGB")
            ramp.color_ramp.elements[0].color = WINDOW_COLOR
            ramp.color_ramp.elements[1].color = (0.09, 0.075, 0.06, 1.0)
            ramp.color_ramp.elements[1].position = 0.9
            links.new(_out(vor, "Color"), ramp.inputs["Fac"])
            links.new(ramp.outputs["Color"], _in(bsdf, "Base Color"))
        except Exception:
            pass

    def window_frame(self, seed):
        label, hexcode = FRAME_COLORS[seed % len(FRAME_COLORS)]
        return self.solid("OSM Fensterrahmen " + label, _srgb_hex_to_tuple(hexcode), roughness=0.45)

    def sill(self):
        return self.solid(
            "OSM Fensterbank", _srgb_hex_to_tuple("#c9c4b8"), roughness=0.7,
            pattern="concrete", tint_strength=0.4,
        )

    def plinth(self):
        return self.solid(
            "OSM Sockel", _srgb_hex_to_tuple("#7d786e"), roughness=0.85,
            pattern="stone", tint_strength=0.35,
        )

    def door(self, seed):
        label, hexcode = DOOR_COLORS[seed % len(DOOR_COLORS)]
        pattern = "wood" if label in ("Eiche", "Nuss") else None
        return self.solid(
            "OSM Tuer " + label, _srgb_hex_to_tuple(hexcode), roughness=0.5,
            pattern=pattern, tint_strength=0.5,
        )

    def shop_glass(self):
        return self.solid(
            "OSM Schaufenster", (0.02, 0.022, 0.026, 1.0), roughness=0.03, metallic=0.3,
        )

    def fascia(self, seed):
        label, hexcode = FASCIA_COLORS[seed % len(FASCIA_COLORS)]
        return self.solid("OSM Ladenschild " + label, _srgb_hex_to_tuple(hexcode), roughness=0.4)

    def furniture(self, kind):
        name, hexcode, roughness, metallic, pattern = FURNITURE_MATERIALS[kind]
        emission = None
        strength = 0.0
        if kind == "lamp_light":
            emission, strength = (1.0, 0.85, 0.62, 1.0), 6.0
        elif kind == "subway_globe":
            emission, strength = _srgb_hex_to_tuple(hexcode), 3.0
        elif kind.startswith("signal_"):
            emission, strength = _srgb_hex_to_tuple(hexcode), 4.0
        return self.solid(
            "OSM " + name, _srgb_hex_to_tuple(hexcode), roughness=roughness, metallic=metallic,
            pattern=pattern, tint_strength=0.5, emission=emission, emission_strength=strength,
        )

    def area(self, style):
        key, label, rgba, _z = style
        low = key.lower()
        pattern = "soil"
        if any(token in low for token in GRASS_KEYS):
            pattern = "grass"
        elif any(token in low for token in SAND_KEYS):
            pattern = "sand"
        elif any(token in low for token in SOIL_KEYS):
            pattern = "soil"
        elif "parking" in low:
            pattern = "asphalt"
        elif "pedestrian" in low or "platform" in low:
            pattern = "paving"
        return self.solid(
            "OSM Flaeche " + label,
            rgba,
            roughness=0.95,
            pattern=pattern,
            tint_strength=0.3,
        )

    def road(self, tags):
        hw = tags.get("highway") or ""
        width, label, hexcode = ROAD_STYLES.get(hw, ROAD_DEFAULT)
        actual_width = tags.get("width")
        if hw in ROAD_PAVING:
            pattern = "paving"
        elif hw in ROAD_GRAVEL:
            pattern = "gravel"
        elif hw == "steps":
            pattern = "stone"
        elif hw in ROAD_ASPHALT:
            pattern = "asphalt"
        else:
            pattern = "asphalt"
        mat = self.solid(
            "OSM Strasse " + label,
            _srgb_hex_to_tuple(hexcode),
            roughness=0.9,
            pattern=pattern,
            tint_strength=0.18,
        )
        return mat, actual_width, width

    def sidewalk(self):
        return self.solid(
            "OSM Gehweg",
            _srgb_hex_to_tuple("#9c9990"),
            roughness=0.92,
            pattern="paving",
            tint_strength=0.22,
        )

    def curb(self):
        return self.solid(
            "OSM Bordstein",
            _srgb_hex_to_tuple("#8d8b84"),
            roughness=0.86,
            pattern="concrete",
            tint_strength=0.35,
        )

    def marking(self, color="white"):
        if color == "yellow":
            label = "Gelb"
            rgba = _srgb_hex_to_tuple("#d9b520")
        else:
            label = "Weiss"
            rgba = _srgb_hex_to_tuple("#dedcd4")
        return self.solid(
            "OSM Markierung " + label,
            rgba,
            roughness=0.55,
        )

    def water(self):
        return self.solid(
            "OSM Wasser",
            _srgb_hex_to_tuple(WATER_COLOR),
            roughness=0.14,
            pattern="water",
        )

    def waterway(self):
        return self.solid(
            "OSM Wasserweg",
            _srgb_hex_to_tuple(WATERWAY_COLOR),
            roughness=0.16,
            pattern="water",
        )

    def rail(self):
        return self.solid(
            "OSM Bahn",
            _srgb_hex_to_tuple(RAIL_COLOR),
            roughness=0.8,
            metallic=0.1,
            pattern="gravel",
            tint_strength=0.5,
        )

    def barrier(self, barrier_type):
        label, hexcode, thickness, height = BARRIER_STYLES.get(
            barrier_type, ("Mauer", "#9a958a", 0.35, 1.4)
        )
        if barrier_type == "hedge":
            pattern = "hedge"
        elif barrier_type in ("fence", "guard_rail"):
            pattern = "wood"
        else:
            pattern = "stone"
        mat = self.solid(
            "OSM " + label,
            _srgb_hex_to_tuple(hexcode),
            roughness=0.9,
            pattern=pattern,
            tint_strength=0.25 if pattern != "hedge" else 0.0,
        )
        return mat, thickness, height

    def trunk(self):
        return self.solid(
            "OSM Baumstamm",
            _srgb_hex_to_tuple(TREE_TRUNK),
            roughness=0.95,
            pattern="bark",
        )

    def leaves(self, index):
        hexcode = TREE_LEAVES[index % len(TREE_LEAVES)]
        return self.solid(
            "OSM Baumkrone " + str(index % len(TREE_LEAVES)),
            _srgb_hex_to_tuple(hexcode),
            roughness=0.9,
            pattern="foliage",
            pattern_space="object",
        )

    def ground(self):
        return self.solid(
            "OSM Grundflaeche",
            _srgb_hex_to_tuple(GROUND_COLOR),
            roughness=0.95,
            pattern="ground",
            tint_strength=0.45,
        )


def _srgb_hex_to_tuple(value):
    rgba = hex_to_rgba(value)
    if rgba is None:
        rgba = (0.5, 0.5, 0.5, 1.0)
    return rgba
