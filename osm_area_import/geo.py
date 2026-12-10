"""Geometrie-, Farb- und Tag-Hilfsfunktionen fuer den OSM-Import.

Alle Koordinaten in diesem Modul sind entweder (lat, lon) in Grad oder
(x, y) in Metern im lokalen Projektionssystem.
"""

from __future__ import annotations

import math
import re
import zlib

M_PER_DEG_LAT = 110574.0
M_PER_DEG_LON = 111320.0

# ---------------------------------------------------------------------------
# Grundlegende Geometrie
# ---------------------------------------------------------------------------


def haversine_m(lat1, lon1, lat2, lon2):
    """Entfernung zweier WGS84-Punkte in Metern."""
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def bbox_of(points):
    """(south, west, north, east) fuer [(lat, lon), ...]."""
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    return min(lats), min(lons), max(lats), max(lons)


def bbox_center(points):
    s, w, n, e = bbox_of(points)
    return (s + n) / 2.0, (w + e) / 2.0


def bbox_size_m(points):
    s, w, n, e = bbox_of(points)
    lat0 = (s + n) / 2.0
    width = haversine_m(lat0, w, lat0, e)
    height = haversine_m(s, (w + e) / 2.0, n, (w + e) / 2.0)
    return width, height


def polygon_area_m2(points):
    """Flaecheninhalt eines Lat/Lon-Polygons in Quadratmetern."""
    if len(points) < 3:
        return 0.0
    lat0 = sum(p[0] for p in points) / len(points)
    kx = M_PER_DEG_LON * math.cos(math.radians(lat0))
    ky = M_PER_DEG_LAT
    xy = [(p[1] * kx, p[0] * ky) for p in points]
    return abs(signed_area_xy(xy))


def signed_area_xy(points):
    """Vorzeichenbehaftete Flaeche; positiv = gegen den Uhrzeigersinn."""
    n = len(points)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x1, y1 = points[i][0], points[i][1]
        x2, y2 = points[(i + 1) % n][0], points[(i + 1) % n][1]
        s += x1 * y2 - x2 * y1
    return s * 0.5


def clean_ring(points, eps=0.01):
    """Entfernt aufeinanderfolgende Duplikate und die schliessende Wiederholung."""
    if not points:
        return []
    out = [points[0]]
    for p in points[1:]:
        if abs(p[0] - out[-1][0]) > 1e-12 or abs(p[1] - out[-1][1]) > 1e-12:
            if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > eps:
                out.append(p)
    if len(out) > 2:
        if math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= eps:
            out.pop()
    return out


def ensure_ccw(points):
    return list(reversed(points)) if signed_area_xy(points) < 0 else list(points)


def ensure_cw(points):
    return list(reversed(points)) if signed_area_xy(points) > 0 else list(points)


def point_in_polygon(x, y, ring):
    """Ray-Casting (Rand zaehlt als innen)."""
    inside = False
    n = len(ring)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def point_in_any_ring(x, y, rings):
    return any(point_in_polygon(x, y, r) for r in rings)


def ring_centroid(ring):
    a = signed_area_xy(ring)
    if abs(a) < 1e-12:
        n = max(1, len(ring))
        return sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n
    cx = cy = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        cross = x1 * y2 - x2 * y1
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    return cx / (6 * a), cy / (6 * a)


# ---------------------------------------------------------------------------
# Tag-Parser
# ---------------------------------------------------------------------------

_LENGTH_RE = re.compile(r"(-?\d+(?:[.,]\d+)?)")


def parse_length(value, default=None):
    """Parst OSM-Laengen wie '12', '12 m', '40 ft' oder 12'6\" in Meter."""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        try:
            return float(value)
        except Exception:
            return default
    s = str(value).strip().lower().replace(",", ".")
    if not s:
        return default

    # Fuss/Zoll, z. B. 12'6"
    m = re.match(r"^(\d+(?:\.\d+)?)\s*'\s*(\d+(?:\.\d+)?)?\s*\"?$", s)
    if m:
        return float(m.group(1)) * 0.3048 + float(m.group(2) or 0) * 0.0254

    m = re.match(r"^(-?\d+(?:\.\d+)?)\s*(ft|feet|foot|')$", s)
    if m:
        return float(m.group(1)) * 0.3048

    m = re.match(r"^(-?\d+(?:\.\d+)?)\s*(m|meter|metres?|meters?)?$", s)
    if m:
        return float(m.group(1))

    # Notfalls die erste Zahl im Text nehmen (z. B. "12 m - 15 m").
    m = _LENGTH_RE.search(s)
    if m:
        try:
            return float(m.group(1))
        except Exception:
            return default
    return default


_NAMED_COLORS = {
    "white": "#f4f4f0",
    "black": "#151515",
    "gray": "#8b8b8b",
    "grey": "#8b8b8b",
    "lightgray": "#c9c9c9",
    "lightgrey": "#c9c9c9",
    "darkgray": "#4c4c4c",
    "darkgrey": "#4c4c4c",
    "silver": "#b9bcc0",
    "red": "#a52a2a",
    "darkred": "#7b1f1f",
    "brown": "#7b5235",
    "beige": "#d9cbb3",
    "cream": "#efe6d2",
    "yellow": "#d8c05a",
    "orange": "#c47a3a",
    "green": "#5f7a4a",
    "darkgreen": "#3f5a35",
    "blue": "#4a6a8a",
    "lightblue": "#a7c0d0",
    "pink": "#c99c9c",
    "maroon": "#6d2a2a",
    "tan": "#c7b28d",
    "sand": "#d9c79c",
    "teal": "#3f6b6b",
}


def _srgb_to_linear(c):
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def srgb_tuple(r, g, b, alpha=1.0):
    """Wandelt 0..1-sRGB in lineare Blender-Farbwerte."""
    return (
        _srgb_to_linear(max(0.0, min(1.0, r))),
        _srgb_to_linear(max(0.0, min(1.0, g))),
        _srgb_to_linear(max(0.0, min(1.0, b))),
        alpha,
    )


def hex_to_rgba(value, alpha=1.0):
    if not value:
        return None
    s = str(value).strip().lower()
    if s.startswith("0x"):
        s = "#" + s[2:]
    try:
        if re.fullmatch(r"#[0-9a-f]{6}", s):
            r = int(s[1:3], 16) / 255.0
            g = int(s[3:5], 16) / 255.0
            b = int(s[5:7], 16) / 255.0
            return srgb_tuple(r, g, b, alpha)
        if re.fullmatch(r"#[0-9a-f]{3}", s):
            r = int(s[1] * 2, 16) / 255.0
            g = int(s[2] * 2, 16) / 255.0
            b = int(s[3] * 2, 16) / 255.0
            return srgb_tuple(r, g, b, alpha)
    except Exception:
        return None
    return None


def parse_color(value, alpha=1.0):
    """Parst '#rrggbb', 'rgb(...)' und gaengige Farbnamen. Linear RGBA."""
    if not value:
        return None
    s = str(value).strip().lower()
    m = re.match(r"rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)", s)
    if m:
        r, g, b = (float(m.group(i)) / 255.0 for i in range(1, 4))
        return srgb_tuple(r, g, b, alpha)
    c = hex_to_rgba(s, alpha)
    if c:
        return c
    key = s.replace(" ", "").replace("_", "")
    named = _NAMED_COLORS.get(key)
    if named:
        return hex_to_rgba(named, alpha)
    return None


def stable_hash(*parts):
    """Stabiler, plattformunabhaengiger Hash."""
    text = "|".join(str(p) for p in parts)
    return int(zlib.crc32(text.encode("utf-8")) & 0xFFFFFFFF)


def fmt_m(value, digits=0):
    return ("{:." + str(digits) + "f}").format(value)


def format_area_info(points):
    """Deutscher Info-Text fuer die Seitenleiste."""
    if len(points) < 3:
        return "Noch kein Bereich gewaehlt"
    w, h = bbox_size_m(points)
    area = polygon_area_m2(points)
    if area >= 1_000_000:
        a = "{:.2f} km²".format(area / 1_000_000).replace(".", ",")
    else:
        a = "{:.0f} m²".format(area)
    return "{:.1f} × {:.1f} m · {}".format(w, h, a).replace(".", ",")


# ---------------------------------------------------------------------------
# BBox / OSM-Link parsen
# ---------------------------------------------------------------------------

_NUM = r"(-?\d+(?:[.,]\d+)?)"


def parse_bbox(text):
    """Akzeptiert 'S,W,N,E', OSM-Export-URLs und #map=z/lat/lon.

    Rueckgabe: (south, west, north, east) oder None.
    """
    if not text:
        return None
    s = str(text).strip()
    if not s:
        return None

    # OSM-URL mit bbox=left,bottom,right,top (lon/lat)
    m = re.search(r"bbox=([^&]+)", s)
    if m:
        try:
            parts = [float(v) for v in m.group(1).split(",")]
            if len(parts) == 4:
                west, south, east, north = parts
                return _norm_bbox(south, west, north, east)
        except Exception:
            pass

    # OSM-URL #map=zoom/lat/lon
    m = re.search(r"#map=([\d.]+)/([-\d.]+)/([-\d.]+)", s)
    if m:
        try:
            zoom = float(m.group(1))
            lat = float(m.group(2))
            lon = float(m.group(3))
            return _bbox_from_view(zoom, lat, lon)
        except Exception:
            pass

    # Reine Zahlen, auch mit Semikolon oder Leerzeichen getrennt
    nums = re.findall(r"-?\d+(?:[.,]\d+)?", s)
    if len(nums) == 4:
        try:
            vals = [float(v.replace(",", ".")) for v in nums]
            south, west, north, east = vals
            if south > north:
                south, north = north, south
            if west > east:
                west, east = east, west
            return _norm_bbox(south, west, north, east)
        except Exception:
            return None

    return None


def _norm_bbox(south, west, north, east):
    south, north = min(south, north), max(south, north)
    west, east = min(west, east), max(west, east)
    if not (-90 <= south <= 90 and -90 <= north <= 90):
        return None
    if not (-180 <= west <= 180 and -180 <= east <= 180):
        return None
    if north - south < 1e-7 or east - west < 1e-7:
        return None
    return south, west, north, east


def _bbox_from_view(zoom, lat, lon, pixel_w=1000, pixel_h=700):
    """Naeherungsweise BBox des Kartenausschnitts um lat/lon."""
    deg_per_px = 360.0 / (256.0 * (2.0 ** max(0.0, min(22.0, zoom))))
    dlon = deg_per_px * pixel_w / 2.0
    dlat = deg_per_px * pixel_h / 2.0 * math.cos(math.radians(lat))
    return _norm_bbox(lat - dlat, lon - dlon, lat + dlat, lon + dlon)


def bbox_to_polygon(bbox):
    south, west, north, east = bbox
    return [(south, west), (south, east), (north, east), (north, west)]
