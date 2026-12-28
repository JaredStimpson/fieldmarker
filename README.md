# Fieldmark Track

Match photos to a recorded route, review their locations on an offline map, and export XMP sidecars or JPEG copies with sidecars. **Source photos stay read-only.** Each export goes into a new folder.

## Start on Windows

1. Clone or extract the project to a writable folder outside your photo library.
2. Install Python 3.10 or newer with pip and Tcl/Tk.
3. Double-click **Run Main.bat**. The first launch needs internet access to install dependencies in `.venv`. The app opens in Edge or your default browser.

**Run Downloader.bat** opens the separate PMTiles downloader. You can skip it if you already have a map or just want to use the bundled world outline.

## Build Windows executables

On Windows with Python 3.10+ and Tcl/Tk, double-click **Build Desktop.bat**. It installs build tools in `.build-env` and writes a fresh folder under `dist/`. Keep **Fieldmark Track.exe** and **PMTiles Downloader.exe** together with their original names. Both use the same bundled application and select the interface from the filename. The target PC needs no Python installation. Keep the folder writable for `maps/` and `metadataOut/`.

The [Docker branch](https://github.com/JaredStimpson/fieldmarker/tree/docker) includes the Ubuntu server build and Dockhand setup.

## Match your first shoot

1. **Directory & output** — Choose your photo folder. Fieldmark creates `metadataOut/` beside the launchers by default. You can browse to another existing output folder. Neither folder may contain the other. Enable **Include subfolders** if needed.
2. **Library** — Check the photos and capture times. The filter starts on JPEG when available. Switch to **NEF** or **All images** to see other files.
3. **Map** — Select a local `.pmtiles` file or [download a map](#download-a-map). Click **Use selected map**.
4. **Tracking** — Choose the time zone the camera clock used, then click **Import GPS** and choose a matching mode below.
5. **Map review** — Check the blue route and photo pins. Turn on **Timeline** to inspect the timing. Use **Next issue** to find photos that need attention.
6. **Process** — Check the pending count, export mode and scope. The default scope follows the current filters.

## Tracking

| Mode | When to use it | What to do |
| --- | --- | --- |
| Auto fit | The camera clock was accurate | Match each photo by capture time. |
| Photo sync | The camera clock was off by a consistent amount | Select a reference photo, choose **Sync** and click where it was taken on the route. Confirm the correct pass if you visited twice. |
| Manual | You want to place pins yourself | Choose **Place**, click the map and press **Tab** for the next photo. Automatic placements are hidden in this mode. |

If your camera stayed on Pacific time during a trip to Chicago, choose **Use Pacific camera time**. Otherwise, embedded time zones take precedence unless you select **Override embedded time zones**.

**Matching and capture time are separate.** Changing the camera zone, syncing a reference or sliding a group changes how photos line up with the route. To change an exported timestamp, use **Library → Capture time**. Choose **Set time** for one photo or **Add** / **Subtract** for a selection.

### Recordings and gaps

- Import recorded FIT, GPX or TCX activities, timed KML tracks or KMZ archives, or Google Timeline JSON with timestamped positions. Visits alone and routes without timestamps cannot place photos.
- **Photo dates ± 1 day** includes the day before the earliest photo through the day after the latest, including filtered-out photos. Clear it to see full recordings.
- By default, Garmin/GPS takes priority. Google points can fill gaps longer than 60 seconds between GPS fixes. Change priority in **Recording details**.
- The blue line estimates positions between recorded fixes. Gaps over one hour split the line. Photos in those gaps or outside the recording stay unmatched unless they already have a location. Review **Estimated** matches carefully, especially on long stretches between fixes.

## Review and adjust a group

Selections carry across the library, filmstrip, map and timeline. Choose **Select** and drag a box around pins or drag across the timeline. Gold ticks mark selected photos. Hover over the timeline to preview the nearest photo and see the red dot move along the route without panning the map.

| To do this | Use |
| --- | --- |
| Move a group earlier or later | Drag the gold ticks or the slider. Release to apply. **↑** moves earlier and **↓** later, in steps of 1, 10 or 60 seconds. |
| Align a group to a landmark on the route | **Place → Place on path** moves the group's median route time to the click and keeps the time intervals between photos. |
| Move a group off the route | **Place → Place** moves the group's median coordinates to the click and preserves latitude and longitude offsets. Unlocated photos land at the click. |
| Keep a good match | **Lock** protects it from further moves. **Unlock** restores its previous status. |
| Return to the current matching mode | **Revert** clears manual or adjusted placement for the selection. |
| Fill an unmatched photo | **Use closest neighbor** copies the nearest timed photo's location, falling back to a recorded fix. Check the time difference first. |

Time shifts skip locked photos, manual pins and retained GPS. Use **Place on path** to put manual pins back on the route. A group shift is cancelled if any moving photo would fall outside coverage.

### Shortcuts

| Action | Control |
| --- | --- |
| Next / previous photo | Tab / Shift+Tab |
| Add / remove on map or timeline | Shift + left / right mouse button, click or drag |
| Pan map or timeline | Hold Space and drag |
| Zoom timeline / focus selection | Mouse wheel / Fit group |
| Center photo / next issue | F / N |
| Copy / paste selected metadata fields in Library | Ctrl+C / Ctrl+V |
| Undo / redo / cancel a drag | Ctrl+Z / Ctrl+Y / Esc |
| Save workspace | Ctrl+S |

## Save and export

**Save** creates a new `.fmtrack` workspace in the output folder. Resume with **Open workspace**. After a crash, open the newest intact snapshot in the output folder's `Track recovery` directory. Keep the original photos, recordings and map in place. Workspaces contain private paths and coordinates.

**Process** counts photos with pending locations, metadata edits or explicit time changes. Existing GPS alone does not count. Choose **All filtered photos** or **Selected photos**.

| Export mode | Files written |
| --- | --- |
| XMP only | Sidecars with all pending edits, including edited capture times. |
| XMP + JPEG copies | JPEG copies with explicit time edits in EXIF and remaining edits in XMP. JPEGs without time edits are copied unchanged. Other formats are skipped. |

Wait for export to finish and check the report for errors. Earlier exports stay in place.

## Download a map

1. Open **Map → Open downloader** or run **Run Downloader.bat**.
2. Choose a region, country or city. Drag inside the box to move it or drag its handles to resize. Use **Polygon** for an irregular area.
3. Select **Protomaps** for streets and buildings, **Mapterhorn** for elevation, or a custom PMTiles source. Try maximum zoom 15 for a small area or 10–12 for a large region.
4. Click **Estimate download**, review the size, then **Download map**. The default destination is `maps/` beside the launchers.
5. Back in **Map**, click **Refresh**, select the archive and click **Use selected map**. For Mapterhorn, enable **Terrarium elevation colors**.

Local maps work offline. Custom remote archives require HTTP range requests and permission to download the data.

### Satellite imagery and labels

Choose **Satellite · global overview** for regional context from [Planetarble](https://github.com/yuiseki/planetarble) (NASA Blue Marble). For detailed photo placement, choose **Satellite · custom PMTiles** and supply a high-resolution raster PMTiles v3 file or a URL that supports byte ranges. Select a small area first. The estimate shows the available imagery zoom range and the combined size of both layers.

Leave **Include street and place names** checked to download Protomaps labels. You can also select an existing vector PMTiles archive for the same area. Clear the checkbox for imagery alone.

Open the satellite map in **Map**. Keep its matching `.labels.pmtiles` file beside it. Fieldmark loads both automatically. **View → Labels** toggles the names independently of **Route** and **Photos** in Tracking and Map review. To add names to an existing raster map, pair files such as `Ventura.pmtiles` and `Ventura.labels.pmtiles`.

## Map data and credits

- [Natural Earth](https://www.naturalearthdata.com/) — public-domain boundaries derived from the QGIS world_map GeoPackage
- [GeoNames](https://www.geonames.org/export/) — city data, CC BY 4.0
- [Protomaps](https://docs.protomaps.com/basemaps/downloads) — basemap © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
- [Mapterhorn](https://mapterhorn.com/) — terrain and source credits

Custom maps remain subject to their providers' terms and attribution requirements.
