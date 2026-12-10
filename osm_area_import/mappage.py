"""HTML/Karte fuer das Einzeichnen des Import-Bereichs (Leaflet)."""

from __future__ import annotations

import json


def build_page(lat, lon, zoom):
    lat = float(lat)
    lon = float(lon)
    zoom = int(zoom)
    # Werte sicher in JS einsetzen
    lat_js = json.dumps(round(lat, 6))
    lon_js = json.dumps(round(lon, 6))
    zoom_js = json.dumps(zoom)

    template = r"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OSM-Bereich für Blender</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css">
<style>
  :root {
    --accent: #ff8a2a;
    --accent-dark: #e87312;
    --panel: rgba(20, 23, 29, 0.94);
    --panel-soft: rgba(255, 255, 255, 0.07);
    --text: #f2f3f5;
    --muted: #a8adb7;
    --ok: #6ee7a0;
    --err: #ff7b72;
  }
  * { box-sizing: border-box; }
  html, body { height: 100%; margin: 0; }
  body { font-family: "Segoe UI", system-ui, -apple-system, sans-serif; background: #1a1d23; }
  #map { position: absolute; inset: 0; background: #1a1d23; }

  #ui {
    position: absolute;
    top: 14px; left: 14px;
    width: 336px;
    max-height: calc(100% - 28px);
    overflow-y: auto;
    z-index: 1000;
    background: var(--panel);
    color: var(--text);
    border: 1px solid rgba(255,255,255,0.09);
    border-radius: 14px;
    padding: 16px;
    box-shadow: 0 18px 50px rgba(0,0,0,0.45);
    backdrop-filter: blur(10px);
  }
  .title { font-size: 18px; font-weight: 650; letter-spacing: 0.2px; }
  .sub { color: var(--muted); font-size: 12px; margin-top: 3px; line-height: 1.35; }
  .modes { display: flex; gap: 8px; margin-top: 14px; }
  button {
    font: inherit;
    border: 1px solid rgba(255,255,255,0.13);
    background: var(--panel-soft);
    color: var(--text);
    border-radius: 9px;
    padding: 8px 10px;
    cursor: pointer;
    transition: background 0.15s, border-color 0.15s, opacity 0.15s;
  }
  button:hover:not(:disabled) { background: rgba(255,255,255,0.13); }
  button:disabled { opacity: 0.38; cursor: default; }
  .modes button { flex: 1; }
  .modes button.active {
    background: var(--accent);
    border-color: var(--accent);
    color: #1a130a;
    font-weight: 650;
  }
  #hint { margin-top: 11px; font-size: 12px; line-height: 1.45; color: var(--muted); min-height: 34px; }
  #info {
    margin-top: 10px;
    padding: 9px 11px;
    border-radius: 9px;
    background: rgba(255,255,255,0.055);
    border: 1px solid rgba(255,255,255,0.06);
    font-size: 12px;
    line-height: 1.45;
  }
  #info b { font-size: 14px; color: #fff; }
  #info.warn { border-color: rgba(255,123,114,0.55); color: var(--err); }
  .search { display: flex; gap: 6px; margin-top: 11px; }
  .search input {
    flex: 1; min-width: 0; font: inherit; font-size: 12px; padding: 7px 9px;
    border-radius: 8px; background: rgba(255,255,255,0.07);
    border: 1px solid rgba(255,255,255,0.12); color: var(--text); outline: none;
  }
  .search input:focus { border-color: var(--accent); }
  .search button { font-size: 12px; padding: 6px 9px; }
  #btn-loc { padding: 6px 8px; }
  .row { display: flex; gap: 8px; margin-top: 9px; }
  .row button { flex: 1; font-size: 12px; padding: 7px 8px; }
  .actions { margin-top: 12px; display: flex; flex-direction: column; gap: 8px; }
  .primary {
    background: var(--accent);
    border-color: var(--accent);
    color: #1d1206;
    font-weight: 700;
    padding: 12px;
    font-size: 14px;
  }
  .primary:hover:not(:disabled) { background: #ffa04d; }
  .ghost { background: transparent; color: var(--muted); }
  #status { margin-top: 10px; font-size: 12px; line-height: 1.45; min-height: 17px; }
  #status.ok { color: var(--ok); }
  #status.err { color: var(--err); }
  details { margin-top: 12px; border-top: 1px solid rgba(255,255,255,0.08); padding-top: 10px; }
  summary { cursor: pointer; font-size: 12px; color: var(--muted); outline: none; }
  .bbox { margin-top: 8px; display: flex; gap: 6px; align-items: stretch; }
  .bbox code {
    flex: 1; font-family: ui-monospace, Consolas, monospace; font-size: 10px;
    background: rgba(255,255,255,0.06); padding: 7px; border-radius: 6px;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #d7dae0;
  }
  .bbox button { font-size: 11px; padding: 6px 8px; }
  .foot { margin-top: 12px; font-size: 10px; color: #7d838d; }
  .foot a { color: #9aa1ac; }

  #blocked {
    position: absolute; inset: 0; z-index: 2000; display: none;
    align-items: center; justify-content: center; padding: 30px;
    background: #16191f; color: #eee; text-align: center; line-height: 1.6;
  }
  #blocked.show { display: flex; }
  #blocked .box { max-width: 480px; }
  .leaflet-control-attribution { font-size: 10px; }
</style>
</head>
<body>
<div id="map"></div>

<div id="ui">
  <div class="title">OSM-Bereich</div>
  <div class="sub">Fläche einzeichnen und als detaillierte 3D-Szene nach Blender schicken.</div>

  <div class="search">
    <input id="search" type="search" placeholder="Ort oder Adresse suchen …" autocomplete="off">
    <button id="btn-search" title="Suchen">Suchen</button>
    <button id="btn-loc" title="Eigenen Standort verwenden">📍</button>
  </div>

  <div class="modes">
    <button id="btn-rect" class="mode active" data-mode="rect">▭ Rechteck</button>
    <button id="btn-poly" class="mode" data-mode="polygon">✎ Polygon</button>
  </div>

  <div id="hint">Ziehe mit gedrückter linker Maustaste ein Rechteck über den gewünschten Bereich.</div>
  <div id="info">Noch keine Fläche gewählt.</div>

  <div class="row">
    <button id="btn-finish" disabled>Polygon fertig</button>
    <button id="btn-reset">Neu</button>
  </div>

  <div class="actions">
    <button id="btn-import" class="primary" disabled>In Blender importieren</button>
    <button id="btn-cancel" class="ghost">Abbrechen</button>
  </div>

  <div id="status"></div>

  <details>
    <summary>BBox zum Kopieren</summary>
    <div class="bbox"><code id="bbox">–</code><button id="btn-copy">Kopieren</button></div>
  </details>

  <div class="foot">Kartendaten © <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a>-Mitwirkende · Satellit © Esri</div>
</div>

<div id="blocked">
  <div class="box">
    <h2>Kartenbibliothek konnte nicht geladen werden</h2>
    <p>Die Karte benötigt eine Internetverbindung zu jsDelivr (Leaflet) und OpenStreetMap (Kacheln).<br>
    Bitte prüfe deine Verbindung und lade diese Seite neu.</p>
  </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
(function () {
  "use strict";
  if (!window.L) {
    document.getElementById("blocked").classList.add("show");
    return;
  }

  const q = new URLSearchParams(window.location.search);
  const LAT = parseFloat(q.get("lat")) || __LAT__;
  const LON = parseFloat(q.get("lon")) || __LON__;
  const ZOOM = parseInt(q.get("z"), 10) || __ZOOM__;

  const map = L.map("map", {
    zoomControl: false,
    doubleClickZoom: false,
    preferCanvas: true
  }).setView([LAT, LON], ZOOM);

  const osm = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap-Mitwirkende"
  });
  const sat = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 19, attribution: "Tiles &copy; Esri" }
  );
  osm.addTo(map);
  L.control.layers({ "Karte": osm, "Satellit": sat }, null, { position: "bottomright" }).addTo(map);
  L.control.zoom({ position: "bottomright" }).addTo(map);

  const SHAPE_STYLE = {
    color: "#ff8a2a",
    weight: 3,
    fillColor: "#ff8a2a",
    fillOpacity: 0.18,
    lineJoin: "round"
  };
  const PREVIEW_STYLE = {
    color: "#ffb066",
    weight: 2,
    dashArray: "6 4",
    fill: false
  };

  const btnRect = document.getElementById("btn-rect");
  const btnPoly = document.getElementById("btn-poly");
  const btnFinish = document.getElementById("btn-finish");
  const btnReset = document.getElementById("btn-reset");
  const btnImport = document.getElementById("btn-import");
  const btnCancel = document.getElementById("btn-cancel");
  const btnCopy = document.getElementById("btn-copy");
  const btnSearch = document.getElementById("btn-search");
  const btnLoc = document.getElementById("btn-loc");
  const searchEl = document.getElementById("search");
  const infoEl = document.getElementById("info");
  const hintEl = document.getElementById("hint");
  const statusEl = document.getElementById("status");
  const bboxEl = document.getElementById("bbox");

  let mode = "rect";
  let points = [];
  let shapeLayer = null;
  let rectPreview = null;
  let polyPreview = null;
  let drawing = false;
  let startLatLng = null;
  let lastLatLng = null;
  let markers = [];
  let busy = false;
  const MAX_AREA_M2 = 20000000;

  function fmt(v) {
    return Math.round(v).toLocaleString("de-DE");
  }

  function setStatus(text, kind) {
    statusEl.textContent = text || "";
    statusEl.className = kind || "";
  }

  function setMode(next) {
    mode = next;
    btnRect.classList.toggle("active", mode === "rect");
    btnPoly.classList.toggle("active", mode === "polygon");
    hintEl.textContent = mode === "rect"
      ? "Ziehe mit gedrückter linker Maustaste ein Rechteck über den gewünschten Bereich."
      : "Klicke die Eckpunkte nacheinander. Doppelklick oder »Polygon fertig« schließt die Fläche.";
    btnFinish.disabled = mode !== "polygon" || points.length < 3;
    map.getContainer().style.cursor = mode === "rect" ? "crosshair" : "cell";
    cleanupPreview();
    redraw();
  }

  function cleanupPreview() {
    if (rectPreview) { map.removeLayer(rectPreview); rectPreview = null; }
    if (polyPreview) { map.removeLayer(polyPreview); polyPreview = null; }
  }

  function clearMarkers() {
    markers.forEach(function (m) { map.removeLayer(m); });
    markers = [];
  }

  function clearAll() {
    points = [];
    drawing = false;
    startLatLng = null;
    map.dragging.enable();
    cleanupPreview();
    clearMarkers();
    if (shapeLayer) { map.removeLayer(shapeLayer); shapeLayer = null; }
    setStatus("");
    updateInfo();
  }

  function redraw() {
    if (shapeLayer) { map.removeLayer(shapeLayer); shapeLayer = null; }
    clearMarkers();
    if (points.length) {
      shapeLayer = L.polygon(points, SHAPE_STYLE).addTo(map);
      if (mode === "polygon") {
        points.forEach(function (p) {
          const marker = L.circleMarker(p, {
            radius: 4.5, color: "#1d1206", weight: 2, fillColor: "#ff8a2a", fillOpacity: 1
          }).addTo(map);
          markers.push(marker);
        });
      }
    }
    btnFinish.disabled = mode !== "polygon" || points.length < 3;
    updateInfo();
  }

  function metrics() {
    if (points.length < 3) return null;
    const lat0 = points.reduce(function (s, p) { return s + p.lat; }, 0) / points.length;
    const kx = 111320 * Math.cos(lat0 * Math.PI / 180);
    const ky = 110574;
    let sum = 0;
    for (let i = 0; i < points.length; i++) {
      const p = points[i], q2 = points[(i + 1) % points.length];
      sum += (p.lng * kx) * (q2.lat * ky) - (q2.lng * kx) * (p.lat * ky);
    }
    const area = Math.abs(sum) / 2;
    const b = L.latLngBounds(points);
    const width = b.getSouthWest().distanceTo(b.getSouthEast());
    const height = b.getSouthWest().distanceTo(b.getNorthWest());
    return { area: area, width: width, height: height, bounds: b };
  }

  function updateInfo() {
    const m = metrics();
    if (!m) {
      infoEl.className = "";
      infoEl.textContent = "Noch keine Fläche gewählt.";
      bboxEl.textContent = "–";
      btnImport.disabled = true;
      return;
    }
    const areaKm = m.area / 1000000;
    const areaText = areaKm >= 1
      ? areaKm.toLocaleString("de-DE", { maximumFractionDigits: 2 }) + " km²"
      : fmt(m.area) + " m²";
    infoEl.className = m.area > MAX_AREA_M2 ? "warn" : "";
    infoEl.innerHTML = "<b>" + fmt(m.width) + " × " + fmt(m.height) + " m</b><br>" +
      "Fläche: " + areaText +
      (m.area > MAX_AREA_M2 ? "<br>Zu groß – bitte höchstens 20 km² wählen." : "");
    const b = m.bounds;
    bboxEl.textContent = [
      b.getSouth(), b.getWest(), b.getNorth(), b.getEast()
    ].map(function (v) { return v.toFixed(6); }).join(", ");
    btnImport.disabled = m.area > MAX_AREA_M2 || busy;
  }

  function finishRect(latlng) {
    if (!drawing) return;
    drawing = false;
    map.dragging.enable();
    if (!startLatLng || !latlng) { cleanupPreview(); return; }
    const b = L.latLngBounds(startLatLng, latlng);
    startLatLng = null;
    cleanupPreview();
    if (b.getNorth() - b.getSouth() < 0.00002 || b.getEast() - b.getWest() < 0.00002) {
      updateInfo();
      return;
    }
    points = [
      b.getSouthWest(), b.getSouthEast(), b.getNorthEast(), b.getNorthWest()
    ];
    setStatus("Rechteck übernommen. Größe prüfen und importieren.", "ok");
    redraw();
  }

  function finishPolygon() {
    if (mode !== "polygon" || points.length < 3) return;
    // fast identische Punkte am Ende entfernen (z. B. vom Doppelklick)
    while (points.length > 3) {
      const a = map.latLngToContainerPoint(points[points.length - 1]);
      const b = map.latLngToContainerPoint(points[points.length - 2]);
      if (a.distanceTo(b) < 7) points.pop(); else break;
    }
    if (metrics() === null) return;
    cleanupPreview();
    setStatus("Polygon übernommen. Größe prüfen und importieren.", "ok");
    redraw();
  }

  async function doSearch() {
    const text = (searchEl.value || "").trim();
    if (!text) return;
    btnSearch.disabled = true;
    setStatus("Suche nach »" + text + "« …");
    try {
      const url = "https://nominatim.openstreetmap.org/search?format=json&limit=1&q=" +
        encodeURIComponent(text);
      const resp = await fetch(url, { headers: { "Accept": "application/json" } });
      if (!resp.ok) {
        let reason = "";
        try { reason = (await resp.json()).error || ""; } catch (e) { /* kein JSON */ }
        throw new Error("HTTP " + resp.status + (reason ? " – " + reason : ""));
      }
      const list = await resp.json();
      if (!list.length) {
        setStatus("Kein Treffer für »" + text + "«.", "err");
        return;
      }
      const hit = list[0];
      map.setView([parseFloat(hit.lat), parseFloat(hit.lon)], 17);
      setStatus("Gefunden: " + (hit.display_name || text), "ok");
    } catch (err) {
      setStatus("Suche fehlgeschlagen: " + err.message, "err");
    } finally {
      btnSearch.disabled = false;
    }
  }

  function useLocation() {
    if (!navigator.geolocation) {
      setStatus("Standort wird von diesem Browser nicht unterstützt.", "err");
      return;
    }
    setStatus("Standort wird ermittelt …");
    navigator.geolocation.getCurrentPosition(function (pos) {
      map.setView([pos.coords.latitude, pos.coords.longitude], 17);
      setStatus("Karte auf den eigenen Standort gesetzt.", "ok");
    }, function () {
      setStatus("Standort konnte nicht ermittelt werden.", "err");
    }, { enableHighAccuracy: false, timeout: 8000 });
  }

  btnRect.addEventListener("click", function () { setMode("rect"); });
  btnPoly.addEventListener("click", function () { setMode("polygon"); });
  btnFinish.addEventListener("click", finishPolygon);
  btnReset.addEventListener("click", function () {
    clearAll();
    setStatus("");
    setMode(mode);
  });
  btnSearch.addEventListener("click", doSearch);
  btnLoc.addEventListener("click", useLocation);
  searchEl.addEventListener("keydown", function (e) {
    if (e.key === "Enter") { e.preventDefault(); doSearch(); }
  });

  map.on("mousedown", function (e) {
    if (mode !== "rect" || busy) return;
    if (e.originalEvent && e.originalEvent.button !== 0) return;
    drawing = true;
    startLatLng = e.latlng;
    lastLatLng = e.latlng;
    map.dragging.disable();
    cleanupPreview();
    rectPreview = L.rectangle(
      L.latLngBounds(e.latlng, e.latlng),
      { color: "#ff8a2a", weight: 3, fillOpacity: 0.15, dashArray: "5 4" }
    ).addTo(map);
  });

  map.on("mousemove", function (e) {
    lastLatLng = e.latlng;
    if (drawing && mode === "rect" && rectPreview && startLatLng) {
      rectPreview.setBounds(L.latLngBounds(startLatLng, e.latlng));
    }
    if (mode === "polygon" && points.length && !busy) {
      if (!polyPreview) {
        polyPreview = L.polyline([], PREVIEW_STYLE).addTo(map);
      }
      polyPreview.setLatLngs([points[points.length - 1], e.latlng]);
    }
  });

  map.on("mouseup", function () {
    if (mode === "rect" && drawing) finishRect(lastLatLng);
  });
  document.addEventListener("mouseup", function () {
    if (mode === "rect" && drawing) finishRect(lastLatLng);
  });

  map.on("click", function (e) {
    if (mode !== "polygon" || busy || drawing) return;
    if (points.length && e.latlng.distanceTo(points[points.length - 1]) < 3) return;
    if (points.length >= 80) {
      setStatus("Maximal 80 Polygonpunkte.", "err");
      return;
    }
    points.push(e.latlng);
    setStatus("");
    redraw();
  });

  map.on("dblclick", function () {
    if (mode !== "polygon") return;
    // die beiden Klicks des Doppelklicks ggf. entfernen
    while (points.length > 3) {
      const a = map.latLngToContainerPoint(points[points.length - 1]);
      const b = map.latLngToContainerPoint(points[points.length - 2]);
      if (a.distanceTo(b) < 7) points.pop(); else break;
    }
    finishPolygon();
  });

  map.on("mouseout", function () {
    if (polyPreview) { map.removeLayer(polyPreview); polyPreview = null; }
  });

  btnImport.addEventListener("click", async function () {
    if (!points.length || busy) return;
    const m = metrics();
    if (!m) return;
    busy = true;
    btnImport.disabled = true;
    btnRect.disabled = true;
    btnPoly.disabled = true;
    setStatus("Übertrage Fläche an Blender …");
    try {
      const resp = await fetch("/area", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          points: points.map(function (p) { const w = p.wrap(); return [w.lat, w.lng]; })
        })
      });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      await resp.json();
      setStatus("Fläche übertragen. Blender baut jetzt die Szene – dieses Fenster kann geschlossen werden.", "ok");
    } catch (err) {
      busy = false;
      btnImport.disabled = false;
      btnRect.disabled = false;
      btnPoly.disabled = false;
      setStatus("Übertragung fehlgeschlagen: " + err.message, "err");
    }
  });

  btnCancel.addEventListener("click", function () {
    fetch("/cancel", { method: "POST" }).catch(function () {});
    setStatus("Abgebrochen. Das Blender-Fenster bleibt geöffnet.", "err");
  });

  btnCopy.addEventListener("click", function () {
    const text = bboxEl.textContent;
    if (!text || text === "–") return;
    const done = function () {
      setStatus("BBox kopiert – kann im Blender-Panel eingefügt werden.", "ok");
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(function () {});
    } else {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); done(); } catch (e) {}
      document.body.removeChild(ta);
    }
  });

  map.on("mousemove", function () {
    if (mode === "rect" && !drawing) map.getContainer().style.cursor = "crosshair";
    if (mode === "polygon" && !drawing) map.getContainer().style.cursor = "cell";
  });

  setMode("rect");
  map.whenReady(function () { map.invalidateSize(); });
})();
</script>
</body>
</html>
"""
    return (
        template.replace("__LAT__", lat_js)
        .replace("__LON__", lon_js)
        .replace("__ZOOM__", zoom_js)
    )
