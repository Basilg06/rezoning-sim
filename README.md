# Rezone New York City

A 3D model of all five boroughs where you can change the zoning of any lot and see a stand-in building. Live at https://rezone.basil.place.

1.08 million buildings on 856,000 lots, 109 zoning districts. The browser loads the city in square blocks around the camera.

Build order, from `nyc/`, with Python 3.14 and the packages in the imports (numpy, scipy, shapely, geopandas, pyproj, pyarrow, Pillow):

1. For each borough (`BORO=MN`, `BX`, `BK`, `QN`, `SI`): `fetch.py lots|buildings|model|parts|filed`. For the photo: `fetch.py aerial 16`, `17`, `18`, `19` (19 covers Manhattan and Long Island City only). About 25 minutes and 4 GB, all kept in `nyc/cache/`.
2. For each borough: `lots.py`, then `shapes.py` (both under 2 minutes). Then `lots.py lines` once, for rail, roads and street names.
3. `lic.py`: the older, more detailed Long Island City model (`../build.py`, `../shapes.py`, `../colors.py`) as its own small borough, "LQ". Queens and Brooklyn leave those lots out.
4. `pack.py` (1 minute): blocks of lots and buildings, and `site/index.json`. It stops if a borough has lots without buildings.
5. `photo.py` (15 minutes): roofs and ground. `photo.py whole` remakes only the one big picture.
6. `subway.py` (10 seconds): lines and stations for the Subway checkbox, `site/subway.json`. `subway.py fetch` gets the MTA's latest first.
7. `deploy.py check` counts files and looks for missing blocks. `deploy.py "message"` uploads.

Every step works block by block (2,048 ft squares), so 5 GB of free memory is enough.

- `site/rules.js`: districts, from the Zoning Resolution, read 2026-12-22 and 23, section numbers at the top. `site/gen.js`: lot + district -> building. `site/app.js`: the page. `site/city.js`: materials, windows and photo. `site/stream.js`: which blocks to load, show and drop. `site/subway.js`: the subway overlay. `site/move.js`: the camera, with Google Maps' 3D controls (drag slides, Ctrl-drag or right-drag turns, the wheel and pinch go toward the pointer). Shift-drag picks an area instead of turning.
- The zoning legend and the map colors both come from `HUES` in `app.js`. The "today" mark on a tab also covers districts the list leaves out (`groupOf`).
- The loading screen (in `app.js`) counts what has really arrived, and opens once the blocks in front of the camera within 4,500 ft are up.
- Block sizes: 2,048, 4,096, 8,192 and 16,384 ft. Farther ones leave out small walls, small roofs and small buildings.
- `.bin` files are gzipped by `pack.py` and unpacked by the browser, because Cloudflare doesn't squeeze them on the way.
- Cloudflare's free plan allows 20,000 files per site, 25 MiB each. `deploy.py` refuses to go over.
- Address search asks NYC GeoSearch. It returns a tax lot number and a point; `ll` in `index.json` turns the point into feet.
- Changes are saved in the visitor's browser by lot number and block, so rebuilding the data keeps them.
- Tests in `nyc/test/`: `rules_test.cjs` (needs clipper-lib 6.4.2 saved beside it as `clipper.js`) tries every district on seven made-up lots; `real_lots_test.cjs` tries random ones on random real lots; `city_test.js`, `area_test.js`, `save_test.js`, `drop_test.js`, `subway_test.js`, `move_test.js` and `perf.js` run inside the page, at 1400 by 850 or so. Copy one into `site/`, eval it, delete the copy.

Known gaps:

- The aerial photo is 0.74 ft per pixel in Manhattan and Long Island City and 1.5 ft elsewhere.
- Wall colors outside Long Island City are mostly estimates; about 4% follow a material on record.
- The city's 3D model gives most houses flat tops.
- Left out: special districts, commercial overlays, bonuses, air rights, parking, flood rules, hills. Whether a lot qualifies for the "Near transit" option isn't checked.
- Underground subway lines are drawn at street level. Any track on a viaduct is drawn at the same height, 34 ft. Routes are the MTA's daytime ones.
- Zoning colors only show within about a mile of the camera. Not tried on a real phone.

This repository holds the code. The built city (about 1.4 GB) is too big for it, so `nyc/site/` won't run until you build the data as above. The first version, Long Island City only, is in `site/` and runs as it is from any local web server.

---

## The first version: Long Island City (`site/`)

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
