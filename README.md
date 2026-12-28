# Fieldmark Track for Docker

Run the photo editor and PMTiles downloader on one Ubuntu server. Open them from a browser. The server reads photos and GPS files from mounted folders and writes maps, workspaces, recovery snapshots and exports back to the host.

This branch supports **one active editing session**. Use one editor tab at a time. Use **Map downloader** at the top to switch to the downloader and back in the same tab. Closing the browser leaves the service running. Save before refreshing or closing, then use **Open workspace** to resume. For the Windows application, see [main](https://github.com/JaredStimpson/fieldmarker/tree/main).

Server-specific code lives in `docker/`. The Dockerfile combines it with the shared photo, tracking and map code at build time. Run the build from the repository root.

## Build locally on Ubuntu

Run these commands on the Docker engine managed by your Dockhand environment. The first build needs internet access for the Python base image and dependencies. No Fieldmark registry or image upload is required.

```sh
git clone --branch docker --single-branch https://github.com/JaredStimpson/fieldmarker.git fieldmarker-server
cd fieldmarker-server
sh build.sh
docker image inspect fieldmarker:local --format '{{.Id}}'
```

The script builds `fieldmarker:local` and runs an isolated check using temporary data. It exercises login, browsing, photo preview, workspace recovery, GPX import, JPEG plus XMP export and offline map extraction. Use the same Docker daemon for the build and stack. If building on a different machine of the same CPU architecture, transfer the image with `docker save -o fieldmarker.tar fieldmarker:local` and run `docker load -i fieldmarker.tar` on the server.

## Prepare six server folders

Replace the six `source:` values in [compose.yaml](compose.yaml) with existing absolute paths on the Docker host. Keep the container targets fixed so saved workspaces can find their files. Use separate folders. Keep all writable mounts outside the photo library and separate from each other, including any aliases through network shares.

| Container path | Access | What belongs here |
| --- | --- | --- |
| `/photos` | Read only | Original photo library, including shoot subfolders and existing sidecars |
| `/tracks` | Read and write | Garmin activities, GPX, TCX, KML, KMZ and Google Timeline JSON |
| `/maps` | Read and write | Existing and downloaded PMTiles, satellite label companions |
| `/metadataOut` | Read and write | Export folders and reports |
| `/saves` | Read and write | Named workspaces with pending edits |
| `/cache` | Read and write | Previous recovery copies and the city index |

For example, to create five new folders under your Ubuntu account, run the following. Use your existing library for the sixth mount.

```sh
mkdir -p "$HOME/fieldmark-data/tracks" "$HOME/fieldmark-data/maps" "$HOME/fieldmark-data/metadataOut" "$HOME/fieldmark-data/saves" "$HOME/fieldmark-data/cache"
realpath "$HOME/fieldmark-data/"*
id -u
id -g
openssl rand -hex 24
```

Use the last line of output as a private password. The container defaults to UID and GID 1000. Set **PUID** and **PGID** to the numeric IDs of an account with the required access. The mount list covers all persistent storage. Temporary data uses memory.

## Deploy with Dockhand

1. Select the environment where you built the image. Confirm **Images** lists `fieldmarker:local`.
2. Open **Stacks → Create stack**, enter `fieldmarker`, and paste [compose.yaml](compose.yaml) into the editor. Replace all six `/REPLACE/…` paths.
3. In the stack environment panel set **FIELDMARK_PASSWORD** to your generated password. Set **PUID** and **PGID** if needed. Optionally change **FIELD_PORT** from 8787.
4. Leave **Pull images** off. The YAML uses `pull_policy: never`. Deploy the stack and check the container logs for the listening message. If a folder fails the startup check, correct the host path or permissions.
5. The default binding is localhost on the server. From your computer, open a terminal and run the following command with your SSH account and server address. Keep the terminal open while using the app.

```sh
ssh -N -L 8787:127.0.0.1:8787 YOUR_USER@YOUR_SERVER
```

Open [Fieldmark](http://127.0.0.1:8787/) and sign in as **fieldmark** with the stack password. [Open the downloader](http://127.0.0.1:8787/downloader/) or choose **Map → Open downloader**. If you changed the port, update the tunnel's destination port too.

For direct access through a private VPN, set **BIND_IP** to the server's VPN IPv4 address and open that address on the published port. The app uses HTTP Basic authentication. Use the SSH tunnel, an encrypted VPN or an HTTPS reverse proxy that preserves the original Host header, including the port. Serve the app at the root of its own hostname. Keep it off the public internet.

## Updates and troubleshooting

- **Update** — Save your workspace. In the cloned folder run `git pull --ff-only` and `sh build.sh`. In Dockhand recreate the container with **Pull images** off. A restart alone keeps the old image.
- **Image missing** — Verify the tag and Docker environment. You can also manage the stack through Compose directly. Edit the same six paths, export `FIELDMARK_PASSWORD` in your shell and run `docker compose up -d --pull never`.
- **File picker** — Browse the mounted server folders. Choose **Import GPS → Upload recordings** or **Map → Upload maps** to transfer files from the browser. Existing filenames are skipped and the existing copy is selected. A desktop workspace referencing Windows drive letters cannot be opened directly on Ubuntu.
- **Custom maps** — Put local archives under `/maps`. For custom URLs set **ARCHIVE_HOSTS** to a comma-separated list of trusted HTTPS hostnames, including any redirect hosts. The built-in sources are already configured. Use a filesystem that supports hard links for map downloads.

## Upgrading from the four-mount configuration

Save your current work first. Create separate host folders for saves and cache, add the two new mounts from [compose.yaml](compose.yaml), and allow writes to `/tracks`. Keep `/photos` read only. The container checks all six mounts on startup. You can keep the existing Git build context in Dockhand. Enable **Build images** and leave **Pull images** off when redeploying.

Use **Files** to browse saves, tracks, maps, exports and cache. The trash icon permanently deletes the confirmed item, including all descendants for folders. Clear the active workspace first to release files in use. Original photo folders are excluded. Saved workspaces reference files by path, so deleting referenced maps or recordings affects future sessions.

Drag the dividers beside a panel or above or below a preview, filmstrip or timeline to resize it. Double-click a divider to reset it. Sizes are remembered by the browser.

## Match your first shoot

1. **Directory & output** — Choose your photo folder. The default output is `/metadataOut`. You can browse to another existing output folder. Neither folder may contain the other. Enable **Include subfolders** if needed.
2. **Library** — Check the photos and capture times. The filter starts on JPEG when available. Switch to **NEF** or **All images** to see other files.
3. **Map** — Select a local `.pmtiles` file or [download a map](#download-a-map). Click **Use selected map**.
4. **Tracking** — Choose the time zone the camera clock used, then click **Import GPS** and choose a matching mode below.
5. **Map review** — Check the blue route and photo pins. Turn on **Timeline** to inspect the timing. Use **Next issue** to find photos that need attention.
6. **Process** — Check the export count, mode and scope. The default scope follows the current filters.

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

The name at the top defaults to the selected photo folder. **Save** and autosave update one file in `/saves`. Changing the name saves a new copy. Name collisions get a numeric suffix. **Open workspace** lists saves, **Recovery** opens previous versions in `/cache/recovery`, and **Old exports** opens older workspaces from `/metadataOut`. **Clear Workspace** saves pending edits and releases the current session. Keep the original photos, recordings and map in place. Workspaces contain private paths and coordinates.

In **Process**, choose **All filtered photos**, **All selected photos** or **Entire directory**. The last option ignores library filters. Then choose what to include.

- **All** exports even unchanged or previously processed photos. An existing sidecar is copied verbatim when no edits apply.
- **New changes only** compares edits against the source until the first successful export of each photo, then against its last successful export in that workspace and output mode. Older workspaces start without export history.
- **Photos with GPS** includes existing and newly assigned locations.
- **Photos with an existing XMP sidecar** checks the source directory.

| Export mode | Files written |
| --- | --- |
| XMP only | Sidecars with all current edits, including edited capture times. |
| XMP + JPEG copies | JPEG copies with explicit time edits in EXIF and remaining edits in XMP. JPEGs without time edits are copied unchanged. Other formats are skipped. |

Exports use `YYYY-MM-DD HH-MM-SS - Workspace name`. Set `TZ` to an IANA time zone for local export times. The default is UTC. Wait for export to finish and check the report for errors. Earlier exports stay in place.

## Download a map

1. Open **Map → Open downloader** or visit `/downloader/`.
2. Choose a region, country or city. Drag inside the box to move it or drag its handles to resize. Use **Polygon** for an irregular area.
3. Select **Protomaps** for streets and buildings, **Mapterhorn** for elevation, or a custom PMTiles source. Try maximum zoom 15 for a small area or 10–12 for a large region.
4. Click **Estimate download**, review the size, then **Download map**. The default destination is `/maps`.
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
