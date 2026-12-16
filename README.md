# OSM Area Import for Blender

## Version 1.1.0 [UPDATE SOON]
Draw an area on an OpenStreetMap map and import it into Blender as a detailed
3D scene – at 1:1 scale (1 Blender unit = 1 metre).

![Preview](docs/vorschau.png)

![Close-up](docs/vorschau-nah.png)

## Installation

**Blender 4.2 and newer (extension):** download the ZIP from the
[Releases](https://github.com/Janiboy8e/osm-blender-addon/releases) page and
drag it into Blender, or use **Preferences → Add-ons → Install from Disk…**.
**Allow Online Access** must be enabled under **Preferences → System → Network**.

**Blender 3.6 – 4.1 (legacy add-on):**

1. Download `osm_area_import.zip`.
2. In Blender: **Edit → Preferences → Add-ons**.
3. Click **Install…** at the top right and select the ZIP file.
4. Enable **“OSM Area Import”** in the list.
5. Press **N** in the 3D Viewport; the **OSM** tab appears in the sidebar.

Tested with Blender 5.1, designed for Blender 3.6 and newer.

## Usage

### 1. Select an area

**Draw on Map** opens a local map in your browser:

- **Rectangle**: hold the left mouse button and drag.
- **Polygon**: click the corners, close with a double-click or “Finish polygon”.
- **Search**: enter a place or address – the map jumps there.
- **📍**: centre on your own location (the browser asks for permission).
- Switch between **Map** and **Satellite** at the bottom right.
- **Import into Blender** sends the area; the import starts automatically.

Alternatively, enter a BBox or an OSM link in the Blender panel and confirm
with **Apply BBox**, e.g.:

```
52.5190, 13.4060, 52.5210, 13.4100     (south, west, north, east)
https://www.openstreetmap.org/#map=17/52.5195/13.4075
```

### 2. Choose content

| Option | Content |
| --- | --- |
| Buildings | Walls, roofs, facade and roof colours |
| Facade Details | Windows with frames, muntins and sills, front doors with a step, shop windows with signs, plinths, string courses and eaves cornices |
| Roads & Paths | Road ribbons with matching width and material |
| Railways | Tracks as ribbons |
| Water | Lakes, rivers, canals |
| Land Use | Parks, meadows, residential areas, squares, car parks … |
| Trees | Crowns and trunks |
| Walls & Hedges | Fences, walls, hedges |
| Street Furniture | Street lamps, traffic lights, benches, waste bins, bollards, bike racks, fire hydrants, street cabinets, post boxes, bus stops and shelters, stop and give-way signs, manholes, advertising columns, picnic tables, containers |

### 3. Options

- **Estimate Roof Shapes**: derives a gabled roof from building type and
  footprint when `roof:shape` is missing.
- **Textures**: PBR surfaces for facades (plaster, brick, stone, wood), roofs
  (tiles, bitumen, metal), roads (asphalt, paving, gravel), grass, sand, water,
  bark and foliage. Photo textures in the add-on's `textures/` folder are used
  when present, procedural patterns otherwise.
- **Ground Plane**: grey base plate below the scene.
- **Replace Previous Import**: removes the “OSM Import” collection first.
- **Buildings as Separate Objects**: every building becomes its own object
  (slower, but good for further editing).

### 4. Import

**Import Area** downloads the data and builds the scene. Everything goes into
the **OSM Import** collection; objects are named e.g. “OSM Buildings”,
“OSM Roads”, “OSM Water Areas”, “OSM Trees”, “OSM Facade Details”,
“OSM Street Furniture”.

**Remove Import** deletes the whole collection again.

### 5. View textures and render

Textures are visible right away, with no setup:

- **Quick:** press **Z** in the 3D Viewport and choose **Material Preview**
  (sphere icon). All surfaces are shown textured.
- **One click:** under **View Textures** in the panel, click
  **Set Up Light & Camera**. The add-on places a sun, sky and camera around
  the import, switches the view to Material Preview and sets EEVEE to 64
  samples. The sky is physically based and matches the sun position; a light
  haze (“OSM Haze”) adds aerial perspective between high-rises.
- **Render an image:** click **Render Image (F12)**. The image is saved next
  to the .blend file as `OSM Preview.png` (or in the temp folder if the scene
  is not saved yet). Alternatively press F12 and save with **Alt+S** in the
  render window.
- **More quality:** for a final image switch the renderer to **Cycles**
  (Properties → Render → Engine) and use e.g. 128–512 samples.

## What is taken from OSM

- Building heights from `height`, `building:levels`, `min_height` and `roof:height`
- Roof shapes from `roof:shape` (flat, gabled, hipped, pyramidal, skillion,
  half-hipped, gambrel, mansard, dome, onion) incl. heuristics
- Building parts (`building:part`) for setbacks, towers and roof structures
- Facade and roof colours from `building:colour` / `roof:colour`
- Road widths from `width`, `lanes` or the road type
- Bridges and tunnels (`bridge`, `tunnel`, `layer`) as height offsets
- Land use, water, trees, barriers
- Entrances from `entrance` (main entrance wider); without a tagged entrance
  the street side gets a door
- Ground-floor shop windows when a `shop` or venue lies in the building or the
  building is `retail`/`commercial`
- Street furniture from OSM points, aligned to the nearest road and placed at
  carriageway or sidewalk height (`height`, `capacity`, `backrest`,
  `shelter`, `fire_hydrant:type`, `direction` are evaluated)
- Trees: conifers (`leaf_type`, `genus`) as stacked cones, deciduous trees
  with an irregular, multi-part crown
- High-rises: from about 24 m wall height and for `building:part`, windows are
  generated in the material (no polygons). Glass and metal facades
  (`building:material`) and untagged towers above 120 m become curtain walls
  with mullions, spandrel bands and slightly varying reflective panes;
  `building:colour` tints the glass. Brick, stone and plaster facades get
  punched windows with varying interiors.
- Flat roofs: parapet, rooftop equipment, an elevator housing on tall
  buildings; in New York also the typical wooden water tanks
- Regional style (automatic by location): in the USA standpipe hydrants, blue
  USPS mailboxes, tall street lamps, mast-arm traffic lights over the road,
  subway entrances (`railway=subway_entrance`) with railings and green lamps,
  bike-share stations, flagpoles
- Zebra crossings at marked crossings (`highway=crossing`)
- Textures on all surfaces (box UVs in metres, so nothing is distorted);
  facade and roof colours from OSM are combined with the pattern

Not included: terrain elevation (the scene is flat), balconies and bay windows
(rarely in OSM). Street furniture only appears where it is mapped in OSM. The
Berlin TV tower, for example, is shown as a cylinder with the correct height.

## Limits and notes

- Maximum area: **20 km²**. For very large regions, import several smaller
  areas instead.
- Data comes from the official OpenStreetMap API; for large areas also from
  public Overpass servers. If they are overloaded, simply try again or choose
  a smaller area.
- Map, search and data need an internet connection.
- The local map server only listens on `127.0.0.1`; Windows Firewall may ask
  for permission on first start (local network only).
- OSM is a community project: completeness and accuracy depend on the mapped
  data.

## Building the package

```
blender --command extension build --source-dir osm_area_import --output-filepath osm_area_import.zip
blender --command extension validate osm_area_import.zip
```

## Self-test

Runs offline and checks facades, doors, shop windows and street furniture:

```
blender -b --factory-startup --python tests/selftest.py
```

## License

Code: [GNU GPL v3 or later](LICENSE) (as required by Blender for add-ons).
Textures in `osm_area_import/textures/`: from [Poly Haven](https://polyhaven.com), CC0 (public domain).
The exact source asset and author of every texture are listed in
[`osm_area_import/textures/LICENSE.md`](osm_area_import/textures/LICENSE.md).

Map data: © OpenStreetMap contributors, available under the
[Open Database License (ODbL)](https://www.openstreetmap.org/copyright).
Satellite imagery: © Esri. Please include the attribution when publishing.
