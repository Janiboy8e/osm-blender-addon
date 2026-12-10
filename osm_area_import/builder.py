"""Erzeugt aus den OSM-Daten detaillierte Blender-Geometrie.

1 Blender-Einheit = 1 Meter. Alle Objekte landen in einer Collection.
"""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Vector, geometry

from . import geo
from .materials import (
    BARRIER_STYLES,
    RAIL_DEFAULT_WIDTH,
    WATERWAY_WIDTHS,
    MaterialLibrary,
    area_style,
)
from .geo import stable_hash
from . import furniture

MAX_WINDOWS = 40000
MAX_TREES = 3000

HOUSE_TYPES = {
    "house",
    "detached",
    "semidetached_house",
    "terrace",
    "farm",
    "barn",
    "cabin",
    "hut",
    "chalet",
    "static_caravan",
    "church",
    "chapel",
    "kindergarten",
    "yes",
    "residential",
}

FLAT_TYPES = {
    "garage",
    "garages",
    "carport",
    "shed",
    "greenhouse",
    "roof",
    "industrial",
    "warehouse",
    "factory",
    "commercial",
    "retail",
    "office",
    "hospital",
    "school",
    "university",
    "train_station",
    "stadium",
    "sports_hall",
    "hangar",
    "service",
}

DEFAULT_LEVELS = {
    "garage": 1,
    "garages": 1,
    "carport": 1,
    "shed": 1,
    "hut": 1,
    "greenhouse": 1,
    "barn": 2,
    "house": 2,
    "detached": 2,
    "semidetached_house": 2,
    "terrace": 3,
    "apartments": 4,
    "residential": 3,
    "dormitory": 4,
    "commercial": 3,
    "retail": 3,
    "office": 5,
    "hotel": 5,
    "school": 3,
    "university": 4,
    "hospital": 6,
    "church": 3,
    "cathedral": 5,
    "chapel": 2,
    "train_station": 3,
    "industrial": 3,
    "warehouse": 2,
    "factory": 3,
    "farm": 2,
    "civic": 3,
    "public": 3,
    "government": 4,
    "museum": 3,
    "stadium": 4,
    "sports_hall": 2,
    "kindergarten": 2,
}

SUPPORTED_ROOFS = {"gabled", "gabled_row", "hipped", "half-hipped", "pyramidal", "pyramid"}


# ---------------------------------------------------------------------------
# Mesh-Aufbau
# ---------------------------------------------------------------------------


class MeshBuilder:
    def __init__(self, name, smooth=False):
        self.name = name
        self.smooth = smooth
        self.verts = []
        self.faces = []
        self.face_mats = []
        self.face_uvs = []
        self.materials = []
        self._mat_slots = {}

    def add_vert(self, x, y, z):
        self.verts.append((float(x), float(y), float(z)))
        return len(self.verts) - 1

    def _slot(self, mat):
        key = mat.name
        idx = self._mat_slots.get(key)
        if idx is None:
            idx = len(self.materials)
            self._mat_slots[key] = idx
            self.materials.append(mat)
        return idx

    def add_face(self, indices, mat, orient=None, uvs=None):
        if uvs is not None and len(uvs) != len(indices):
            uvs = None
        clean = []
        for i in indices:
            if not clean or clean[-1] != i:
                clean.append(int(i))
        if len(clean) >= 2 and clean[0] == clean[-1]:
            clean.pop()
        if len(clean) < 3 or len(set(clean)) < 3:
            return False
        if len(clean) != len(indices):
            uvs = None

        p0 = Vector(self.verts[clean[0]])
        p1 = Vector(self.verts[clean[1]])
        p2 = Vector(self.verts[clean[2]])
        normal = (p1 - p0).cross(p2 - p0)
        if normal.length < 1e-7:
            return False

        flip = False
        if orient == "up":
            flip = normal.z < 0
        elif isinstance(orient, (Vector, tuple, list)):
            target = Vector(tuple(orient) + (0.0,) * (3 - len(orient)))
            flip = target.length > 1e-9 and normal.dot(target) < 0
        if flip:
            clean.reverse()
            if uvs is not None:
                uvs = list(reversed(uvs))

        self.faces.append(clean)
        self.face_uvs.append(uvs)
        self.face_mats.append(self._slot(mat))
        return True

    def to_object(self, collection):
        if not self.faces:
            return None
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.verts, [], self.faces)
        for mat in self.materials:
            mesh.materials.append(mat)
        for poly, mat_index in zip(mesh.polygons, self.face_mats):
            try:
                poly.material_index = mat_index
                poly.use_smooth = self.smooth
            except Exception:
                pass
        mesh.update()
        self._add_box_uvs(mesh, self.face_uvs)
        mesh.validate(verbose=False)
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        collection.objects.link(obj)
        obj["osm_import"] = True
        return obj

    @staticmethod
    def _add_box_uvs(mesh, overrides=None):
        """Box-Projektion in Metern, damit Texturen ohne Verzerrung kacheln.

        Flaechen mit eigenen UVs (Waende: Meter entlang der Wand) behalten diese.
        """
        if not mesh.polygons:
            return
        try:
            uv_layer = mesh.uv_layers.new(name="UVMap")
        except Exception:
            return
        verts = mesh.vertices
        loops = mesh.loops
        for poly in mesh.polygons:
            own = overrides[poly.index] if overrides and poly.index < len(overrides) else None
            if own is not None:
                for k, loop_index in enumerate(poly.loop_indices):
                    uv_layer.data[loop_index].uv = own[k]
                continue
            normal = poly.normal
            ax = max(range(3), key=lambda i: abs(normal[i]))
            for loop_index in poly.loop_indices:
                co = verts[loops[loop_index].vertex_index].co
                if ax == 2:
                    u, v = co.x, co.y
                elif ax == 0:
                    u, v = co.y, co.z
                else:
                    u, v = co.x, co.z
                uv_layer.data[loop_index].uv = (u, v)


def _polygon_triangles(outer, holes, z):
    loops = []
    for ring in [outer] + list(holes or []):
        if len(ring) < 3:
            continue
        loops.append([Vector((p[0], p[1], z)) for p in ring])
    if not loops:
        return [], []
    try:
        tris = geometry.tessellate_polygon(loops)
    except Exception:
        tris = []
    if not tris:
        # Notfall: einfacher Faecher ohne Loecher
        outer_loop = loops[0]
        tris = [(0, i, i + 1) for i in range(1, len(outer_loop) - 1)]
        loops = [outer_loop]
    return loops, tris


def fill_polygon(builder, outer, holes, z, mat):
    """Fuellt ein Polygon (mit Loechern) horizontal."""
    if len(outer) < 3:
        return 0
    loops, tris = _polygon_triangles(outer, holes, z)
    if not tris:
        return 0
    base = len(builder.verts)
    for loop in loops:
        for p in loop:
            builder.verts.append((p.x, p.y, p.z))
    count = 0
    for tri in tris:
        if len(tri) != 3:
            continue
        idxs = [base + int(tri[0]), base + int(tri[1]), base + int(tri[2])]
        if builder.add_face(idxs, mat, orient="up"):
            count += 1
    return count


WALL_MODULE = 3.0  # Fensterachsen im Material: Vielfache davon passen genau auf jede Wand


def wall_u_length(length):
    """Laenge einer Wand in UV-Metern, gerundet auf ganze Fensterachsen."""
    return max(1, round(length / WALL_MODULE)) * WALL_MODULE


def add_wall_ring(builder, ring, z0, z1, mat):
    if len(ring) < 3 or z1 - z0 < 1e-4:
        return 0
    base = [builder.add_vert(p[0], p[1], z0) for p in ring]
    top = [builder.add_vert(p[0], p[1], z1) for p in ring]
    n = len(ring)
    count = 0
    for i in range(n):
        j = (i + 1) % n
        dx = ring[j][0] - ring[i][0]
        dy = ring[j][1] - ring[i][1]
        if abs(dx) < 1e-9 and abs(dy) < 1e-9:
            continue
        ul = wall_u_length(math.hypot(dx, dy))
        if builder.add_face(
            [base[i], base[j], top[j], top[i]],
            mat,
            orient=Vector((dy, -dx, 0.0)),
            uvs=[(0.0, z0), (ul, z0), (ul, z1), (0.0, z1)],
        ):
            count += 1
    return count


# ---------------------------------------------------------------------------
# Gebaeude
# ---------------------------------------------------------------------------


def _building_parameters(tags, area_m2, options, seed):
    btype = tags.get("building") or tags.get("building:part") or "yes"

    min_h = geo.parse_length(tags.get("min_height"), None)
    if min_h is None:
        min_levels = geo.parse_length(tags.get("building:min_level"), None)
        min_h = (min_levels * 3.2) if min_levels else 0.0
    min_h = max(0.0, float(min_h))

    levels = geo.parse_length(tags.get("building:levels"), None)
    height = geo.parse_length(tags.get("height"), None)

    if levels is None:
        levels = float(DEFAULT_LEVELS.get(btype, 3))
    levels = max(1.0, levels)

    if height is not None:
        total_top = max(float(height), min_h + 2.5)
    else:
        total_top = min_h + levels * 3.2

    shape = (tags.get("roof:shape") or "").strip().lower()
    guessed = False
    if shape not in SUPPORTED_ROOFS and shape != "flat":
        if options.get("guess_roofs", True):
            if btype in FLAT_TYPES:
                shape = "flat"
            elif btype in HOUSE_TYPES:
                if btype == "yes" and (area_m2 > 650 or levels > 4 or total_top - min_h > 16):
                    shape = "flat"
                else:
                    shape = "gabled"
                    guessed = True
            elif tags.get("roof:height") or tags.get("roof:angle"):
                shape = "gabled"
                guessed = True
            else:
                shape = "flat"

    if shape not in SUPPORTED_ROOFS:
        shape = "flat"

    roof_h = geo.parse_length(tags.get("roof:height"), None)
    if roof_h is None:
        roof_levels = geo.parse_length(tags.get("roof:levels"), None)
        if roof_levels:
            roof_h = roof_levels * 2.6
    if roof_h is None and shape != "flat":
        angle = geo.parse_length(tags.get("roof:angle"), None)
        if angle:
            # Breite des Gebaeudes grob aus der Flaeche ableiten
            half_width = max(1.5, min(12.0, math.sqrt(max(area_m2, 4.0)) / 2.0))
            roof_h = half_width * math.tan(math.radians(max(5.0, min(75.0, angle))))
        else:
            short = max(2.0, math.sqrt(max(area_m2, 4.0)) * 0.55)
            roof_h = max(1.1, min(4.8, short * 0.32))

    roof_h = max(0.0, float(roof_h or 0.0))
    if shape == "flat":
        roof_h = 0.0

    if height is not None and shape != "flat":
        wall_top = max(min_h + 2.2, total_top - roof_h)
        if wall_top >= total_top - 0.3:
            wall_top = max(min_h + 2.2, total_top - max(1.2, roof_h))
    else:
        wall_top = total_top

    if wall_top - min_h < 0.5:
        wall_top = min_h + 0.5

    return {
        "type": btype,
        "min_height": min_h,
        "wall_top": wall_top,
        "total_top": max(wall_top, total_top),
        "roof_shape": shape,
        "roof_height": roof_h,
        "guessed": guessed,
    }


def _ridge_for_ring(outer, shape):
    if len(outer) < 3:
        return None
    best_len = -1.0
    axis = None
    for i in range(len(outer)):
        a = outer[i]
        b = outer[(i + 1) % len(outer)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length > best_len:
            best_len = length
            axis = (dx / length, dy / length)
    if axis is None or best_len < 1.0:
        return None

    perp = (-axis[1], axis[0])
    ts = [p[0] * axis[0] + p[1] * axis[1] for p in outer]
    ss = [p[0] * perp[0] + p[1] * perp[1] for p in outer]
    t0, t1 = min(ts), max(ts)
    s0, s1 = min(ss), max(ss)
    sc = (s0 + s1) * 0.5
    length = t1 - t0
    width = s1 - s0

    if length < 1.0 or width < 1.0:
        return None

    if shape in ("pyramidal", "pyramid"):
        mid = (t0 + t1) * 0.5
        p = (axis[0] * mid + perp[0] * sc, axis[1] * mid + perp[1] * sc)
        return p, p
    if shape in ("gabled", "gabled_row"):
        a = (axis[0] * t0 + perp[0] * sc, axis[1] * t0 + perp[1] * sc)
        b = (axis[0] * t1 + perp[0] * sc, axis[1] * t1 + perp[1] * sc)
        return a, b

    inset = min(width * 0.5, length * 0.46)
    a = (axis[0] * (t0 + inset) + perp[0] * sc, axis[1] * (t0 + inset) + perp[1] * sc)
    b = (axis[0] * (t1 - inset) + perp[0] * sc, axis[1] * (t1 - inset) + perp[1] * sc)
    return a, b


def _project_on_segment(p, a, b):
    abx, aby = b[0] - a[0], b[1] - a[1]
    denom = abx * abx + aby * aby
    if denom < 1e-12:
        return a
    t = ((p[0] - a[0]) * abx + (p[1] - a[1]) * aby) / denom
    t = max(0.0, min(1.0, t))
    return (a[0] + abx * t, a[1] + aby * t)


def add_shaped_roof(builder, outer, holes, wall_top, roof_mat, facade_mat, shape, roof_h):
    if roof_h < 0.25 or len(outer) < 3:
        fill_polygon(builder, outer, holes, wall_top, roof_mat)
        return
    ridge = _ridge_for_ring(outer, shape)
    if ridge is None or holes:
        fill_polygon(builder, outer, holes, wall_top, roof_mat)
        return

    r0, r1 = ridge
    ridge_z = wall_top + roof_h
    n = len(outer)
    created = 0

    for i in range(n):
        a = outer[i]
        b = outer[(i + 1) % n]
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-6:
            continue
        ra = _project_on_segment(a, r0, r1)
        rb = _project_on_segment(b, r0, r1)

        a_top = builder.add_vert(a[0], a[1], wall_top)
        b_top = builder.add_vert(b[0], b[1], wall_top)
        ra_top = builder.add_vert(ra[0], ra[1], ridge_z)
        rb_top = builder.add_vert(rb[0], rb[1], ridge_z)

        collapsed = math.hypot(ra[0] - rb[0], ra[1] - rb[1]) < 1e-4
        if collapsed:
            # Giebelseite: Dreieck aus Fassadenmaterial
            dx, dy = b[0] - a[0], b[1] - a[1]
            if builder.add_face([a_top, b_top, ra_top], facade_mat, orient=Vector((dy, -dx, 0.0))):
                created += 1
            continue

        if builder.add_face([a_top, b_top, rb_top, ra_top], roof_mat, orient="up"):
            created += 1

    if created == 0:
        fill_polygon(builder, outer, holes, wall_top, roof_mat)


class _Face:
    """Lokales Fassadenkoordinatensystem: s entlang der Wand, d nach aussen."""

    def __init__(self, builder, a, u, n):
        self.b = builder
        self.a = a
        self.u = u
        self.n = n

    def v(self, s, z, d):
        a, u, n = self.a, self.u, self.n
        return self.b.add_vert(a[0] + u[0] * s + n[0] * d, a[1] + u[1] * s + n[1] * d, z)

    def quad(self, pts, mat, normal):
        idxs = [self.v(*p) for p in pts]
        ox, oy = self.u[0] * normal[0] + self.n[0] * normal[2], self.u[1] * normal[0] + self.n[1] * normal[2]
        return 1 if self.b.add_face(idxs, mat, orient=Vector((ox, oy, normal[1]))) else 0

    def box(self, s0, s1, z0, z1, d0, d1, mat, back=False):
        """Quader vor der Wand; die Rueckseite (an der Wand) entfaellt meist."""
        c = 0
        c += self.quad([(s0, z0, d1), (s1, z0, d1), (s1, z1, d1), (s0, z1, d1)], mat, (0, 0, 1))
        c += self.quad([(s0, z1, d0), (s1, z1, d0), (s1, z1, d1), (s0, z1, d1)], mat, (0, 1, 0))
        c += self.quad([(s0, z0, d0), (s1, z0, d0), (s1, z0, d1), (s0, z0, d1)], mat, (0, -1, 0))
        c += self.quad([(s0, z0, d0), (s0, z0, d1), (s0, z1, d1), (s0, z1, d0)], mat, (-1, 0, 0))
        c += self.quad([(s1, z0, d0), (s1, z0, d1), (s1, z1, d1), (s1, z1, d0)], mat, (1, 0, 0))
        if back:
            c += self.quad([(s0, z0, d0), (s1, z0, d0), (s1, z1, d0), (s0, z1, d0)], mat, (0, 0, -1))
        return c

    def framed_opening(self, s, z0, w, h, frame_mat, fill_mat, frame=0.07, depth=0.07,
                       mullion=False, transom=False):
        """Rahmen (vorstehend) mit eingesetzter Fuellung (Glas oder Tuerblatt)."""
        hw = w * 0.5
        s0, s1, z1 = s - hw, s + hw, z0 + h
        i0, i1, iz0, iz1 = s0 + frame, s1 - frame, z0 + frame, z1 - frame
        c = 0
        # Fuellung leicht vor der Wand
        c += self.quad([(i0, iz0, 0.015), (i1, iz0, 0.015), (i1, iz1, 0.015), (i0, iz1, 0.015)],
                       fill_mat, (0, 0, 1))
        # Rahmen: Vorderseite als vier Streifen
        c += self.quad([(s0, z0, depth), (s1, z0, depth), (i1, iz0, depth), (i0, iz0, depth)], frame_mat, (0, 0, 1))
        c += self.quad([(i0, iz1, depth), (i1, iz1, depth), (s1, z1, depth), (s0, z1, depth)], frame_mat, (0, 0, 1))
        c += self.quad([(s0, z0, depth), (i0, iz0, depth), (i0, iz1, depth), (s0, z1, depth)], frame_mat, (0, 0, 1))
        c += self.quad([(i1, iz0, depth), (s1, z0, depth), (s1, z1, depth), (i1, iz1, depth)], frame_mat, (0, 0, 1))
        # Innere Laibung des Rahmens
        c += self.quad([(i0, iz0, 0.015), (i1, iz0, 0.015), (i1, iz0, depth), (i0, iz0, depth)], frame_mat, (0, 1, 0))
        c += self.quad([(i0, iz1, 0.015), (i1, iz1, 0.015), (i1, iz1, depth), (i0, iz1, depth)], frame_mat, (0, -1, 0))
        c += self.quad([(i0, iz0, 0.015), (i0, iz1, 0.015), (i0, iz1, depth), (i0, iz0, depth)], frame_mat, (1, 0, 0))
        c += self.quad([(i1, iz0, 0.015), (i1, iz1, 0.015), (i1, iz1, depth), (i1, iz0, depth)], frame_mat, (-1, 0, 0))
        # Aussenkanten
        c += self.quad([(s0, z1, 0), (s1, z1, 0), (s1, z1, depth), (s0, z1, depth)], frame_mat, (0, 1, 0))
        c += self.quad([(s0, z0, 0), (s0, z1, 0), (s0, z1, depth), (s0, z0, depth)], frame_mat, (-1, 0, 0))
        c += self.quad([(s1, z0, 0), (s1, z1, 0), (s1, z1, depth), (s1, z0, depth)], frame_mat, (1, 0, 0))
        bar = frame * 0.5
        if mullion:
            c += self.box(s - bar, s + bar, iz0, iz1, 0.015, depth * 0.8, frame_mat)
        if transom:
            tz = iz0 + (iz1 - iz0) * 0.72
            c += self.box(i0, i1, tz - bar, tz + bar, 0.015, depth * 0.8, frame_mat)
        return c


def _plan_columns(usable, target_step, max_width):
    count = max(1, int(usable / target_step))
    step = usable / count
    return count, step, min(max_width, step * 0.55)


def _free_intervals(t0, t1, blocked):
    """Teilt [t0, t1] an belegten Intervallen auf."""
    out = []
    cur = t0
    for b0, b1 in sorted(blocked):
        if b1 <= cur or b0 >= t1:
            continue
        if b0 > cur:
            out.append((cur, b0))
        cur = max(cur, b1)
    if cur < t1:
        out.append((cur, t1))
    return [(a, b) for a, b in out if b - a > 0.05]


def add_facade(builder, matlib, outer, holes, base, wall_top, levels, seed, stats,
               entrances=(), front_edge=None, shopfront=False, facade_mat=None,
               ground_only=False, cornice=True):
    """Fenster, Tueren, Schaufenster, Sockel und Gesimse auf allen Waenden.

    ground_only: obere Fenster kommen aus dem Material (Fensterraster).
    """
    wall_h = wall_top - base
    if wall_h < 2.2:
        return 0
    levels = max(1, int(round(levels)))
    floor_h = wall_h / levels
    if floor_h > 4.8 or floor_h < 2.5:
        levels = max(1, int(round(wall_h / 3.2)))
        floor_h = wall_h / levels

    glass = matlib.window()
    frame = matlib.window_frame(stable_hash(seed, "frame"))
    sill = matlib.sill()
    plinth = matlib.plinth()
    door_mat = matlib.door(stable_hash(seed, "door"))
    shop_glass = matlib.shop_glass()
    fascia = matlib.fascia(stable_hash(seed, "fascia"))
    on_ground = base < 0.5

    target_step = 2.6 + (stable_hash(seed, "step") % 70) / 100.0
    win_w = 1.0 + (stable_hash(seed, "ww") % 35) / 100.0
    win_h = max(1.25, min(2.2, floor_h * (0.48 + (stable_hash(seed, "wh") % 12) / 100.0)))
    sill_z = max(0.8, (floor_h - win_h) * 0.55)
    tall = win_h > 1.55
    has_cornice = cornice and wall_h > 4.0
    has_band = levels >= 3 and on_ground

    # Eingaenge sind in OSM meist Eckpunkte des Umrisses: jeder Eingang wird
    # der laengsten Wand zugeordnet, an der er liegt.
    door_at = {}
    if on_ground:
        for ex, ey, main in entrances:
            best = None
            for i in range(len(outer)):
                a, b = outer[i], outer[(i + 1) % len(outer)]
                dx, dy = b[0] - a[0], b[1] - a[1]
                length = math.hypot(dx, dy)
                if length < 2.0:
                    continue
                rx, ry = ex - a[0], ey - a[1]
                t = (rx * dx + ry * dy) / length
                dist = abs(rx * dy - ry * dx) / length
                if dist <= 0.8 and -0.5 <= t <= length + 0.5 and (best is None or length > best[0]):
                    best = (length, i, t)
            if best is not None:
                length, i, t = best
                dw = 1.6 if main else 1.1
                edge = 0.5 + dw * 0.5
                if length >= 2 * edge:
                    door_at.setdefault(i, []).append((max(edge, min(length - edge, t)), dw, main))

    total_windows = 0
    faces = 0
    rings = [outer] + list(holes or [])
    for r, ring in enumerate(rings):
        n_pts = len(ring)
        for i in range(n_pts):
            if stats["windows"] + total_windows >= MAX_WINDOWS:
                return total_windows
            a = ring[i]
            b = ring[(i + 1) % n_pts]
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            if length < 1.2:
                continue
            u = (dx / length, dy / length)
            n = (u[1], -u[0])  # zeigt bei CCW-Aussenring nach aussen
            f = _Face(builder, a, u, n)

            # Gesimse ueber die Ecken verlaengern, damit keine Luecken entstehen
            if has_cornice:
                faces += f.box(-0.2, length + 0.2, wall_top - 0.32, wall_top - 0.02, 0.0, 0.2, sill, back=True)
            if has_band:
                faces += f.box(-0.06, length + 0.06, base + floor_h - 0.08, base + floor_h + 0.08, 0.0, 0.06, sill)

            # Belegte Bereiche im Erdgeschoss (Tueren, Schaufenster)
            blocked = []
            if on_ground and r == 0:
                for t, dw, main in door_at.get(i, ()):
                    if any(b0 < t < b1 for b0, b1 in blocked):
                        continue
                    door_h = min(2.4 if not main else 2.7, floor_h - 0.25)
                    faces += f.framed_opening(t, base, dw, door_h, frame, door_mat, frame=0.09, depth=0.09,
                                              mullion=main)
                    faces += f.box(t - dw * 0.5 - 0.15, t + dw * 0.5 + 0.15, base, base + 0.16, 0.0, 0.4, plinth)
                    blocked.append((t - dw * 0.5 - 0.3, t + dw * 0.5 + 0.3))
                if not door_at and front_edge == i:
                    t = length * 0.5
                    door_h = min(2.4, floor_h - 0.25)
                    faces += f.framed_opening(t, base, 1.1, door_h, frame, door_mat, frame=0.09, depth=0.09)
                    faces += f.box(t - 0.7, t + 0.7, base, base + 0.16, 0.0, 0.4, plinth)
                    blocked.append((t - 0.85, t + 0.85))

            margin = 0.7
            usable = length - 2.0 * margin
            ground_shop = shopfront and on_ground and r == 0 and length > 4.0

            if ground_shop:
                shop_top = base + min(floor_h - 0.45, 3.4)
                for s0, s1 in _free_intervals(margin, length - margin, blocked):
                    span = s1 - s0
                    if span < 1.4:
                        continue
                    panes = max(1, int(span / 1.6))
                    pw = span / panes
                    for k in range(panes):
                        sc = s0 + (k + 0.5) * pw
                        faces += f.framed_opening(sc, base + 0.35, pw, shop_top - base - 0.35, fascia,
                                                  shop_glass, frame=0.06, depth=0.06)
                    total_windows += panes
                    faces += f.box(s0, s1, shop_top + 0.08, shop_top + 0.62, 0.0, 0.1, fascia, back=False)
            if on_ground:
                for s0, s1 in _free_intervals(-0.02, length + 0.02, blocked):
                    faces += f.box(s0, s1, base, base + 0.45, 0.0, 0.05, plinth)

            if usable < 1.2:
                continue
            count, step, width = _plan_columns(usable, target_step, win_w)
            for level in range(1 if ground_only else levels):
                if ground_shop and level == 0:
                    continue
                z0 = base + level * floor_h + sill_z
                if z0 + win_h > wall_top - (0.4 if has_cornice else 0.25):
                    break
                for k in range(count):
                    if stats["windows"] + total_windows >= MAX_WINDOWS:
                        return total_windows
                    t = margin + (k + 0.5) * step
                    if level == 0 and any(b0 - width * 0.5 < t < b1 + width * 0.5 for b0, b1 in blocked):
                        continue
                    faces += f.framed_opening(t, z0, width, win_h, frame, glass,
                                              mullion=width > 0.95, transom=tall)
                    faces += f.box(t - width * 0.5 - 0.06, t + width * 0.5 + 0.06, z0 - 0.07, z0, 0.0, 0.15, sill)
                    total_windows += 1
    return total_windows


def _interior_points(outer, seed, count, clearance):
    """Zufaellige Punkte im Grundriss mit Mindestabstand zum Rand (deterministisch)."""
    xs = [p[0] for p in outer]
    ys = [p[1] for p in outer]
    out = []
    for k in range(count * 8):
        if len(out) >= count:
            break
        h = stable_hash(seed, "pt", k)
        x = min(xs) + (h % 1000) / 1000.0 * (max(xs) - min(xs))
        y = min(ys) + ((h >> 10) % 1000) / 1000.0 * (max(ys) - min(ys))
        if all(geo.point_in_polygon(x + dx, y + dy, outer)
               for dx, dy in ((0, 0), (clearance, 0), (-clearance, 0), (0, clearance), (0, -clearance))):
            if all(math.hypot(x - ox, y - oy) > clearance * 1.6 for ox, oy in out):
                out.append((x, y))
    return out


def add_roof_details(builder, matlib, outer, top, wall_h, area, seed, curtain, region):
    """Bruestung, Technik und (in New York) Wassertuerme auf Flachdaechern."""
    if wall_h < 6.0 or area < 60.0:
        return
    cap = matlib.sill()
    n = len(outer)
    for i in range(n):
        a, b = outer[i], outer[(i + 1) % n]
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        if length < 0.5:
            continue
        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        f = _Face(builder, a, u, (u[1], -u[0]))
        f.box(0.0, length, top, top + (0.6 if curtain else 1.0), -0.3, 0.0, cap, back=True)

    unit = matlib.furniture("cabinet")
    _local = furniture._Local
    boxes = min(7, 1 + int(area / 350.0))
    for k, (x, y) in enumerate(_interior_points(outer, seed, boxes, 3.0)):
        h = stable_hash(seed, "hvac", k)
        ang = math.atan2(outer[1][1] - outer[0][1], outer[1][0] - outer[0][0])
        L = _local(builder, x, y, top, (math.cos(ang), math.sin(ang)))
        sx, sy = 0.8 + (h % 18) / 10.0, 0.6 + ((h >> 5) % 14) / 10.0
        L.box(-sx, sx, -sy, sy, 0.0, 1.0 + ((h >> 9) % 12) / 10.0, unit)
    if wall_h > 30 and area > 250:
        pts = _interior_points(outer, stable_hash(seed, "bulk"), 1, 4.5)
        for x, y in pts:
            ang = math.atan2(outer[1][1] - outer[0][1], outer[1][0] - outer[0][0])
            _local(builder, x, y, top, (math.cos(ang), math.sin(ang))).box(
                -2.8, 2.8, -2.2, 2.2, 0.0, 4.2, matlib.plinth())

    if region == "nyc" and not curtain and 18 < top < 140 and area > 150 \
            and stable_hash(seed, "tank") % 10 < 5:
        for x, y in _interior_points(outer, stable_hash(seed, "tankpos"), 1, 4.0):
            furniture.water_tank(_local(builder, x, y, top, (1.0, 0.0)), matlib, seed)


SHOP_BUILDINGS = {"retail", "commercial", "kiosk", "supermarket", "shop"}


def _facade_context(ctx, tags, outer):
    """Eingaenge, Ladenlokal und Strassenseite eines Gebaeudes bestimmen."""
    if not ctx:
        return [], False, None
    xs = [p[0] for p in outer]
    ys = [p[1] for p in outer]
    x0, x1, y0, y1 = min(xs) - 1.0, max(xs) + 1.0, min(ys) - 1.0, max(ys) + 1.0
    entrances = [e for e in ctx.get("entrances", ()) if x0 <= e[0] <= x1 and y0 <= e[1] <= y1]

    btype = tags.get("building") or ""
    shop = btype in SHOP_BUILDINGS or bool(tags.get("shop"))
    if not shop:
        for px, py in ctx.get("shops", ()):
            if x0 <= px <= x1 and y0 <= py <= y1 and geo.point_in_polygon(px, py, outer):
                shop = True
                break

    front = None
    roads = ctx.get("roads")
    if roads is not None and not entrances:
        best = 25.0
        for i in range(len(outer)):
            a, b = outer[i], outer[(i + 1) % len(outer)]
            if math.hypot(b[0] - a[0], b[1] - a[1]) < 3.0:
                continue
            d = roads.distance(((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5))
            if d < best:
                best, front = d, i
    return entrances, shop, front


def add_building(target, win_builder, matlib, options, tags, outer, holes, seed, stats, ctx=None):
    outer = geo.clean_ring(outer)
    if len(outer) < 3:
        return False
    outer = geo.ensure_ccw(outer)
    holes = [geo.ensure_cw(geo.clean_ring(h)) for h in (holes or []) if len(geo.clean_ring(h)) >= 3]
    # Winziger, deterministischer Versatz pro Gebaeude: verhindert z-fighting,
    # wenn sich Gebaeude und building:part exakt ueberlagern.
    jx = ((stable_hash(seed, "jx") % 1000) / 1000.0 - 0.5) * 0.05
    jy = ((stable_hash(seed, "jy") % 1000) / 1000.0 - 0.5) * 0.05
    if jx or jy:
        outer = [(p[0] + jx, p[1] + jy) for p in outer]
        holes = [[(p[0] + jx, p[1] + jy) for p in h] for h in holes]
    area = abs(geo.signed_area_xy(outer)) - sum(abs(geo.signed_area_xy(h)) for h in holes)
    if area < 2.0:
        return False

    params = _building_parameters(tags, area, options, seed)
    min_h = params["min_height"]
    wall_top = params["wall_top"]
    shape = params["roof_shape"]
    roof_h = params["roof_height"]

    material = (tags.get("building:material") or tags.get("building:facade:material") or "").lower()
    wall_h = wall_top - min_h
    is_part = bool(tags.get("building:part"))
    curtain = (
        material in ("glass", "mirror", "curtain_wall")
        or (material in ("metal", "steel", "aluminium") and wall_h > 20)
        or (not material and wall_top > 120)
    )
    if curtain:
        grid = "curtain"
    elif wall_h > 24 or is_part or stats["windows"] >= MAX_WINDOWS * 0.9:
        grid = "punched"
    else:
        grid = None

    facade_mat = matlib.facade(tags, seed, grid)
    roof_mat = matlib.roof(tags, seed, shape)

    add_wall_ring(target, outer, min_h, wall_top, facade_mat)
    for hole in holes:
        add_wall_ring(target, hole, min_h, wall_top, facade_mat)

    if shape == "flat" or roof_h < 0.25:
        fill_polygon(target, outer, holes, wall_top, roof_mat)
    else:
        add_shaped_roof(target, outer, holes, wall_top, roof_mat, facade_mat, shape, roof_h)

    if shape == "flat" or roof_h < 0.25:
        add_roof_details(win_builder, matlib, outer, wall_top, wall_h, area, seed, curtain,
                         (ctx or {}).get("region"))

    if options.get("windows", True) and (not is_part or min_h < 0.5):
        levels = geo.parse_length(tags.get("building:levels"), None)
        if levels is None or tags.get("height") is not None:
            levels = (wall_top - min_h) / 3.2
        entrances, shop, front = _facade_context(ctx, tags, outer)
        count = add_facade(win_builder, matlib, outer, holes, min_h, wall_top, levels, seed, stats,
                           entrances=entrances, front_edge=front, shopfront=shop, facade_mat=facade_mat,
                           ground_only=grid is not None, cornice=not curtain)
        stats["windows"] += count

    stats["buildings"] += 1
    return True


# ---------------------------------------------------------------------------
# Linien / Baender
# ---------------------------------------------------------------------------


def _dedupe_line(pts, closed=False, eps=0.05):
    out = []
    for p in pts:
        if not out:
            out.append(p)
            continue
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > eps:
            out.append(p)
    if closed and len(out) > 2:
        if math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= eps:
            out.pop()
    return out


# ---------------------------------------------------------------------------
# Zuschneiden auf den Importbereich
# ---------------------------------------------------------------------------


def _clip_polygon(ring, bounds):
    """Sutherland-Hodgman gegen ein achsenparalleles Rechteck."""
    if len(ring) < 3:
        return []
    minx, miny, maxx, maxy = bounds

    def clip_edge(poly, inside, intersect):
        if not poly:
            return []
        out = []
        prev = poly[-1]
        prev_in = inside(prev)
        for cur in poly:
            cur_in = inside(cur)
            if cur_in:
                if not prev_in:
                    out.append(intersect(prev, cur))
                out.append(cur)
            elif prev_in:
                out.append(intersect(prev, cur))
            prev, prev_in = cur, cur_in
        return out

    def ix_at_x(a, b, x):
        dx = b[0] - a[0]
        if abs(dx) < 1e-12:
            return (x, a[1])
        t = (x - a[0]) / dx
        return (x, a[1] + t * (b[1] - a[1]))

    def ix_at_y(a, b, y):
        dy = b[1] - a[1]
        if abs(dy) < 1e-12:
            return (a[0], y)
        t = (y - a[1]) / dy
        return (a[0] + t * (b[0] - a[0]), y)

    poly = list(ring)
    poly = clip_edge(poly, lambda p: p[0] >= minx, lambda a, b: ix_at_x(a, b, minx))
    poly = clip_edge(poly, lambda p: p[0] <= maxx, lambda a, b: ix_at_x(a, b, maxx))
    poly = clip_edge(poly, lambda p: p[1] >= miny, lambda a, b: ix_at_y(a, b, miny))
    poly = clip_edge(poly, lambda p: p[1] <= maxy, lambda a, b: ix_at_y(a, b, maxy))
    poly = geo.clean_ring(poly, eps=0.03)
    if len(poly) < 3:
        return []
    if abs(geo.signed_area_xy(poly)) < 1.0:
        return []
    return poly


def _inside_rect(p, bounds, eps=1e-6):
    return (p[0] >= bounds[0] - eps and p[0] <= bounds[2] + eps
            and p[1] >= bounds[1] - eps and p[1] <= bounds[3] + eps)


def _clip_rings(outer, holes, bounds):
    """Schneidet Aussenring und Loecher auf das Rechteck zu."""
    outer = _clip_polygon(outer, bounds)
    if not outer:
        return None, []
    kept = []
    for hole in holes:
        clipped = _clip_polygon(hole, bounds)
        if clipped and abs(geo.signed_area_xy(clipped)) > 1.0:
            kept.append(clipped)
    return outer, kept


def _footprint_key(ring):
    """Grober Fingerabdruck eines Grundrisses zum Erkennen von Duplikaten."""
    if len(ring) < 3:
        return None
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    area = abs(geo.signed_area_xy(ring))
    return (
        int(round(area)),
        round(sum(xs) / len(xs), 1),
        round(sum(ys) / len(ys), 1),
    )


def _clip_segment(a, b, bounds):
    """Liang-Barsky; liefert (a', b') oder None."""
    minx, miny, maxx, maxy = bounds
    x0, y0 = a
    dx = b[0] - x0
    dy = b[1] - y0
    t0, t1 = 0.0, 1.0

    for p, q in (
        (-dx, x0 - minx),
        (dx, maxx - x0),
        (-dy, y0 - miny),
        (dy, maxy - y0),
    ):
        if abs(p) < 1e-12:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            if r > t1:
                return None
            if r > t0:
                t0 = r
        else:
            if r < t0:
                return None
            if r < t1:
                t1 = r
    return (
        (x0 + t0 * dx, y0 + t0 * dy),
        (x0 + t1 * dx, y0 + t1 * dy),
    )


def _clip_polyline(pts, bounds):
    """Zerlegt eine Linie an der Rechteckgrenze in zusammenhaengende Teile."""
    result = []
    current = []
    for i in range(len(pts) - 1):
        seg = _clip_segment(pts[i], pts[i + 1], bounds)
        if seg is None:
            if len(current) >= 2:
                result.append(current)
            current = []
            continue
        a, b = seg
        if not current:
            current = [a, b]
        elif math.hypot(a[0] - current[-1][0], a[1] - current[-1][1]) <= 0.08:
            current.append(b)
        else:
            if len(current) >= 2:
                result.append(current)
            current = [a, b]
    if len(current) >= 2:
        result.append(current)
    return result


def clip_way(pts, closed, bounds, margin=6.0):
    """Schneidet Wege auf den Bereich zu; gibt [(punkte, closed), ...] zurueck."""
    if not pts:
        return []
    clip_bounds = (bounds[0] - margin, bounds[1] - margin, bounds[2] + margin, bounds[3] + margin)
    if closed:
        if all(_inside_rect(p, clip_bounds) for p in pts):
            return [(pts, True)]
        lines = _clip_polyline(list(pts) + [pts[0]], clip_bounds)
        return [(line, False) for line in lines if len(line) >= 2]
    if len(pts) >= 2:
        lines = _clip_polyline(pts, clip_bounds)
        return [(line, False) for line in lines if len(line) >= 2]
    return []


def add_ribbon(builder, pts, width, mat, z, closed=False):
    pts = _dedupe_line(pts, closed=closed)
    n = len(pts)
    if n < 2 or width <= 0.05:
        return 0
    if closed and n < 3:
        return 0

    half = width * 0.5
    dirs = []
    if closed:
        for i in range(n):
            j = (i + 1) % n
            dx, dy = pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]
            length = math.hypot(dx, dy)
            if length < 1e-9:
                return 0
            dirs.append((dx / length, dy / length))
    else:
        for i in range(n - 1):
            dx, dy = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
            length = math.hypot(dx, dy)
            if length < 1e-9:
                return 0
            dirs.append((dx / length, dy / length))

    left = []
    right = []
    for i in range(n):
        if closed:
            dprev = dirs[i - 1]
            dnext = dirs[i]
        else:
            dprev = dirs[max(0, i - 1)]
            dnext = dirs[min(len(dirs) - 1, i)]
        nprev = (-dprev[1], dprev[0])
        nnext = (-dnext[1], dnext[0])
        mx, my = nprev[0] + nnext[0], nprev[1] + nnext[1]
        ml = math.hypot(mx, my)
        if ml < 1e-9:
            mx, my = nprev
            ml = 1.0
        mx /= ml
        my /= ml
        denom = mx * nprev[0] + my * nprev[1]
        if denom < 0.4:
            denom = 0.4
        scale = half / denom
        scale = min(scale, half * 2.5)
        left.append((pts[i][0] + mx * scale, pts[i][1] + my * scale))
        right.append((pts[i][0] - mx * scale, pts[i][1] - my * scale))

    count = 0
    segments = n if closed else n - 1
    for i in range(segments):
        j = (i + 1) % n
        idxs = [
            builder.add_vert(left[i][0], left[i][1], z),
            builder.add_vert(left[j][0], left[j][1], z),
            builder.add_vert(right[j][0], right[j][1], z),
            builder.add_vert(right[i][0], right[i][1], z),
        ]
        if builder.add_face(idxs, mat, orient="up"):
            count += 1
    return count


# ---------------------------------------------------------------------------
# Flaechen, Wasser, Strassen, Baeume
# ---------------------------------------------------------------------------


SIDEWALK_HIGHWAYS = {
    "primary", "primary_link", "secondary", "secondary_link",
    "tertiary", "tertiary_link", "residential", "unclassified",
    "living_street", "service",
}
SIDEWALK_WIDE = {
    "primary", "primary_link", "secondary", "secondary_link",
    "tertiary", "tertiary_link",
}
MARK_HIGHWAYS = {
    "motorway", "trunk", "primary", "secondary", "tertiary",
    "unclassified", "residential", "living_street",
}


def _offset_polyline(pts, distance):
    """Versetzt eine offene Linie seitlich (Miter-Joins)."""
    pts = _dedupe_line(pts, False)
    n = len(pts)
    if n < 2:
        return []
    normals = []
    for i in range(n - 1):
        dx = pts[i + 1][0] - pts[i][0]
        dy = pts[i + 1][1] - pts[i][1]
        length = math.hypot(dx, dy)
        if length < 1e-9:
            return []
        normals.append((-dy / length, dx / length))

    out = []
    limit = abs(distance) * 2.5
    for i in range(n):
        if i == 0:
            nx, ny = normals[0]
            scale = distance
        elif i == n - 1:
            nx, ny = normals[-1]
            scale = distance
        else:
            nx = normals[i - 1][0] + normals[i][0]
            ny = normals[i - 1][1] + normals[i][1]
            ml = math.hypot(nx, ny)
            if ml < 1e-9:
                nx, ny = normals[i]
                scale = distance
            else:
                nx /= ml
                ny /= ml
                denom = nx * normals[i - 1][0] + ny * normals[i - 1][1]
                if denom < 0.35:
                    denom = 0.35
                scale = distance / denom
        scale = max(-limit, min(limit, scale))
        out.append((pts[i][0] + nx * scale, pts[i][1] + ny * scale))
    return out


def _add_curb(builder, pts, z0, z1, mat, side):
    pts = _dedupe_line(pts, False)
    count = 0
    for i in range(len(pts) - 1):
        a = pts[i]
        b = pts[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < 1e-6:
            continue
        nx, ny = -dy / length, dx / length
        orient = (-side * nx, -side * ny)
        idxs = [
            builder.add_vert(a[0], a[1], z0),
            builder.add_vert(b[0], b[1], z0),
            builder.add_vert(b[0], b[1], z1),
            builder.add_vert(a[0], a[1], z1),
        ]
        if builder.add_face(idxs, mat, orient=orient):
            count += 1
    return count


def _sidewalk_width(tags, width, closed):
    """Breite des Gehwegs neben einer Strasse (0 = keiner)."""
    hw = tags.get("highway")
    if hw not in SIDEWALK_HIGHWAYS or closed or width < 4.0:
        return 0.0
    if tags.get("sidewalk") == "no":
        return 0.0
    if tags.get("tunnel") in ("yes", "building_passage") or tags.get("covered") == "yes":
        return 0.0
    if tags.get("bridge") in ("yes", "viaduct", "boardwalk"):
        return 0.0
    if hw in SIDEWALK_WIDE:
        return 3.2
    if hw in ("residential", "unclassified", "living_street"):
        return 2.6
    return 2.0


def add_sidewalk(builder, matlib, tags, pts, closed, width, seed):
    sidewalk_width = _sidewalk_width(tags, width, closed)
    if not sidewalk_width:
        return 0

    z0 = _road_z(tags)
    if z0 is None:
        return 0
    z0 += 0.004
    z1 = z0 + 0.14 + ((stable_hash(seed, "sw") % 97) / 97.0) * 0.002

    sides = (-1, 1)
    tag = tags.get("sidewalk")
    if tag == "left":
        sides = (1,)
    elif tag == "right":
        sides = (-1,)

    count = 0
    paving = matlib.sidewalk()
    curb = matlib.curb()
    for side in sides:
        center = _offset_polyline(pts, side * (width * 0.5 + sidewalk_width * 0.5))
        if len(center) >= 2:
            count += add_ribbon(builder, center, sidewalk_width, paving, z1)
        inner = _offset_polyline(pts, side * width * 0.5)
        count += _add_curb(builder, inner, z0, z1, curb, side)
    return count


def add_road_markings(builder, matlib, tags, pts, closed, width, seed):
    hw = tags.get("highway")
    if hw not in MARK_HIGHWAYS or closed or width < 5.2:
        return 0
    if tags.get("junction") == "roundabout":
        return 0
    z = _road_z(tags)
    if z is None:
        return 0
    z += 0.018 + ((stable_hash(seed, "mark") % 97) / 97.0) * 0.001

    oneway = tags.get("oneway") in ("yes", "true", "1", "-1")
    mat = matlib.marking("white" if oneway else "yellow")
    dash, gap = 2.8, 3.2
    half = 0.07
    count = 0
    for i in range(len(pts) - 1):
        a = pts[i]
        b = pts[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < dash + 2.8:
            continue
        ux, uy = dx / length, dy / length
        px, py = -uy, ux
        t = 1.4
        while t + dash <= length - 1.4:
            ax = a[0] + ux * t
            ay = a[1] + uy * t
            bx = ax + ux * dash
            by = ay + uy * dash
            idxs = [
                builder.add_vert(ax + px * half, ay + py * half, z),
                builder.add_vert(bx + px * half, by + py * half, z),
                builder.add_vert(bx - px * half, by - py * half, z),
                builder.add_vert(ax - px * half, ay - py * half, z),
            ]
            if builder.add_face(idxs, mat, orient="up"):
                count += 1
            t += dash + gap
    return count


def add_area_polygon(builder, matlib, tags, outer, holes, seed):
    style = area_style(tags)
    if style is None:
        return False
    if abs(geo.signed_area_xy(outer)) < 2.0:
        return False
    z = style[3] + ((stable_hash(seed, "z") % 997) / 997.0) * 0.012
    return fill_polygon(builder, outer, holes, z, matlib.area(style)) > 0


def add_water_area(builder, matlib, tags, outer, holes, seed):
    z = 0.024 + ((stable_hash(seed, "water") % 991) / 991.0) * 0.004
    return fill_polygon(builder, outer, holes, z, matlib.water()) > 0


def _road_z(tags):
    if tags.get("tunnel") in ("yes", "building_passage") or tags.get("covered") == "yes":
        return None
    z = 0.06
    layer = geo.parse_length(tags.get("layer"), 0) or 0
    if layer > 0:
        z += min(6.0, layer * 3.0)
    if tags.get("bridge") in ("yes", "viaduct", "boardwalk"):
        z += 2.5
    return z


def _effective_road_width(tags, matlib):
    _mat, width_tag, default_width = matlib.road(tags)
    width = geo.parse_length(width_tag, default_width) or default_width
    lanes = geo.parse_length(tags.get("lanes"), None)
    if width_tag is None and lanes:
        width = max(width, lanes * 3.25 + 1.2)
    return max(0.8, min(40.0, width))


def add_road(builder, matlib, tags, pts, closed, seed):
    z = _road_z(tags)
    if z is None:
        return 0
    width = _effective_road_width(tags, matlib)
    z += ((stable_hash(seed, "z") % 991) / 991.0) * 0.004
    return add_ribbon(builder, pts, width, matlib.road(tags)[0], z, closed=closed)


def add_rail(builder, matlib, tags, pts, closed, seed):
    z = _road_z(tags)
    if z is None:
        return 0
    width = geo.parse_length(tags.get("width"), RAIL_DEFAULT_WIDTH) or RAIL_DEFAULT_WIDTH
    width = max(1.0, min(12.0, width))
    z += 0.05 + ((stable_hash(seed, "z") % 991) / 991.0) * 0.004
    return add_ribbon(builder, pts, width, matlib.rail(), z, closed=closed)


def add_waterway(builder, matlib, tags, pts, seed):
    ww = tags.get("waterway") or ""
    width = geo.parse_length(tags.get("width"), WATERWAY_WIDTHS.get(ww, 4.0))
    width = max(0.6, min(40.0, float(width or 4.0)))
    z = 0.04 + ((stable_hash(seed, "z") % 991) / 991.0) * 0.004
    return add_ribbon(builder, pts, width, matlib.waterway(), z)


def add_barrier(builder, matlib, tags, pts, seed):
    barrier = tags.get("barrier") or "wall"
    mat, thickness, default_height = matlib.barrier(barrier)
    height = geo.parse_length(tags.get("height"), default_height) or default_height
    height = max(0.25, min(8.0, float(height)))
    thickness = max(0.05, float(thickness))
    half = thickness * 0.5
    z0 = 0.02

    count = 0
    for i in range(len(pts) - 1):
        a = pts[i]
        b = pts[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < 0.2:
            continue
        nx, ny = -dy / length * half, dx / length * half
        a0 = builder.add_vert(a[0] + nx, a[1] + ny, z0)
        a1 = builder.add_vert(a[0] - nx, a[1] - ny, z0)
        b0 = builder.add_vert(b[0] + nx, b[1] + ny, z0)
        b1 = builder.add_vert(b[0] - nx, b[1] - ny, z0)
        a0t = builder.add_vert(a[0] + nx, a[1] + ny, z0 + height)
        a1t = builder.add_vert(a[0] - nx, a[1] - ny, z0 + height)
        b0t = builder.add_vert(b[0] + nx, b[1] + ny, z0 + height)
        b1t = builder.add_vert(b[0] - nx, b[1] - ny, z0 + height)

        ux, uy = dx / length, dy / length
        for idxs, normal in (
            ([a0, b0, b0t, a0t], (uy, -ux, 0.0)),
            ([b1, a1, a1t, b1t], (-uy, ux, 0.0)),
            ([b0, b1, b1t, b0t], (ux, uy, 0.0)),
            ([a1, a0, a0t, a1t], (-ux, -uy, 0.0)),
        ):
            if builder.add_face(idxs, mat, orient=Vector(normal)):
                count += 1
        if builder.add_face([a0t, b0t, b1t, a1t], mat, orient="up"):
            count += 1
    return count


_SPHERE_CACHE = {}


def _sphere_template(subdiv=1):
    cached = _SPHERE_CACHE.get(subdiv)
    if cached:
        return cached
    bm = bmesh.new()
    try:
        try:
            bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
        except TypeError:
            bmesh.ops.create_icosphere(bm, subdivisions=subdiv, diameter=1.0)
        verts = [tuple(v.co) for v in bm.verts]
        faces = [[v.index for v in f.verts] for f in bm.faces]
    finally:
        bm.free()
    _SPHERE_CACHE[subdiv] = (verts, faces)
    return verts, faces


CONIFER_GENERA = {"pinus", "picea", "abies", "larix", "taxus", "pseudotsuga", "thuja", "cedrus"}


def _is_conifer(tags):
    if tags.get("leaf_type") == "needleleaved":
        return True
    genus = (tags.get("genus") or tags.get("genus:de") or "").strip().lower()
    return genus in CONIFER_GENERA or genus in ("kiefer", "fichte", "tanne", "laerche", "eibe")


def _trunk(builder, mat, x, y, r0, r1, h, sides=7):
    bottom = [builder.add_vert(x + math.cos(2 * math.pi * k / sides) * r0,
                               y + math.sin(2 * math.pi * k / sides) * r0, -0.05) for k in range(sides)]
    top = [builder.add_vert(x + math.cos(2 * math.pi * k / sides) * r1,
                            y + math.sin(2 * math.pi * k / sides) * r1, h) for k in range(sides)]
    for k in range(sides):
        j = (k + 1) % sides
        builder.add_face([bottom[k], bottom[j], top[j], top[k]], mat)


def add_tree(builder, matlib, tags, pos, seed, stats, detail=2):
    if stats["trees"] >= MAX_TREES:
        return False
    height = geo.parse_length(tags.get("height"), None)
    scale = (height / 9.0) if height else (0.8 + (stable_hash(seed, "s") % 60) / 100.0)
    scale = max(0.4, min(3.0, scale))
    x, y = pos
    trunk_mat = matlib.trunk()
    leaf_mat = matlib.leaves(stable_hash(seed, "leaf"))

    if _is_conifer(tags):
        total = 9.0 * scale
        _trunk(builder, trunk_mat, x, y, 0.2 * scale, 0.08 * scale, total * 0.5)
        tiers = 4
        sides = 9
        for t in range(tiers):
            z0 = total * (0.2 + 0.18 * t)
            z1 = z0 + total * 0.38
            r = 2.2 * scale * (1.0 - t / (tiers + 0.6))
            rot = (stable_hash(seed, "t", t) % 100) / 100.0
            ring = [builder.add_vert(x + math.cos(2 * math.pi * (k + rot) / sides) * r,
                                     y + math.sin(2 * math.pi * (k + rot) / sides) * r, z0) for k in range(sides)]
            tip = builder.add_vert(x, y, z1)
            for k in range(sides):
                builder.add_face([ring[k], ring[(k + 1) % sides], tip], leaf_mat)
            builder.add_face(list(reversed(ring)), leaf_mat)
        stats["trees"] += 1
        return True

    trunk_h = 2.6 * scale
    canopy_r = (2.0 + (stable_hash(seed, "r") % 60) / 100.0) * scale
    _trunk(builder, trunk_mat, x, y, 0.22 * scale, 0.13 * scale, trunk_h + canopy_r * 0.6)

    # Krone aus vielen kleinen, verformten Blattbuescheln: unregelmaessige,
    # luftige Silhouette statt einer glatten Kugel
    verts, faces = _sphere_template(detail)
    clumps = 9 + stable_hash(seed, "n") % 5
    centre_z = trunk_h + canopy_r * 0.9
    for k in range(clumps):
        h1 = stable_hash(seed, "b", k)
        ang = (h1 % 360) * math.pi / 180.0
        elev = (((h1 >> 9) % 100) / 100.0 - 0.35) * math.pi * 0.7
        reach = canopy_r * (0.45 + ((h1 >> 17) % 40) / 100.0)
        br = canopy_r * (0.38 + ((h1 >> 4) % 22) / 100.0)
        bx = x + math.cos(ang) * math.cos(elev) * reach
        by = y + math.sin(ang) * math.cos(elev) * reach
        bz = centre_z + math.sin(elev) * reach * 0.8
        base = len(builder.verts)
        for i, (vx, vy, vz) in enumerate(verts):
            jitter = 1.0 + ((stable_hash(seed, k, i) % 100) / 100.0 - 0.5) * 0.45
            builder.verts.append((bx + vx * br * jitter, by + vy * br * jitter, bz + vz * br * 0.8 * jitter))
        for face in faces:
            builder.add_face([base + i for i in face], leaf_mat)
    stats["trees"] += 1
    return True


# ---------------------------------------------------------------------------
# Gesamtaufbau
# ---------------------------------------------------------------------------


def _new_builder(name, smooth=False):
    return MeshBuilder(name, smooth=smooth)


def build(dataset, options, collection, area_polygon):
    matlib = MaterialLibrary(options.get("textures", True))
    stats = {
        "buildings": 0,
        "windows": 0,
        "roads": 0,
        "railways": 0,
        "areas": 0,
        "water": 0,
        "waterways": 0,
        "trees": 0,
        "barriers": 0,
        "furniture": 0,
        "objects": 0,
    }

    bounds = None
    if area_polygon and len(area_polygon) >= 3:
        xs = [p[0] for p in area_polygon]
        ys = [p[1] for p in area_polygon]
        bounds = (min(xs), min(ys), max(xs), max(ys))

    # Grundflaeche: etwas groesser als der Bereich, damit angeschnittene
    # Strassen und Gebaeude nicht ueber einer Luecke schweben.
    if options.get("ground", True) and bounds is not None:
        ground = _new_builder("OSM Grundflaeche")
        pad = 12.0
        ring = geo.ensure_ccw([
            (bounds[0] - pad, bounds[1] - pad),
            (bounds[2] + pad, bounds[1] - pad),
            (bounds[2] + pad, bounds[3] + pad),
            (bounds[0] - pad, bounds[3] + pad),
        ])
        if fill_polygon(ground, ring, [], -0.02, matlib.ground()) > 0:
            if ground.to_object(collection):
                stats["objects"] += 1

    # Landnutzung / Freizeitflaechen
    if options.get("areas", True):
        builder = _new_builder("OSM Landnutzung")
        for tags, outer, holes, oid in dataset.iter_area_polygons():
            if bounds is not None:
                outer = _clip_polygon(outer, bounds)
                if not outer:
                    continue
                holes = [h for h in (_clip_polygon(h, bounds) for h in holes) if h]
            seed = stable_hash(oid, tags.get("landuse"), tags.get("leisure"), tags.get("natural"))
            if add_area_polygon(builder, matlib, tags, outer, holes, seed):
                stats["areas"] += 1
        if builder.to_object(collection):
            stats["objects"] += 1

    # Wasserflaechen und -wege
    if options.get("water", True):
        water = _new_builder("OSM Wasserflaechen")
        for tags, outer, holes, oid in dataset.iter_water_areas():
            if bounds is not None:
                outer = _clip_polygon(outer, bounds)
                if not outer:
                    continue
                holes = [h for h in (_clip_polygon(h, bounds) for h in holes) if h]
            seed = stable_hash(oid, "water")
            if add_water_area(water, matlib, tags, outer, holes, seed):
                stats["water"] += 1
        if water.to_object(collection):
            stats["objects"] += 1

        waterway = _new_builder("OSM Wasserwege")
        for tags, pts, closed, oid in dataset.iter_waterways():
            seed = stable_hash(oid, "waterway")
            parts = clip_way(pts, closed, bounds) if bounds is not None else [(pts, closed)]
            added = False
            for part_pts, part_closed in parts:
                if add_waterway(waterway, matlib, tags, part_pts, seed):
                    added = True
            if added:
                stats["waterways"] += 1
        if waterway.to_object(collection):
            stats["objects"] += 1

    # Strassen (Fahrbahn, Gehwege und Markierungen getrennt)
    if options.get("roads", True):
        roads = _new_builder("OSM Strassen")
        sidewalks = _new_builder("OSM Gehwege")
        markings = _new_builder("OSM Markierungen")
        for tags, pts, closed, oid in dataset.iter_roads():
            seed = stable_hash(oid, "road")
            parts = clip_way(pts, closed, bounds) if bounds is not None else [(pts, closed)]
            added = False
            for part_pts, part_closed in parts:
                if add_road(roads, matlib, tags, part_pts, part_closed, seed):
                    added = True
                width = _effective_road_width(tags, matlib)
                add_sidewalk(sidewalks, matlib, tags, part_pts, part_closed, width, seed)
                add_road_markings(markings, matlib, tags, part_pts, part_closed, width, seed)
            if added:
                stats["roads"] += 1
        for builder in (roads, sidewalks, markings):
            if builder.to_object(collection):
                stats["objects"] += 1

    # Bahnen
    if options.get("railways", True):
        rails = _new_builder("OSM Bahnen")
        for tags, pts, closed, oid in dataset.iter_railways():
            seed = stable_hash(oid, "rail")
            parts = clip_way(pts, closed, bounds) if bounds is not None else [(pts, closed)]
            added = False
            for part_pts, part_closed in parts:
                if add_rail(rails, matlib, tags, part_pts, part_closed, seed):
                    added = True
            if added:
                stats["railways"] += 1
        if rails.to_object(collection):
            stats["objects"] += 1

    # Strassenindex, Eingaenge und Laeden fuer Fassaden und Stadtmoebel
    roads_index = furniture.RoadIndex()
    for tags, pts, closed, _oid in dataset.iter_roads():
        z = _road_z(tags)
        if z is None:
            continue
        width = _effective_road_width(tags, matlib)
        roads_index.add(pts, width * 0.5, z, _sidewalk_width(tags, width, closed))
    inside = None
    if bounds is not None:
        inside = lambda p: _inside_rect(p, bounds, eps=0.5)  # noqa: E731
    ctx = furniture.collect(dataset, inside)
    ctx["roads"] = roads_index
    ctx["region"] = furniture.region_of(dataset.proj.lat0, dataset.proj.lon0)

    # Gebaeude
    if options.get("buildings", True):
        features = list(dataset.iter_buildings())
        # Ein building:part, das exakt auf einem Gebaeude-Umriss liegt, wird
        # nicht zusaetzlich gebaut (sonst z-fighting an Waenden und Daechern).
        outlines = set()
        for tags, outer, holes, oid in features:
            if not tags.get("building:part"):
                outlines.add(_footprint_key(outer))
        features = [
            f for f in features
            if not f[0].get("building:part") or _footprint_key(f[1]) not in outlines
        ]

        windows = _new_builder("OSM Fassadendetails")
        if options.get("separate_buildings", False):
            for tags, outer, holes, oid in features:
                if bounds is not None:
                    outer, holes = _clip_rings(outer, holes, bounds)
                    if not outer:
                        continue
                seed = stable_hash(oid, tags.get("name"), "building")
                one = _new_builder("OSM Gebaeude " + str(oid))
                if add_building(one, windows, matlib, options, tags, outer, holes, seed, stats, ctx):
                    if one.to_object(collection):
                        stats["objects"] += 1
        else:
            buildings = _new_builder("OSM Gebaeude")
            for tags, outer, holes, oid in features:
                if bounds is not None:
                    outer, holes = _clip_rings(outer, holes, bounds)
                    if not outer:
                        continue
                seed = stable_hash(oid, tags.get("name"), "building")
                add_building(buildings, windows, matlib, options, tags, outer, holes, seed, stats, ctx)
            if buildings.to_object(collection):
                stats["objects"] += 1
        if windows.to_object(collection):
            stats["objects"] += 1

    # Mauern, Zaeune, Hecken
    if options.get("barriers", True):
        barriers = _new_builder("OSM Mauern und Hecken")
        for tags, pts, oid in dataset.iter_barriers():
            seed = stable_hash(oid, tags.get("barrier"))
            parts = clip_way(pts, False, bounds, margin=2.0) if bounds is not None else [(pts, False)]
            added = False
            for part_pts, _part_closed in parts:
                if add_barrier(barriers, matlib, tags, part_pts, seed):
                    added = True
            if added:
                stats["barriers"] += 1
        if barriers.to_object(collection):
            stats["objects"] += 1

    # Baeume
    if options.get("trees", True):
        trees = _new_builder("OSM Baeume", smooth=True)
        tree_list = list(dataset.iter_trees())
        detail = 2 if len(tree_list) <= 1500 else 1  # 1 = Ikosaeder (20 Flaechen), nur bei sehr vielen Baeumen
        for tags, pos, nid in tree_list:
            if bounds is not None and not _inside_rect(pos, bounds, eps=1.0):
                continue
            seed = stable_hash(nid, "tree")
            add_tree(trees, matlib, tags, pos, seed, stats, detail)
        if trees.to_object(collection):
            stats["objects"] += 1

    # Stadtmoebel
    if options.get("furniture", True) and ctx["items"]:
        street = _new_builder("OSM Stadtmoebel")
        furniture.build_furniture(street, matlib, ctx["items"], roads_index, stats, ctx["region"])
        if street.to_object(collection):
            stats["objects"] += 1

    return stats
