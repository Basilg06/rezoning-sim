# Rezone Manhattan and LIC

An interactive 3D zoning sandbox for Manhattan and Long Island City. The Manhattan and LIC application is in `nyc/site/` and is published at https://rezone.basil.place. The original LIC-only application is in `site/`.

Serve either site with a local static HTTP server. To publish the Manhattan and LIC build, run `npx wrangler@4 deploy` from the repository root. The included Wrangler configuration targets the custom domain.

Development caches and intermediate downloads are excluded. The Python data-generation scripts require the original input datasets and dependencies described in the project notes below.

---

# Rezone Long Island City

Click a lot, change its zoning, see a stand-in building.

- `fetch.py` downloads MapPLUTO lots and building footprints into `cache/`. `build.py` turns them into `site/data.json` (about 35 s).
- `site/rules.js`: district table from the Zoning Resolution, read 2026-12-22, section numbers at the top.
- `site/gen.js`: lot + district -> building and legal envelope. No drawing, so it runs in Node too.
- `site/app.js`, `site/index.html`: the 3D page. Preview with the `zoning-sandbox` entry in `.claude/launch.json`.
- `site/city.js`: draws the real city (walls with drawn windows, aerial photo on roofs and ground, night, zoning tint).
- Real shapes and colors, all cached in `cache/real/`, run in this order after `build.py`:
  - `aerial.py` (2024 aerial photo), `shapes.py` (3D model, map parts, footprints; replaces outdated ones; writes `shapes_plain.json`), `towers.py` (splits newer buildings that had one outline into base and tower -> `shapes.json`; outlines read by eye are in `tower_outlines.json`), `tiles.py` (writes `site/photo/`, lifts the photo's own shadows).
  - `tax_photos.py`, `tax_read.py` (1980s tax photo per lot); `street_index.py`, `street_photos.py`, `pose.py`, `street_read.py` (KartaView, used only where there is no tax photo).
  - `colors.py` picks one color and window style per building. By-eye colors go in `cache/real/hand.json`: `{"BIN or BBL": [style, "rrggbb"]}`. Then `pack.py` writes `site/city.json`.
  - Styles: 0 house, 1 walk-up, 2 brick mid/high-rise, 3 loft, 4 garage/warehouse, 5 glass wall (color is the glass), 6 window-wall tower, 7 masonry grid, 8 ribbon windows.
- Left out: special districts, overlays, bonuses, air rights, split lots.
- Merging: `merge` in `gen.js` joins touching lots and classes the outside edges again; `app.js` keeps a site under its first lot (`m` = added lots).
- Area rezoning (drag a box): `app.js` gives every lot in the box its own `ch` entry; `k: 1` means rezoned but today's building stays. The rule is `stays()`: landmarks, parks, real rail/tunnel/utility/government sites (`x` in `data.json`, from building classes U, T and Y; the land-use code also covers garages), and anything over 60% of the new floor area (my assumption).
- Each material in `city.js` needs its own `customProgramCacheKey`, or three.js shares one shader between different materials and roofs glitch.
- Page tests: `cache/area_test.js` and `area_test2.js`. Copy into `site/`, load the page near 10-51 Jackson Avenue, eval the file, then delete the copy. They click fixed spots, so a different camera can fail "click removes a lot".
- Tax and street photo readings agree only weakly (73 buildings, correlation .28 for lightness, .10 and .01 for hue), so street photos are used only without a tax photo.
- three.js Lambert materials get no `cameraPosition`; `city.js` passes its own (`uCam`).
- Tower reference photos and scripts: `cache/real/towers/`. Wikimedia allows about one photo per 12 s.

## Manhattan and LIC in one page (`nyc/`)

Going public at rezone.basil.place and on GitHub (Basilg06) at Basil's request. State on 2026-12-22: data joined, NOT yet tested, uploaded or pushed. `lic.py` moves the finished LIC model to the shared origin (`cache/lic.pkl`), after `../build.py`, `shapes.py` and `colors.py`; then `pack.py`, and `photo.py 0 lic` for just the LIC squares.
Left: test in the browser (`zoning-nyc` preview, port 8799), pick the opening view, add `wrangler.jsonc` and `deploy.py` like `../../zoning-web`, add a post to `../../basil-home/site/index.html`, then a repo with code only (no `cache/` or built data; commit as Basil with the GitHub noreply address).

### Manhattan test, 2026-12-22

A copy that loads the city in blocks around the camera, to see if all of NYC could work. Never published. Preview with the `zoning-nyc` entry (port 8799).

- Order: `fetch.py lots|buildings|model|parts|aerial Z`, `lots.py`, `shapes.py`, `pack.py`, `photo.py`. Each takes 10 to 75 s after the downloads.
- `site/stream.js` picks, loads and drops blocks (4 sizes, 2,048 to 16,384 ft); `site/city.js` keeps a moving window of aerial photo; `site/app.js` loads lots near the camera and saves each change with its block.
- Tests in `cache/`: `perf.js` (views, flight, slow line), `city_test.js`, `area_test.js`, `save_test.js`, `more_test.js`, `drop_test.js`. Copy into `site/`, eval in the page, delete the copy.
- Measured on Intel built-in graphics, not the NVIDIA card: 7 to 14 ms a frame at 1589x1575 pixels (one earlier run hit 27 at 3,500 ft), 11 to 13 ms while flying the island in 9 s, with a few hitches (worst 0.35 s) when memory was held to 60 MB. The desktop app's browser panel limits even an empty page to a few frames a second when its window is covered, so `perf.js` times the drawing directly. About 25 MB to open. Simulated 50 Mbps line: a new neighborhood fills in within 1 to 3 s. Memory limit works (220 MB, tried at 60).
- Site size: 65 MB buildings, 12 MB lots, 135 MB photo, 1,443 files.
- Known gaps: search knows one address per lot (Empire State Building is only "338 5 Avenue"); wall colors are mostly guesses (no tax photos read); zoning colors only show within about a mile of the camera; not tried on a real phone.

