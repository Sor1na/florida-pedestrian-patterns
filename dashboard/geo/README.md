# dashboard/geo/ — county outlines for the C2 map

`fl_counties.json` holds the 67 Florida counties as SVG path data, keyed by the three-digit county FIPS code (`"086"` = Miami-Dade). `dashboard/build_dashboard.py` reads this file and inlines it into `dashboard/index.html`, so building the dashboard needs no download.

| | |
|---|---|
| Source | U.S. Census Bureau, 2023 cartographic boundary file, counties, 1:5,000,000 (`cb_2023_us_county_5m.zip`) |
| URL | https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_county_5m.zip |
| Downloaded | 2026-12-06 |
| SHA-256 of the zip | `13b2bcdd81fee8476220793dd1023c4f1d2887945b5f66eef52afa98c99d2485` (2,987,117 bytes) |
| Licence | U.S. Government work, public domain |
| Kept | STATEFP 12 (Florida), 67 counties |
| Projection | Albers equal-area conic on the sphere, standard parallels 24.0 and 31.5 N, origin 24.0 N 84.0 W (the Florida GDL Albers parameters, EPSG:3087), scaled to 1000 units wide, y downward |
| Simplification | Douglas-Peucker, tolerance 0.5 units, run once per shared border so neighbouring counties keep identical edges; islands under 4 square units dropped (the largest ring of every county is always kept) |
| Size | about 27 KB |

The zip is not committed (`*.zip` is git-ignored). To regenerate the JSON:

```
curl -L -o cb_2023_us_county_5m.zip https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_county_5m.zip
sha256sum cb_2023_us_county_5m.zip          # compare with the value above
python tools/make_county_geo.py --zip cb_2023_us_county_5m.zip
```

The tool uses the Python standard library only and is deterministic: the same zip gives a byte-identical `fl_counties.json`. The JSON records the source URL, the vintage and the zip's SHA-256 itself, so the manifest of a dashboard build (`dashboard/data/build_manifest.json`) ties the map to this download.

The map is used to locate counties, not to compare them (design §3.1, §6.2): the ranked bars and the table beside it carry the comparison.
