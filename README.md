# OSM Bereichsimport für Blender

Zeichne in einer OpenStreetMap-Karte einen Bereich ein und importiere ihn als
detaillierte 3D-Szene nach Blender – im Maßstab 1:1 (1 Blender-Einheit = 1 Meter).

![Vorschau](docs/vorschau.png)

![Nahaufnahme](docs/vorschau-nah.png)

## Installation

**Blender 4.2 und neuer (Extension):** ZIP aus den
[Releases](https://github.com/Janiboy8e/osm-blender-addon/releases) herunterladen
und per Drag & Drop in Blender ziehen, oder **Einstellungen → Add-ons →
Von Datenträger installieren…**. Unter **Einstellungen → System → Netzwerk**
muss **Online-Zugriff erlauben** aktiv sein.

**Blender 3.6 – 4.1 (klassisches Add-on):**

1. ZIP-Datei `osm_area_import.zip` herunterladen bzw. bereitstellen.
2. In Blender: **Bearbeiten → Einstellungen → Add-ons**.
3. Oben rechts auf **Installieren…** klicken und die ZIP-Datei auswählen.
4. Das Add-on **„OSM Bereichsimport“** in der Liste aktivieren (Häkchen setzen).
5. Im 3D-Viewport die Taste **N** drücken; rechts in der Sidebar erscheint der
   Reiter **OSM**.

Getestet mit Blender 5.1, ausgelegt für Blender 3.6 und neuer.

## Bedienung

### 1. Bereich wählen

**Auf Karte zeichnen** öffnet eine lokale Karte im Browser:

- **Rechteck**: mit gedrückter linker Maustaste aufziehen.
- **Polygon**: Eckpunkte anklicken, mit Doppelklick oder „Polygon fertig“ schließen.
- **Suche**: Ort oder Adresse eingeben – die Karte springt dorthin.
- **📍**: eigenes Standortzentrum verwenden (Browser fragt nach Erlaubnis).
- Oben rechts lässt sich zwischen **Karte** und **Satellit** wechseln.
- **In Blender importieren** überträgt die Fläche; der Import startet automatisch.

Alternativ kann im Blender-Panel eine BBox oder ein OSM-Link eingetragen und mit
**BBox übernehmen** bestätigt werden, z. B.:

```
52.5190, 13.4060, 52.5210, 13.4100     (Süd, West, Nord, Ost)
https://www.openstreetmap.org/#map=17/52.5195/13.4075
```

### 2. Inhalte auswählen

| Option | Inhalt |
| --- | --- |
| Gebäude | Wände, Dächer, Fassaden- und Dachfarben |
| Fassadendetails | Fenster mit Rahmen, Sprossen und Fensterbank, Haustüren mit Stufe, Schaufenster mit Ladenschild, Sockel, Gurt- und Traufgesims |
| Straßen & Wege | Straßenbänder mit passender Breite und Material |
| Bahnen | Gleise als Bänder |
| Wasser | Seen, Flüsse, Kanäle |
| Landnutzung | Parks, Wiesen, Wohngebiete, Plätze, Parkplätze … |
| Bäume | Kronen und Stämme |
| Mauern & Hecken | Zäune, Mauern, Hecken |
| Stadtmöbel | Laternen, Ampeln, Bänke, Mülleimer, Poller, Fahrradbügel, Hydranten, Schaltkästen, Briefkästen, Haltestellen und Wartehallen, Stopp- und Vorfahrtsschilder, Kanaldeckel, Litfaßsäulen, Picknicktische, Container |

### 3. Optionen

- **Dachformen schätzen**: leitet aus Gebäudetyp und Grundriss ein Satteldach ab,
  wenn `roof:shape` fehlt.
- **Texturen**: PBR-Oberflächen für Fassaden (Putz, Ziegel, Stein,
  Holz), Dächer (Dachziegel, Bitumen, Metall), Straßen (Asphalt, Pflaster, Kies),
  Gras, Sand, Wasser, Baumrinde und Laub. Liegen Foto-Texturen im Ordner
  `textures/` des Add-ons, werden diese verwendet, sonst prozedurale Muster.
- **Grundfläche**: graue Bodenplatte unter der Szene.
- **Vorherigen Import ersetzen**: entfernt die Collection „OSM Import“ vorher.
- **Gebäude als Einzelobjekte**: jedes Gebäude wird ein eigenes Objekt
  (langsamer, aber gut zum Weiterbearbeiten).

### 4. Import

**Bereich importieren** lädt die Daten und baut die Szene. Alles landet in der
Collection **OSM Import**; Objekte heißen z. B. „OSM Gebäude“, „OSM Straßen“,
„OSM Wasserflaechen“, „OSM Baeume“, „OSM Fassadendetails“, „OSM Stadtmoebel“.

**Import entfernen** löscht die komplette Collection wieder.

### 5. Texturen ansehen und rendern

Texturen sind sofort sichtbar, ohne etwas einzurichten:

- **Schnell:** Im 3D-Viewport **Z** drücken und **Materialvorschau** wählen
  (Kugelsymbol). Damit werden alle Oberflächen texturiert angezeigt.
- **Ein Klick:** Im Panel unter **Texturen ansehen** auf
  **Licht & Kamera einrichten** klicken. Das Add-on legt Sonne, Himmel und eine
  Kamera passend um den Import, schaltet die Ansicht auf Materialvorschau und
  stellt EEVEE mit 64 Samples ein. Der Himmel ist physikalisch berechnet und
  passt zum Sonnenstand; ein leichter Dunst („OSM Dunst“) sorgt für
  Luftperspektive zwischen den Hochhäusern.
- **Bild rendern:** Auf **Bild rendern (F12)** klicken. Das Bild wird neben der
  .blend-Datei als `OSM Vorschau.png` gespeichert (bzw. im temporären Ordner,
  wenn die Szene noch nicht gespeichert ist). Alternativ F12 drücken und im
  Renderfenster mit **Alt+S** speichern.
- **Mehr Qualität:** Für ein finales Bild den Renderer auf **Cycles** stellen
  (Eigenschaften → Render → Engine) und z. B. 128–512 Samples verwenden.

## Was aus OSM übernommen wird

- Gebäudehöhen aus `height`, `building:levels`, `min_height` und `roof:height`
- Dachformen aus `roof:shape` (flat, gabled, hipped, pyramidal, skillion,
  half-hipped, gambrel, mansard, dome, onion) inkl. Heuristik
- Gebäudeteile (`building:part`) für Staffelgeschosse, Türme und Dachaufbauten
- Fassaden- und Dachfarben aus `building:colour` / `roof:colour`
- Straßenbreiten aus `width`, `lanes` bzw. Straßentyp
- Brücken und Tunnel (`bridge`, `tunnel`, `layer`) als Höhenversatz
- Landnutzung, Wasser, Bäume, Barrieren
- Hauseingänge aus `entrance` (Haupteingang breiter); ohne getaggten Eingang
  bekommt die Straßenseite eine Tür
- Schaufenster im Erdgeschoss, wenn im Gebäude ein `shop` oder Lokal liegt
  oder das Gebäude `retail`/`commercial` ist
- Stadtmöbel aus OSM-Punkten, zur nächsten Straße ausgerichtet und auf
  Fahrbahn- bzw. Gehweghöhe gestellt (`height`, `capacity`, `backrest`,
  `shelter`, `fire_hydrant:type`, `direction` werden ausgewertet)
- Bäume: Nadelbäume (`leaf_type`, `genus`) als gestufte Kegel, Laubbäume mit
  unregelmäßiger, mehrteiliger Krone
- Hochhäuser: Fenster werden ab ca. 24 m Wandhöhe und für `building:part` direkt im
  Material erzeugt (keine Polygone). Glas- und Metallfassaden
  (`building:material`) sowie ungetaggte Türme über 120 m werden zur
  Vorhangfassade mit Pfosten, Brüstungsbändern und leicht unterschiedlich
  spiegelnden Scheiben; `building:colour` tönt das Glas. Ziegel-, Stein- und
  Putzfassaden bekommen Lochfenster mit wechselnder Innenansicht.
- Flachdächer: Brüstung, Technikaufbauten, auf hohen Häusern ein
  Aufzugsaufbau; in New York zusätzlich die typischen Holz-Wassertanks
- Regionaler Stil (automatisch nach Lage): in den USA Standhydranten, blaue
  USPS-Briefkästen, hohe Laternen, Ampeln am Ausleger über der Fahrbahn,
  U-Bahn-Eingänge (`railway=subway_entrance`) mit Geländer und grünen
  Laternen, Leihrad-Stationen, Fahnenmasten
- Zebrastreifen an markierten Übergängen (`highway=crossing`)
- Prozedurale Texturen auf allen Oberflächen (Box-UVs in Metern, damit nichts
  verzerrt); Fassaden- und Dachfarben aus OSM werden mit dem Muster kombiniert

Nicht enthalten: Geländehöhen (die Szene ist eben), Balkone und Erker (stehen
kaum in OSM). Stadtmöbel erscheinen nur dort, wo sie in OSM eingetragen sind. Der Berliner Fernsehturm wird z. B. als Zylinder mit der korrekten
Höhe dargestellt.

## Grenzen und Hinweise

- Maximale Fläche: **20 km²**. Für sehr große Bereiche lieber mehrere Teilflächen
  importieren.
- Die Daten kommen von der offiziellen OpenStreetMap-API; bei großen Flächen
  zusätzlich von öffentlichen Overpass-Servern. Bei Überlastung einfach erneut
  versuchen oder einen kleineren Bereich wählen.
- Für Karte, Suche und Daten wird eine Internetverbindung benötigt.
- Der lokale Kartenserver lauscht nur auf `127.0.0.1`; die Windows-Firewall fragt
  beim ersten Start eventuell nach einer Freigabe (nur lokales Netz nötig).
- OSM ist ein Gemeinschaftsprojekt: Vollständigkeit und Genauigkeit hängen von
  den eingetragenen Daten ab.

## Datenlizenz

Kartendaten: © OpenStreetMap-Mitwirkende, verfügbar unter der
[Open Database License (ODbL)](https://www.openstreetmap.org/copyright).
Satellitenbilder: © Esri. Bitte bei Veröffentlichungen die Attribution angeben.

## Paket bauen

```
blender --command extension build --source-dir osm_area_import --output-filepath osm_area_import.zip
blender --command extension validate osm_area_import.zip
```

## Selbsttest

Ohne Internet, prüft Fassaden, Türen, Schaufenster und Stadtmöbel:

```
blender -b --factory-startup --python tests/selftest.py
```

## Lizenz

Code: [GNU GPL v3 oder später](LICENSE) (wie von Blender für Add-ons verlangt).
Texturen in `osm_area_import/textures/`: [Poly Haven](https://polyhaven.com), CC0.
