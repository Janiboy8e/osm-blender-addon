"""Overpass API requests for the OSM import."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

# Several public instances; the next one is tried when one is overloaded.
ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

USER_AGENT = "BlenderOSMImport/1.0 (Blender Add-on; area import)"

TIMEOUT = 120
OSM_API_URL = "https://api.openstreetmap.org/api/0.6/map"
OSM_API_MAX_BBOX_DEG2 = 0.25
# Up to this area the official OSM API is usually much faster and
# more reliable than a public Overpass server.
OSM_API_PREFERRED_M2 = 2_500_000.0


def _poly_string(points, max_points=240):
    pts = _simplify_points(points, max_points)
    if len(pts) < 3:
        return None
    return " ".join("{:.6f} {:.6f}".format(p[0], p[1]) for p in pts)


def _simplify_points(points, max_points):
    pts = list(points)
    if len(pts) <= max_points:
        return pts
    # thin out evenly, keep the start point
    step = len(pts) / float(max_points)
    out = [pts[int(i * step)] for i in range(max_points)]
    return out


def _area_filter(points, bbox):
    poly = _poly_string(points) if points else None
    if poly:
        return '(poly:"{}")'.format(poly)
    south, west, north, east = bbox
    return "({:.6f},{:.6f},{:.6f},{:.6f})".format(south, west, north, east)


def build_query(points, bbox=None):
    """Builds the Overpass QL query for all required object groups."""
    if bbox is None:
        from .geo import bbox_of

        bbox = bbox_of(points)
    f = _area_filter(points, bbox)

    # Note: out body + recursion also returns the geometry of
    # multipolygon members (out skel).
    parts = [
        '[out:json][timeout:180][maxsize:1073741824];',
        "(",
        '  way["building"]{};'.format(f),
        '  way["building:part"]{};'.format(f),
        '  relation["building"]{};'.format(f),
        '  way["highway"]{};'.format(f),
        '  way["railway"]{};'.format(f),
        '  way["waterway"]{};'.format(f),
        '  way["natural"]{};'.format(f),
        '  relation["natural"]{};'.format(f),
        '  way["landuse"]{};'.format(f),
        '  relation["landuse"]{};'.format(f),
        '  way["leisure"]{};'.format(f),
        '  relation["leisure"]{};'.format(f),
        '  way["amenity"="parking"]{};'.format(f),
        '  relation["amenity"="parking"]{};'.format(f),
        '  way["barrier"]{};'.format(f),
        '  way["railway"="platform"]{};'.format(f),
        '  node["natural"="tree"]{};'.format(f),
        '  node["highway"~"^(street_lamp|traffic_signals|stop|give_way|bus_stop)$"]{};'.format(f),
        '  node["crossing"="traffic_signals"]{};'.format(f),
        '  node["amenity"~"^(bench|waste_basket|bicycle_parking|post_box|vending_machine|'
        'parcel_locker|atm|recycling|drinking_water)$"]{};'.format(f),
        '  node["barrier"="bollard"]{};'.format(f),
        '  node["emergency"="fire_hydrant"]{};'.format(f),
        '  node["man_made"~"^(street_cabinet|manhole)$"]{};'.format(f),
        '  node["advertising"="column"]{};'.format(f),
        '  node["leisure"~"^(picnic_table|bench)$"]{};'.format(f),
        '  node["railway"="tram_stop"]{};'.format(f),
        '  node["entrance"]{};'.format(f),
        '  node["shop"]{};'.format(f),
        '  node["amenity"~"^(restaurant|cafe|fast_food|bar|pub|bank|pharmacy|ice_cream|'
        'biergarten|post_office|cinema)$"]{};'.format(f),
        ");",
        "out body;",
        ">;",
        "out skel qt;",
    ]
    return "\n".join(parts)


def fetch(query, timeout=TIMEOUT, progress=None):
    """Runs the query and returns the parsed JSON.

    On errors the next Overpass instance is tried.
    """
    errors = []
    for idx, endpoint in enumerate(ENDPOINTS):
        if progress:
            progress("Loading OSM data ({}/{}) ...".format(idx + 1, len(ENDPOINTS)))
        try:
            req = urllib.request.Request(
                endpoint,
                data=urllib.parse.urlencode({"data": query}).encode("utf-8"),
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:
                snippet = _plain_error(raw.decode("utf-8", "replace"))
                raise RuntimeError("Overpass error: " + (snippet or "invalid response"))
            if not isinstance(payload, dict) or "elements" not in payload:
                raise RuntimeError("Overpass response contains no elements.")
            remark = payload.get("remark")
            if remark and "runtime error" in str(remark).lower():
                raise RuntimeError("Overpass: " + str(remark))
            return payload
        except Exception as exc:  # noqa: BLE001
            errors.append("{}: {}".format(endpoint, _short_error(exc)))
            continue
    raise RuntimeError(
        "Overpass API unreachable. Please try again later.\n"
        + "\n".join(errors)
    )


def parse_payload(payload):
    """Converts the Overpass response into plain Python structures."""
    nodes = {}
    node_tags = {}
    ways = {}
    relations = {}

    for el in payload.get("elements", []):
        typ = el.get("type")
        eid = el.get("id")
        if typ == "node":
            if "lat" in el and "lon" in el and eid is not None:
                nodes[eid] = (float(el["lat"]), float(el["lon"]))
                tags = el.get("tags")
                if tags:
                    node_tags[eid] = tags
        elif typ == "way":
            if eid is None:
                continue
            prev = ways.get(eid)
            nds = el.get("nodes")
            tags = el.get("tags")
            if prev is None:
                ways[eid] = {"nodes": list(nds or []), "tags": dict(tags or {})}
            else:
                if nds:
                    prev["nodes"] = list(nds)
                if tags:
                    prev["tags"].update(tags)
        elif typ == "relation":
            if eid is None:
                continue
            prev = relations.get(eid)
            members = el.get("members")
            tags = el.get("tags")
            if prev is None:
                relations[eid] = {
                    "id": eid,
                    "members": list(members or []),
                    "tags": dict(tags or {}),
                }
            else:
                if members:
                    prev["members"] = list(members)
                if tags:
                    prev["tags"].update(tags)

    return nodes, node_tags, ways, list(relations.values())


def fetch_osm_api(bbox, timeout=TIMEOUT):
    """Downloads all objects in a BBox from the official OSM API."""
    south, west, north, east = bbox
    url = "{}?bbox={:.7f},{:.7f},{:.7f},{:.7f}".format(
        OSM_API_URL, west, south, east, north
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/xml"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        body = b""
        try:
            body = exc.read()
        except Exception:
            pass
        text = _plain_error(body.decode("utf-8", "replace"))
        if exc.code == 400:
            detail = text or "Area too large or too many objects."
            raise RuntimeError("OSM API: " + detail)
        raise RuntimeError("OSM API: HTTP {} {}".format(exc.code, text[:160]))
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("OSM API unreachable: " + _short_error(exc))

    if not raw.lstrip().startswith(b"<"):
        raise RuntimeError("OSM API returned an unexpected response.")
    try:
        return parse_osm_xml(raw)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("Could not read OSM API XML: " + str(exc))


def parse_osm_xml(raw):
    """Converts OSM API XML into the same payload format as Overpass."""
    root = ET.fromstring(raw)
    elements = []
    for child in root:
        tag = child.tag
        if tag == "node":
            try:
                el = {
                    "type": "node",
                    "id": int(child.get("id")),
                    "lat": float(child.get("lat")),
                    "lon": float(child.get("lon")),
                }
            except Exception:
                continue
            tags = {}
            for t in child.findall("tag"):
                key, value = t.get("k"), t.get("v")
                if key is not None and value is not None:
                    tags[key] = value
            if tags:
                el["tags"] = tags
            elements.append(el)
        elif tag == "way":
            try:
                el = {
                    "type": "way",
                    "id": int(child.get("id")),
                    "nodes": [int(n.get("ref")) for n in child.findall("nd") if n.get("ref")],
                }
            except Exception:
                continue
            tags = {}
            for t in child.findall("tag"):
                key, value = t.get("k"), t.get("v")
                if key is not None and value is not None:
                    tags[key] = value
            if tags:
                el["tags"] = tags
            elements.append(el)
        elif tag == "relation":
            try:
                members = []
                for m in child.findall("member"):
                    ref = m.get("ref")
                    if ref is None:
                        continue
                    members.append(
                        {
                            "type": m.get("type") or "",
                            "ref": int(ref),
                            "role": m.get("role") or "",
                        }
                    )
                el = {
                    "type": "relation",
                    "id": int(child.get("id")),
                    "members": members,
                }
            except Exception:
                continue
            tags = {}
            for t in child.findall("tag"):
                key, value = t.get("k"), t.get("v")
                if key is not None and value is not None:
                    tags[key] = value
            if tags:
                el["tags"] = tags
            elements.append(el)
    return {"elements": elements}


def fetch_area(points, bbox, progress=None):
    """Downloads the data for an area - preferably via the OSM API.

    The OSM API is fast and stable for normal extents, but has no polygon
    filter and an object limit. For larger areas Overpass is therefore
    tried first, with the OSM API as a fallback.
    """
    from .geo import polygon_area_m2

    area = polygon_area_m2(points)
    south, west, north, east = bbox
    bbox_deg2 = max(0.0, (north - south) * (east - west))
    api_allowed = bbox_deg2 <= OSM_API_MAX_BBOX_DEG2

    if api_allowed and area <= OSM_API_PREFERRED_M2:
        order = ["api", "overpass"]
    else:
        order = ["overpass", "api"]

    errors = []
    for source in order:
        if source == "api":
            if not api_allowed:
                errors.append("OSM API: BBox too large (max. 0.25 deg²).")
                continue
            if progress:
                progress("Loading OSM data (OpenStreetMap API) ...")
            try:
                return fetch_osm_api(bbox)
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))
                continue

        if progress:
            progress("Loading OSM data (Overpass) ...")
        try:
            query = build_query(points, bbox)
            return fetch(query, progress=progress)
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))
            continue

    raise RuntimeError(
        "Could not load OSM data. Please try again later "
        "or choose a smaller area.\n" + "\n".join(errors[-4:])
    )


def _plain_error(text, limit=220):
    if not text:
        return ""
    text = re.sub(r"<script.*?</script>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = " ".join(text.split())
    return text[:limit]


def _short_error(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return "HTTP {}".format(exc.code)
    if isinstance(exc, urllib.error.URLError):
        return "Network error: {}".format(exc.reason)
    text = str(exc).strip().replace("\n", " ")
    return text[:160] if text else exc.__class__.__name__
