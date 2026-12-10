"""Selbsttest ohne Internet: blender -b --factory-startup --python tests/selftest.py"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osm_area_import import builder, furniture, mapserver  # noqa: E402
from osm_area_import.dataset import Dataset  # noqa: E402

LAT0, LON0 = 52.5, 13.4
DLAT, DLON = 1.0 / 111320.0, 1.0 / 67800.0  # ca. 1 m bei 52,5 Grad


def ll(x, y):
    return (LAT0 + y * DLAT, LON0 + x * DLON)


# Hilfsfunktionen
# Karte ueber die Weltkopie hinaus verschoben: New York kommt als 286 statt -74 Grad
assert abs(mapserver._clean_points([[40.75, 286.02], [40.75, 286.03], [40.76, 286.03]])[0][1] + 73.98) < 1e-9
assert builder._free_intervals(0, 10, [(2, 3), (5, 6)]) == [(0, 2), (3, 5), (6, 10)]
assert builder._free_intervals(0, 10, [(-1, 11)]) == []
assert builder._sidewalk_width({"highway": "residential"}, 6.0, False) == 2.6
assert builder._sidewalk_width({"highway": "footway"}, 2.0, False) == 0.0

assert furniture.region_of(40.75, -73.98) == "nyc"
assert furniture.region_of(52.5, 13.4) == "eu"
assert builder.wall_u_length(7.4) == 6.0 and builder.wall_u_length(0.5) == 3.0

idx = furniture.RoadIndex()
idx.add([(-50, 0), (50, 0)], 3.0, 0.06, 2.6)
assert abs(idx.ground_z((0, 1)) - 0.06) < 1e-6          # Fahrbahn
assert abs(idx.ground_z((0, 4.5)) - 0.208) < 1e-6        # Gehweg
assert idx.ground_z((0, 20)) == 0.0                      # abseits

# Kleine Szene: Gebaeude mit Eingang und Laden, Strasse, Moebel
nodes, tags = {}, {}
corners = [(-10, 8), (10, 8), (10, 20), (-10, 20)]
for i, c in enumerate(corners, 1):
    nodes[i] = ll(*c)
nodes[10], nodes[11] = ll(-40, 0), ll(40, 0)
points = {20: ((0, 8), {"entrance": "main"}), 21: ((2, 14), {"shop": "bakery"}),
          30: ((-6, 4.5), {"highway": "street_lamp"}), 31: ((4, 5), {"amenity": "bench"}),
          32: ((15, 0), {"highway": "traffic_signals"}), 33: ((-15, 5), {"amenity": "bicycle_parking"}),
          34: ((20, 5), {"barrier": "bollard"}), 35: ((0, 30), {"natural": "tree", "leaf_type": "needleleaved"}),
          36: ((-25, 0), {"highway": "crossing", "crossing": "marked"})}
for i, c in enumerate([(30, 10), (45, 10), (45, 25), (30, 25)], 40):
    nodes[i] = ll(*c)
for nid, (xy, t) in points.items():
    nodes[nid], tags[nid] = ll(*xy), t
ways = {
    100: {"nodes": [1, 20, 2, 3, 4, 1], "tags": {"building": "yes", "building:levels": "4", "roof:shape": "flat"}},
    101: {"nodes": [10, 11], "tags": {"highway": "residential"}},
    102: {"nodes": [40, 41, 42, 43, 40], "tags": {"building": "office", "height": "150", "building:material": "glass"}},
}
ds = Dataset(nodes, tags, ways, [], LON0, LAT0)

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj)
col = bpy.data.collections.new("OSM Import")
bpy.context.scene.collection.children.link(col)
opts = dict(buildings=True, windows=True, roads=True, trees=True, furniture=True, ground=False,
            areas=False, water=False, railways=False, barriers=False, textures=False)
stats = builder.build(ds, opts, col, None)

names = {o.name for o in col.objects}
assert {"OSM Gebaeude", "OSM Fassadendetails", "OSM Stadtmoebel", "OSM Baeume"} <= names, names
assert stats["furniture"] == 6, stats       # Laterne, Bank, Ampel, Fahrradstaender, Poller, Zebrastreifen
assert stats["windows"] > 20, stats         # inkl. Schaufenster im Erdgeschoss
mats = {m.name for o in col.objects for m in o.data.materials}
assert any(m.startswith("OSM Tuer") for m in mats), mats
assert "OSM Schaufenster" in mats, mats
assert any(m.startswith("OSM Vorhangfassade") for m in mats), mats   # Glasturm: Fenster im Shader
assert "OSM Fensterraster" in bpy.data.materials[next(m for m in mats if m.startswith("OSM Vorhangfassade"))].node_tree.nodes
assert "OSM Fensterbank" in mats   # Bruestung auf dem Flachdach
print("SELFTEST OK", stats)
