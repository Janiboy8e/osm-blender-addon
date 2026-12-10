"""Stadtmoebel aus OSM-Punkten: Laternen, Baenke, Poller, Ampeln, Schilder ...

Die Objekte werden zur naechsten Strasse ausgerichtet und auf Fahrbahn- bzw.
Gehweghoehe gestellt.
"""

from __future__ import annotations

import math

from mathutils import Vector

from .geo import parse_length, stable_hash

MAX_FURNITURE = 20000
_CELL = 25.0

SHOP_AMENITIES = {
    "restaurant", "cafe", "fast_food", "bar", "pub", "bank", "pharmacy", "ice_cream",
    "bakery", "biergarten", "post_office", "cinema",
}


def region_of(lat, lon):
    """Grobe Region fuer den Stil der Stadtmoebel: "nyc", "us" oder "eu"."""
    if 40.45 < lat < 40.95 and -74.3 < lon < -73.65:
        return "nyc"
    if 24.0 < lat < 50.0 and -125.0 < lon < -66.0:
        return "us"
    return "eu"


class RoadIndex:
    """Raster aus Strassensegmenten fuer Abstands- und Richtungsabfragen."""

    def __init__(self):
        self._grid = {}

    def add(self, pts, half_width, z, sidewalk):
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            seg = (a, b, half_width, z, sidewalk)
            x0, x1 = sorted((a[0], b[0]))
            y0, y1 = sorted((a[1], b[1]))
            for cx in range(int(math.floor(x0 / _CELL)), int(math.floor(x1 / _CELL)) + 1):
                for cy in range(int(math.floor(y0 / _CELL)), int(math.floor(y1 / _CELL)) + 1):
                    self._grid.setdefault((cx, cy), []).append(seg)

    def nearest(self, p, radius=1, min_half_width=0.0):
        """(Abstand, Fusspunkt, Richtung, Segment) der naechsten Strasse oder None."""
        cx, cy = int(math.floor(p[0] / _CELL)), int(math.floor(p[1] / _CELL))
        best = None
        for gx in range(cx - radius, cx + radius + 1):
            for gy in range(cy - radius, cy + radius + 1):
                for seg in self._grid.get((gx, gy), ()):
                    if seg[2] < min_half_width:
                        continue
                    a, b = seg[0], seg[1]
                    abx, aby = b[0] - a[0], b[1] - a[1]
                    denom = abx * abx + aby * aby
                    if denom < 1e-9:
                        continue
                    t = max(0.0, min(1.0, ((p[0] - a[0]) * abx + (p[1] - a[1]) * aby) / denom))
                    fx, fy = a[0] + abx * t, a[1] + aby * t
                    d = math.hypot(p[0] - fx, p[1] - fy)
                    if best is None or d < best[0]:
                        ln = math.sqrt(denom)
                        best = (d, (fx, fy), (abx / ln, aby / ln), seg)
        return best

    def distance(self, p):
        near = self.nearest(p)
        return near[0] if near else 1e9

    def ground_z(self, p):
        """Hoehe von Fahrbahn bzw. Gehweg an der Stelle p (sonst Boden)."""
        near = self.nearest(p, radius=0)
        if near is None:
            return 0.0
        d, _foot, _dir, (_a, _b, hw, z, sidewalk) = near
        if d <= hw:
            return z
        if sidewalk and d <= hw + sidewalk + 0.2:
            return z + 0.148
        return 0.0


def collect(dataset, inside=None):
    """Sammelt Eingaenge, Laden-Punkte und Stadtmoebel aus den Knoten."""
    entrances, shops, items = [], [], []
    for nid, tags in dataset.node_tags.items():
        if nid not in dataset.nodes:
            continue
        kind = _kind(tags)
        ent = tags.get("entrance") or (tags.get("door") and "yes")
        if not kind and not ent and not tags.get("shop") and tags.get("amenity") not in SHOP_AMENITIES:
            continue
        p = dataset.xy(nid)
        if inside is not None and not inside(p):
            continue
        if ent and ent != "no":
            entrances.append((p[0], p[1], ent == "main"))
        if tags.get("shop") or tags.get("amenity") in SHOP_AMENITIES:
            shops.append(p)
        if kind:
            items.append((kind, p, tags, nid))
    return {"entrances": entrances, "shops": shops, "items": items}


def _kind(tags):
    hw = tags.get("highway")
    am = tags.get("amenity")
    if hw == "street_lamp":
        return "lamp"
    if hw == "crossing" and tags.get("crossing") not in ("unmarked", "no", "informal"):
        return "crosswalk"
    if hw == "traffic_signals" or tags.get("crossing") == "traffic_signals":
        return "signals"
    if hw == "stop":
        return "stop_sign"
    if hw == "give_way":
        return "give_way"
    if hw == "bus_stop" or tags.get("railway") == "tram_stop" or (
        tags.get("public_transport") == "platform" and tags.get("bus") == "yes"
    ):
        return "shelter" if tags.get("shelter") == "yes" else "stop_pole"
    if am == "bench" or tags.get("leisure") == "bench":
        return "bench"
    if am == "waste_basket":
        return "bin"
    if am == "bicycle_parking":
        return "bike"
    if am == "post_box":
        return "post_box"
    if am in ("vending_machine", "parcel_locker", "atm") and tags.get("indoor") != "yes" \
            and not tags.get("level"):
        return "machine"
    if am == "recycling" and tags.get("recycling_type") == "container":
        return "recycling"
    if am == "drinking_water":
        return "fountain"
    if tags.get("barrier") == "bollard":
        return "bollard"
    if tags.get("emergency") == "fire_hydrant":
        return "hydrant_pillar" if tags.get("fire_hydrant:type") == "pillar" else "hydrant_cover"
    mm = tags.get("man_made")
    if mm == "street_cabinet":
        return "cabinet"
    if mm == "manhole":
        return "manhole"
    if tags.get("advertising") == "column":
        return "column"
    if tags.get("leisure") == "picnic_table":
        return "picnic"
    if tags.get("railway") == "subway_entrance":
        return "subway"
    if mm == "flagpole":
        return "flagpole"
    if am == "bicycle_rental" and tags.get("bicycle_rental", "docking_station") == "docking_station":
        return "bike_rental"
    return None


# ---------------------------------------------------------------------------
# Grundkoerper
# ---------------------------------------------------------------------------


class _Local:
    """Lokales System am Objekt: u entlang der Strasse, v zur Strasse hin."""

    def __init__(self, b, x, y, z, u):
        self.b, self.x, self.y, self.z = b, x, y, z
        self.u = u
        self.v = (-u[1], u[0])

    def p(self, du, dv, dz):
        u, v = self.u, self.v
        return (self.x + u[0] * du + v[0] * dv, self.y + u[1] * du + v[1] * dv, self.z + dz)

    def box(self, u0, u1, v0, v1, z0, z1, mat):
        b = self.b
        c = [b.add_vert(*self.p(du, dv, dz)) for dz in (z0, z1) for dv in (v0, v1) for du in (u0, u1)]
        # c: 0..3 unten, 4..7 oben; Reihenfolge (u0v0, u1v0, u0v1, u1v1)
        n = 0
        cu, cv = (u0 + u1) * 0.5, (v0 + v1) * 0.5
        centre = Vector(self.p(cu, cv, (z0 + z1) * 0.5))
        for idxs in ((4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)):
            pts = [Vector(b.verts[c[i]]) for i in idxs]
            mid = sum(pts, Vector()) / 4.0
            if b.add_face([c[i] for i in idxs], mat, orient=mid - centre):
                n += 1
        return n

    def cyl(self, du, dv, z0, z1, r, mat, sides=8, r_top=None, cap=True):
        b = self.b
        r_top = r if r_top is None else r_top
        cx, cy, _ = self.p(du, dv, 0.0)
        bot, top = [], []
        for k in range(sides):
            ang = 2.0 * math.pi * k / sides
            ca, sa = math.cos(ang), math.sin(ang)
            bot.append(b.add_vert(cx + ca * r, cy + sa * r, self.z + z0))
            top.append(b.add_vert(cx + ca * r_top, cy + sa * r_top, self.z + z1))
        for k in range(sides):
            j = (k + 1) % sides
            ang = 2.0 * math.pi * (k + 0.5) / sides
            b.add_face([bot[k], bot[j], top[j], top[k]], mat, orient=Vector((math.cos(ang), math.sin(ang), 0)))
        if cap and r_top > 1e-4:
            b.add_face(top, mat, orient="up")
        return sides + 1

    def panel(self, du, dv, dz, outline, mat, facing):
        """Ebene Flaeche senkrecht zu v (z. B. Schild); outline in (u, z)."""
        idxs = [self.b.add_vert(*self.p(du + ou, dv, dz + oz)) for ou, oz in outline]
        n = (self.v[0] * facing, self.v[1] * facing, 0.0)
        return 1 if self.b.add_face(idxs, mat, orient=Vector(n)) else 0

    def disk(self, du, dv, dz, r, mat, sides=12):
        cx, cy, cz = self.p(du, dv, dz)
        idxs = [self.b.add_vert(cx + math.cos(2 * math.pi * k / sides) * r,
                                cy + math.sin(2 * math.pi * k / sides) * r, cz) for k in range(sides)]
        return 1 if self.b.add_face(idxs, mat, orient="up") else 0


def _poly(r, sides, rot=0.0):
    return [(math.cos(rot + 2 * math.pi * k / sides) * r, math.sin(rot + 2 * math.pi * k / sides) * r)
            for k in range(sides)]


# ---------------------------------------------------------------------------
# Einzelne Moebel (Ursprung am Boden; v zeigt zur Strasse)
# ---------------------------------------------------------------------------


def _lamp(L, m, tags, road_d, us=False):
    default = 9.0 if us else (7.5 if road_d and road_d > 6 else 5.0)
    h = parse_length(tags.get("height"), None) or default
    h = max(3.0, min(14.0, h))
    pole = m("steel") if us else m("metal_dark")
    L.cyl(0, 0, -0.15, 0.9 if us else 0.7, 0.16 if us else 0.11, pole)
    L.cyl(0, 0, 0.7, h, 0.09 if us else 0.07, pole, r_top=0.06 if us else 0.05)
    if road_d is not None and road_d < 12:
        arm = 2.6 if us else min(1.6, max(0.6, h * 0.18))
        L.box(-0.04, 0.04, 0.0, arm, h - 0.06, h + 0.02, m("metal_dark"))
        L.box(-0.16, 0.16, arm - 0.1, arm + 0.45, h - 0.14, h + 0.02, m("metal_dark"))
        L.b.add_face([L.b.add_vert(*L.p(du, dv, h - 0.145)) for du, dv in
                      ((-0.13, arm - 0.06), (0.13, arm - 0.06), (0.13, arm + 0.41), (-0.13, arm + 0.41))],
                     m("lamp_light"), orient=Vector((0, 0, -1)))
    else:
        # Mastaufsatzleuchte (Laterne)
        L.cyl(0, 0, h, h + 0.5, 0.18, m("lamp_light"), sides=6, r_top=0.22, cap=False)
        L.cyl(0, 0, h + 0.5, h + 0.75, 0.26, m("metal_dark"), sides=6, r_top=0.03)


def _bench(L, m, tags):
    wood = m("wood") if tags.get("material") not in ("metal", "steel", "stone", "concrete") else m("metal_dark")
    if tags.get("material") in ("stone", "concrete"):
        L.box(-0.9, 0.9, -0.25, 0.25, -0.1, 0.45, m("concrete"))
        return
    for k in range(3):
        v0 = -0.22 + k * 0.155
        L.box(-0.9, 0.9, v0, v0 + 0.125, 0.42, 0.46, wood)
    if tags.get("backrest") != "no":
        for k in range(2):
            z0 = 0.55 + k * 0.17
            L.box(-0.9, 0.9, -0.3, -0.26, z0, z0 + 0.12, wood)
    for du in (-0.75, 0.75):
        L.box(du - 0.03, du + 0.03, -0.22, 0.22, -0.1, 0.42, m("metal_dark"))
        if tags.get("backrest") != "no":
            L.box(du - 0.03, du + 0.03, -0.32, -0.25, -0.1, 0.9, m("metal_dark"))


def _bin(L, m):
    L.cyl(0, 0, -0.1, 0.95, 0.035, m("steel"), sides=6)
    L.cyl(0, 0.12, 0.3, 0.95, 0.2, m("metal_dark"), sides=10, r_top=0.21)


def _bike(L, m, tags):
    cap = parse_length(tags.get("capacity"), None) or 6
    stands = int(max(1, min(12, round(cap / 2.0))))
    if tags.get("bicycle_parking") in ("wall_loops", "ground_slots"):
        stands = 1
    start = -(stands - 1) * 0.5
    for k in range(stands):
        du = (start + k) * 1.0
        for dv in (-0.35, 0.35):
            L.cyl(du, dv, -0.1, 0.8, 0.025, m("steel"), sides=6)
        L.box(du - 0.025, du + 0.025, -0.37, 0.37, 0.76, 0.82, m("steel"))


def _signals(L, m, road, us=False):
    """Zwei Ampelmasten an den Fahrbahnraendern, Signalgeber entlang der Strasse."""
    _d, foot, dr, seg = road
    hw = seg[2] + 0.6
    z = seg[3] + (0.148 if seg[4] else 0.0)
    perp = (-dr[1], dr[0])
    for side in (-1, 1):
        x, y = foot[0] + perp[0] * hw * side, foot[1] + perp[1] * hw * side
        S = _Local(L.b, x, y, z, (dr[1], -dr[0]))  # v == Strassenrichtung
        if us:
            # Mast mit Ausleger; Signalgeber haengt ueber der Fahrbahn
            reach = side * min(hw - 0.5, 4.5)  # u == -perp: positiv zeigt zur Fahrbahnmitte
            S.cyl(0, 0, -0.15, 6.4, 0.11, m("metal_dark"), sides=8, r_top=0.08)
            S.box(min(0, reach), max(0, reach), -0.05, 0.05, 6.0, 6.12, m("metal_dark"))
            ox, top = reach, 5.95
        else:
            S.cyl(0, 0, -0.15, 3.3, 0.06, m("steel"), sides=6)
            ox, top = 0.0, 3.2
        S.box(ox - 0.15, ox + 0.15, -0.14, 0.14, top - 0.9, top, m("metal_dark"))
        for k, kind in enumerate(("signal_red", "metal_dark", "signal_green")):
            zc = top - 0.17 - k * 0.3
            S.panel(ox, side * 0.145, 0, [(ou, zc + oz) for ou, oz in _poly(0.1, 10)], m(kind), side)


def _sign(L, m, kind):
    L.cyl(0, 0, -0.15, 2.4, 0.03, m("steel"), sides=6)
    if kind == "stop_sign":
        L.panel(0, 0.04, 2.25, _poly(0.32, 8, math.pi / 8), m("sign_red"), 1)
        L.panel(0, 0.035, 2.25, _poly(0.34, 8, math.pi / 8), m("sign_white"), 1)
    else:
        tri = [(0.0, -0.33), (0.38, 0.33), (-0.38, 0.33)]
        L.panel(0, 0.04, 2.15, [(x * 0.72, z * 0.72) for x, z in tri], m("sign_white"), 1)
        L.panel(0, 0.035, 2.15, tri, m("sign_red"), 1)


def _stop_pole(L, m):
    L.cyl(0, 0, -0.15, 2.6, 0.035, m("steel"), sides=6)
    L.panel(0, 0.04, 2.45, _poly(0.22, 16), m("yellow"), 1)
    L.panel(0, 0.035, 2.45, _poly(0.25, 16), m("green"), 1)


def _shelter(L, m):
    # Rueckwand auf der strassenabgewandten Seite
    L.box(-1.8, 1.8, -0.75, -0.72, 0.1, 2.3, m("glass"))
    for du in (-1.8, 1.8):
        L.box(du - 0.015, du + 0.015, -0.72, 0.2, 0.1, 2.3, m("glass"))
        L.box(du - 0.04, du + 0.04, -0.8, -0.72, -0.1, 2.45, m("metal_dark"))
    L.box(-1.9, 1.9, -0.85, 0.45, 2.45, 2.55, m("metal_dark"))
    L.box(-1.2, 1.2, -0.68, -0.4, 0.45, 0.5, m("metal_dark"))
    _stop_pole(_Local(L.b, *L.p(2.3, 0.2, 0)[:2], L.z, L.u), m)


def _bollard(L, m):
    L.cyl(0, 0, -0.15, 0.9, 0.08, m("metal_dark"), sides=8)
    L.cyl(0, 0, 0.9, 0.95, 0.08, m("metal_dark"), sides=8, r_top=0.04)


def _hydrant(L, m):
    L.cyl(0, 0, -0.1, 0.75, 0.11, m("red"), sides=10)
    L.cyl(0, 0, 0.75, 0.9, 0.13, m("red"), sides=10, r_top=0.05)
    L.box(-0.2, 0.2, -0.04, 0.04, 0.45, 0.53, m("red"))


def _cabinet(L, m, tags):
    h = parse_length(tags.get("height"), None) or 1.25
    L.box(-0.45, 0.45, -0.17, 0.17, -0.05, min(2.2, h), m("cabinet"))
    L.box(-0.48, 0.48, -0.2, 0.2, min(2.2, h), min(2.2, h) + 0.04, m("cabinet"))


def _post_box(L, m, us=False):
    if us:
        # USPS-Briefkasten: blau, auf vier Fuessen, gewoelbter Deckel
        for du in (-0.24, 0.24):
            for dv in (-0.24, 0.24):
                L.box(du - 0.03, du + 0.03, dv - 0.03, dv + 0.03, -0.05, 0.25, m("usps"))
        L.box(-0.27, 0.27, -0.27, 0.27, 0.25, 1.05, m("usps"))
        L.cyl(0, 0, 1.05, 1.22, 0.3, m("usps"), sides=12, r_top=0.12)
        return
    L.cyl(0, 0, -0.1, 0.7, 0.04, m("metal_dark"), sides=6)
    L.box(-0.22, 0.22, -0.16, 0.16, 0.7, 1.3, m("yellow"))


def _machine(L, m):
    L.box(-0.45, 0.45, -0.35, 0.35, -0.05, 1.9, m("metal_dark"))
    L.box(-0.35, 0.35, 0.35, 0.37, 0.8, 1.7, m("glass"))


def _recycling(L, m, seed):
    colours = ("green", "wood", "sign_white")
    for k in range(3):
        du = (k - 1) * 1.7
        L.box(du - 0.75, du + 0.75, -0.7, 0.7, -0.05, 1.6, m(colours[(seed + k) % 3]))


def _column(L, m):
    L.cyl(0, 0, -0.1, 2.9, 0.6, m("sign_white"), sides=16)
    L.cyl(0, 0, 2.9, 3.05, 0.68, m("green"), sides=16)
    L.cyl(0, 0, 3.05, 3.5, 0.6, m("green"), sides=16, r_top=0.08)


def _picnic(L, m):
    L.box(-0.9, 0.9, -0.38, 0.38, 0.72, 0.77, m("wood"))
    for dv in (-0.65, 0.65):
        L.box(-0.9, 0.9, dv - 0.14, dv + 0.14, 0.42, 0.46, m("wood"))
    for du in (-0.7, 0.7):
        L.box(du - 0.04, du + 0.04, -0.8, 0.8, -0.05, 0.42, m("wood"))
        L.box(du - 0.04, du + 0.04, -0.06, 0.06, 0.42, 0.72, m("wood"))


def _fountain(L, m):
    L.cyl(0, 0, -0.1, 0.95, 0.12, m("steel"), sides=10)
    L.box(-0.03, 0.03, 0.0, 0.2, 0.85, 0.9, m("steel"))


def water_tank(L, matlib, seed):
    """New Yorker Holz-Wassertank auf Stahlgeruest (L am Dachboden)."""
    def m(kind):
        return matlib.furniture(kind)
    h = stable_hash(seed, "tankdim")
    r = 2.3 + (h % 10) / 10.0
    legs = 3.0 + ((h >> 4) % 15) / 10.0
    tank = 4.6 + ((h >> 8) % 12) / 10.0
    for k in range(4):
        ang = math.pi / 4 + k * math.pi / 2
        L.cyl(math.cos(ang) * r * 0.75, math.sin(ang) * r * 0.75, 0.0, legs, 0.12, m("metal_dark"), sides=6)
    L.box(-r * 0.85, r * 0.85, -0.08, 0.08, legs * 0.45, legs * 0.45 + 0.15, m("metal_dark"))
    L.box(-0.08, 0.08, -r * 0.85, r * 0.85, legs * 0.45, legs * 0.45 + 0.15, m("metal_dark"))
    L.cyl(0, 0, legs - 0.2, legs, r + 0.25, m("metal_dark"), sides=16)
    L.cyl(0, 0, legs, legs + tank, r, m("tank_wood"), sides=20, cap=False)
    for k in range(4):
        z = legs + 0.5 + k * (tank - 0.8) / 3.0
        L.cyl(0, 0, z, z + 0.07, r + 0.03, m("metal_dark"), sides=20, cap=False)
    L.cyl(0, 0, legs + tank, legs + tank + r * 0.65, r + 0.1, m("tank_roof"), sides=20, r_top=0.15)


def _subway(L, m):
    """U-Bahn-Eingang: Treppenoeffnung mit Gelaender und gruenen Laternen."""
    L.box(-1.6, 1.6, -0.85, 0.85, -0.02, 0.005, m("subway_hole"))
    for du0, du1, dv0, dv1 in ((-1.65, 1.65, -0.9, -0.84), (-1.65, 1.65, 0.84, 0.9), (-1.65, -1.59, -0.9, 0.9)):
        L.box(du0, du1, dv0, dv1, 0.0, 1.05, m("metal_dark"))
    for dv in (-0.87, 0.87):
        L.cyl(1.62, dv, 0.0, 2.2, 0.05, m("metal_dark"), sides=8)
        L.cyl(1.62, dv, 2.2, 2.55, 0.16, m("subway_globe"), sides=10, r_top=0.12)


def _flagpole(L, m, tags, us):
    h = max(4.0, min(30.0, parse_length(tags.get("height"), None) or 9.0))
    L.cyl(0, 0, -0.15, h, 0.07, m("steel"), sides=8, r_top=0.04)
    flag = m("flag_us") if us else m("sign_white")
    L.panel(0.0, 0.0, h - 1.15, [(0.05, 0.0), (1.85, 0.0), (1.85, 1.0), (0.05, 1.0)], flag, 1)


def _bike_rental(L, m, tags):
    cap = parse_length(tags.get("capacity"), None) or 15
    docks = int(max(4, min(40, cap)))
    length = docks * 0.75
    L.box(-length * 0.5, length * 0.5, -0.12, 0.12, -0.02, 0.06, m("steel"))
    for k in range(docks):
        du = -length * 0.5 + (k + 0.5) * 0.75
        L.box(du - 0.06, du + 0.06, -0.09, 0.09, 0.06, 0.85, m("bike_blue"))
    L.box(-length * 0.5 - 1.0, -length * 0.5 - 0.5, -0.3, 0.3, -0.02, 2.2, m("bike_blue"))


def _crosswalk(builder, matlib, road, us):
    """Zebrastreifen quer ueber die Fahrbahn (Balken parallel zur Fahrtrichtung)."""
    _d, foot, dr, seg = road
    hw, z = seg[2], seg[3] + 0.012
    perp = (-dr[1], dr[0])
    depth = 3.0 if us else 4.0  # Breite des Uebergangs entlang der Strasse
    bar, gap = (0.6, 0.6) if us else (0.5, 0.5)
    mat = matlib.marking("white")
    s = -hw + 0.3
    while s + bar <= hw - 0.3:
        corners = []
        for a, b in ((s, -depth / 2), (s + bar, -depth / 2), (s + bar, depth / 2), (s, depth / 2)):
            corners.append(builder.add_vert(foot[0] + perp[0] * a + dr[0] * b, foot[1] + perp[1] * a + dr[1] * b, z))
        builder.add_face(corners, mat, orient="up")
        s += bar + gap


def build_furniture(builder, matlib, items, roads, stats, region="eu"):
    def m(kind):
        return matlib.furniture(kind)

    count = 0
    for kind, p, tags, nid in items:
        if count >= MAX_FURNITURE:
            break
        seed = stable_hash(nid, "furniture")
        near = roads.nearest(p) if roads is not None else None
        road_d = near[0] if near else None

        # Ausrichtung: zur Strasse hin, sonst per direction-Tag oder Zufall
        direction = parse_length(tags.get("direction"), None)
        if near is not None and near[0] > 0.05 and direction is None:
            vx, vy = near[1][0] - p[0], near[1][1] - p[1]
            ln = math.hypot(vx, vy)
            u = (vy / ln, -vx / ln)
        elif near is not None and direction is None:
            u = near[2]
        else:
            ang = math.radians(direction) if direction is not None else (seed % 360) * math.pi / 180.0
            u = (math.cos(ang), -math.sin(ang))

        z = roads.ground_z(p) if roads is not None else 0.0
        L = _Local(builder, p[0], p[1], z, u)

        us = region in ("us", "nyc")
        if kind == "hydrant_cover" and us and tags.get("fire_hydrant:type") != "underground":
            kind = "hydrant_pillar"
        if kind == "crosswalk":
            lane = roads.nearest(p, min_half_width=2.4) if roads is not None else None
            if lane is None or lane[0] > lane[3][2]:
                continue
            _crosswalk(builder, matlib, lane, us)
        elif kind == "lamp":
            _lamp(L, m, tags, road_d, us)
        elif kind == "signals":
            # Nur an Fahrbahnen ausrichten, nicht an Fuss- oder Radwegen
            lane = roads.nearest(p, min_half_width=2.4) if roads is not None else None
            if lane is None or lane[0] > 15:
                continue
            _signals(L, m, lane, us)
        elif kind in ("stop_sign", "give_way"):
            if near is not None and near[0] < near[3][2] + 0.5:
                # Knoten liegt auf der Fahrbahn: Schild rechts an den Rand stellen
                d_, foot, dr, seg = near
                hw = seg[2] + 0.7
                x, y = foot[0] + dr[1] * hw, foot[1] - dr[0] * hw
                L = _Local(builder, x, y, roads.ground_z((x, y)), (-dr[1], dr[0]))  # v == -dr
            _sign(L, m, kind)
        elif kind == "stop_pole":
            _stop_pole(L, m)
        elif kind == "shelter":
            _shelter(L, m)
        elif kind == "bench":
            _bench(L, m, tags)
        elif kind == "bin":
            _bin(L, m)
        elif kind == "bike":
            _bike(L, m, tags)
        elif kind == "bollard":
            _bollard(L, m)
        elif kind == "hydrant_pillar":
            _hydrant(L, m)
        elif kind == "hydrant_cover":
            L.box(-0.15, 0.15, -0.1, 0.1, -0.02, 0.012, m("manhole"))
        elif kind == "cabinet":
            _cabinet(L, m, tags)
        elif kind == "manhole":
            L.disk(0, 0, 0.012, 0.32, m("manhole"))
        elif kind == "post_box":
            _post_box(L, m, us)
        elif kind == "subway":
            _subway(L, m)
        elif kind == "flagpole":
            _flagpole(L, m, tags, us)
        elif kind == "bike_rental":
            _bike_rental(L, m, tags)
        elif kind == "machine":
            _machine(L, m)
        elif kind == "recycling":
            _recycling(L, m, seed)
        elif kind == "column":
            _column(L, m)
        elif kind == "picnic":
            _picnic(L, m)
        elif kind == "fountain":
            _fountain(L, m)
        else:
            continue
        count += 1
    stats["furniture"] = stats.get("furniture", 0) + count
    return count
