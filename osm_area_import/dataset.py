"""Aufbereitung der Overpass-Daten fuer den Geometrie-Bau."""

from __future__ import annotations

from .geo import (
    bbox_center,
    bbox_of,
    clean_ring,
    ensure_ccw,
    ensure_cw,
    point_in_polygon,
    signed_area_xy,
)
from .projection import Projection

AREA_LANDUSE = {
    "forest",
    "grass",
    "meadow",
    "farmland",
    "farmyard",
    "orchard",
    "vineyard",
    "residential",
    "industrial",
    "commercial",
    "retail",
    "cemetery",
    "quarry",
    "allotments",
    "recreation_ground",
    "village_green",
    "brownfield",
    "construction",
    "railway",
    "greenfield",
    "landfill",
    "plant_nursery",
}

AREA_NATURAL = {
    "wood",
    "scrub",
    "heath",
    "grassland",
    "sand",
    "beach",
    "wetland",
    "bare_rock",
    "glacier",
    "shingle",
    "mud",
}

AREA_LEISURE = {
    "park",
    "garden",
    "pitch",
    "playground",
    "golf_course",
    "common",
    "nature_reserve",
    "sports_centre",
    "track",
    "dog_park",
    "fitness_station",
}

WATER_NATURAL = {"water", "bay", "strait"}
WATER_WATERWAY = {"riverbank", "dock", "boatyard"}
WATER_LANDUSE = {"reservoir", "basin"}

BARRIER_TYPES = {"wall", "fence", "hedge", "retaining_wall", "city_wall", "guard_rail"}

ROAD_SKIP = {"bus_stop", "elevator", "platform", "crossing", "traffic_signals"}

RAIL_SKIP = {"abandoned", "razed", "dismantled", "proposed", "construction"}


class Dataset:
    def __init__(self, nodes, node_tags, ways, relations, lon0, lat0):
        self.nodes = nodes
        self.node_tags = node_tags
        self.ways = ways
        self.relations = relations
        self.proj = Projection(lon0, lat0)
        self._xy = {}

    @classmethod
    def from_payload(cls, payload, points):
        from .overpass import parse_payload

        nodes, node_tags, ways, relations = parse_payload(payload)
        lat0, lon0 = bbox_center(points)
        return cls(nodes, node_tags, ways, relations, lon0, lat0)

    # -- Geometrie ---------------------------------------------------------

    def xy(self, node_id):
        cached = self._xy.get(node_id)
        if cached is not None:
            return cached
        lat, lon = self.nodes[node_id]
        p = self.proj.xy(lat, lon)
        self._xy[node_id] = p
        return p

    def way_xy(self, way_id):
        way = self.ways.get(way_id)
        if not way:
            return []
        pts = []
        for nid in way["nodes"]:
            if nid in self.nodes:
                pts.append(self.xy(nid))
        return clean_ring(pts, eps=0.02)

    def _ring_xy(self, node_ids, close=True):
        pts = []
        for nid in node_ids:
            if nid in self.nodes:
                pts.append(self.xy(nid))
        pts = clean_ring(pts, eps=0.02)
        if len(pts) < 3:
            return []
        if close:
            first = pts[0]
            last = pts[-1]
            if abs(first[0] - last[0]) > 0.02 or abs(first[1] - last[1]) > 0.02:
                pts.append(first)
            pts = clean_ring(pts, eps=0.02)
        return pts

    def _assemble_rings(self, way_ids):
        """Setzt einzelne Ways zu geschlossenen Ringen (Node-IDs) zusammen."""
        segments = []
        for wid in way_ids:
            way = self.ways.get(wid)
            if not way:
                continue
            ids = [n for n in way["nodes"] if n in self.nodes]
            if len(ids) < 2:
                continue
            cleaned = [ids[0]]
            for nid in ids[1:]:
                if nid != cleaned[-1]:
                    cleaned.append(nid)
            if len(cleaned) >= 2:
                segments.append(cleaned)

        rings = []
        while segments:
            ring = segments.pop(0)
            while ring[0] != ring[-1]:
                found = False
                for i, seg in enumerate(segments):
                    if seg[0] == ring[-1]:
                        ring.extend(seg[1:])
                        segments.pop(i)
                        found = True
                        break
                    if seg[-1] == ring[-1]:
                        ring.extend(reversed(seg[:-1]))
                        segments.pop(i)
                        found = True
                        break
                if not found:
                    break
            if len(ring) >= 4 and ring[0] == ring[-1]:
                ring = ring[:-1]
                if len(ring) >= 3:
                    rings.append(ring)
        return rings

    def _relation_polygons(self, rel):
        outer_ids = []
        inner_ids = []
        for member in rel.get("members", []):
            if member.get("type") != "way":
                continue
            role = member.get("role") or "outer"
            ref = member.get("ref")
            if ref is None:
                continue
            if role == "inner":
                inner_ids.append(ref)
            else:
                outer_ids.append(ref)

        outer_rings = []
        for ids in self._assemble_rings(outer_ids):
            ring = ensure_ccw(self._ring_xy(ids, close=True))
            if len(ring) >= 3:
                outer_rings.append(ring)
        inner_rings = []
        for ids in self._assemble_rings(inner_ids):
            ring = ensure_cw(self._ring_xy(ids, close=True))
            if len(ring) >= 3:
                inner_rings.append(ring)

        # Manchmal fehlen Rollen oder sind falsch: verschachtelte Aussenringe
        # werden zu Loechern.
        if len(outer_rings) > 1:
            moved = []
            keep = []
            for i, ring in enumerate(outer_rings):
                is_hole = False
                for j, other in enumerate(outer_rings):
                    if i == j:
                        continue
                    if point_in_polygon(ring[0][0], ring[0][1], other):
                        is_hole = True
                        break
                if is_hole:
                    moved.append(ring)
                else:
                    keep.append(ring)
            outer_rings = keep
            inner_rings.extend([ensure_cw(r) for r in moved])

        result = []
        for outer in outer_rings:
            holes = []
            for hole in inner_rings:
                if point_in_polygon(hole[0][0], hole[0][1], outer):
                    holes.append(hole)
            result.append((outer, holes))
        return result

    # -- Feature-Iteratoren ------------------------------------------------

    def _relation_is_polygon(self, rel):
        typ = (rel.get("tags") or {}).get("type")
        return typ in ("multipolygon", "boundary")

    def iter_buildings(self):
        for wid, way in self.ways.items():
            tags = way.get("tags") or {}
            value = tags.get("building") or tags.get("building:part")
            if not value or value == "no":
                continue
            ids = way.get("nodes") or []
            if len(ids) < 3:
                continue
            ring = self._ring_xy(ids, close=True)
            if len(ring) >= 3:
                yield tags, ensure_ccw(ring), [], wid

        for rel in self.relations:
            tags = rel.get("tags") or {}
            if not (tags.get("building") or tags.get("building:part")):
                continue
            if tags.get("building") == "no":
                continue
            if not self._relation_is_polygon(rel):
                continue
            for outer, holes in self._relation_polygons(rel):
                yield tags, outer, [ensure_cw(h) for h in holes], rel.get("id")

    def iter_polygons(self, predicate):
        for wid, way in self.ways.items():
            tags = way.get("tags") or {}
            if not predicate(tags):
                continue
            if tags.get("area") == "no":
                continue
            ids = way.get("nodes") or []
            if len(ids) < 3:
                continue
            ring = self._ring_xy(ids, close=True)
            if len(ring) >= 3:
                yield tags, ensure_ccw(ring), [], wid

        for rel in self.relations:
            tags = rel.get("tags") or {}
            if not predicate(tags):
                continue
            if not self._relation_is_polygon(rel):
                continue
            for outer, holes in self._relation_polygons(rel):
                yield tags, outer, [ensure_cw(h) for h in holes], rel.get("id")

    def iter_area_polygons(self):
        def predicate(tags):
            if tags.get("building") or tags.get("building:part"):
                return False
            if tags.get("natural") in WATER_NATURAL:
                return False
            if tags.get("waterway") in WATER_WATERWAY:
                return False
            if tags.get("landuse") in WATER_LANDUSE:
                return False
            if tags.get("landuse") in AREA_LANDUSE:
                return True
            if tags.get("natural") in AREA_NATURAL:
                return True
            if tags.get("leisure") in AREA_LEISURE:
                return True
            if tags.get("amenity") == "parking":
                return True
            if tags.get("railway") == "platform":
                return True
            if tags.get("highway") == "pedestrian" and tags.get("area") == "yes":
                return True
            return False

        return self.iter_polygons(predicate)

    def iter_water_areas(self):
        def predicate(tags):
            if tags.get("natural") in WATER_NATURAL:
                return True
            if tags.get("waterway") in WATER_WATERWAY:
                return True
            if tags.get("landuse") in WATER_LANDUSE:
                return True
            if tags.get("leisure") == "swimming_pool":
                return True
            return False

        return self.iter_polygons(predicate)

    def iter_roads(self):
        for wid, way in self.ways.items():
            tags = way.get("tags") or {}
            hw = tags.get("highway")
            if not hw or hw in ROAD_SKIP:
                continue
            if tags.get("area") == "yes":
                continue
            ids = way.get("nodes") or []
            if len(ids) < 2:
                continue
            pts = []
            for nid in ids:
                if nid in self.nodes:
                    pts.append(self.xy(nid))
            pts = clean_ring(pts, eps=0.05)
            if len(pts) < 2:
                continue
            closed = bool(ids[0] == ids[-1] and len(pts) >= 3)
            yield tags, pts, closed, wid

    def iter_railways(self):
        for wid, way in self.ways.items():
            tags = way.get("tags") or {}
            rw = tags.get("railway")
            if not rw or rw in RAIL_SKIP:
                continue
            if rw in ("platform", "station", "halt", "tram_stop"):
                continue
            ids = way.get("nodes") or []
            if len(ids) < 2:
                continue
            pts = []
            for nid in ids:
                if nid in self.nodes:
                    pts.append(self.xy(nid))
            pts = clean_ring(pts, eps=0.05)
            if len(pts) < 2:
                continue
            closed = bool(ids[0] == ids[-1] and len(pts) >= 3)
            yield tags, pts, closed, wid

    def iter_waterways(self):
        for wid, way in self.ways.items():
            tags = way.get("tags") or {}
            ww = tags.get("waterway")
            if not ww:
                continue
            if ww in WATER_WATERWAY or ww in ("weir", "dam", "lock_gate", "waterfall"):
                continue
            ids = way.get("nodes") or []
            if len(ids) < 2:
                continue
            pts = []
            for nid in ids:
                if nid in self.nodes:
                    pts.append(self.xy(nid))
            pts = clean_ring(pts, eps=0.05)
            if len(pts) >= 2:
                yield tags, pts, False, wid

    def iter_barriers(self):
        for wid, way in self.ways.items():
            tags = way.get("tags") or {}
            if tags.get("barrier") not in BARRIER_TYPES:
                continue
            ids = way.get("nodes") or []
            if len(ids) < 2:
                continue
            pts = []
            for nid in ids:
                if nid in self.nodes:
                    pts.append(self.xy(nid))
            pts = clean_ring(pts, eps=0.05)
            if len(pts) >= 2:
                yield tags, pts, wid

    def iter_trees(self):
        for nid, tags in self.node_tags.items():
            if tags.get("natural") != "tree":
                continue
            if nid not in self.nodes:
                continue
            yield tags, self.xy(nid), nid


def dataset_bbox(points):
    return bbox_of(points)


def _area_of_ring(ring):
    return abs(signed_area_xy(ring))
