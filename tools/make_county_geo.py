#!/usr/bin/env python3
"""Convert the Census cartographic boundary file into the county map used by the dashboard.

Reads the U.S. Census Bureau cartographic boundary shapefile of U.S. counties
(cb_2023_us_county_5m.zip, public domain), keeps Florida (STATEFP 12, 67 counties),
projects it with a spherical Albers equal-area conic (standard parallels 24.0 and
31.5 degrees N, origin 24.0 N 84.0 W, the parameters of the Florida GDL Albers,
EPSG:3087), simplifies the outlines and writes SVG path data per county:

    python tools/make_county_geo.py --zip path/to/cb_2023_us_county_5m.zip
    python tools/make_county_geo.py --zip ... --out dashboard/geo/fl_counties.json

Download (not done by this script, so that the build never touches the network):
    https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_county_5m.zip
The zip is not committed (*.zip is git-ignored); its SHA-256 is recorded in
dashboard/geo/README.md and printed by this script.

Simplification keeps shared borders identical in both neighbouring counties: every
vertex where the set of counties that use it changes is kept, the outline is cut at
those vertices into runs, and each run is simplified once (Douglas-Peucker, run
direction fixed by its end points) and reused by both counties, so no gaps or
slivers open between counties. Islands smaller than --min-area (projected units
squared) are dropped, except the largest ring of each county.

Standard library only: the shapefile (.shp polygon records) and the attribute table
(.dbf) are parsed directly from the zip. Output is deterministic (sorted keys,
integer coordinates), so a rerun on the same zip gives a byte-identical file.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "dashboard" / "geo" / "fl_counties.json"
SOURCE_URL = "https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_county_5m.zip"
STATEFP = "12"

# Albers equal-area conic (sphere), Florida GDL parameters
LAT1, LAT2, LAT0, LON0 = 24.0, 31.5, 24.0, -84.0


def albers(lon: float, lat: float) -> tuple[float, float]:
    p1, p2, p0 = map(math.radians, (LAT1, LAT2, LAT0))
    n = (math.sin(p1) + math.sin(p2)) / 2
    c = math.cos(p1) ** 2 + 2 * n * math.sin(p1)
    rho0 = math.sqrt(c - 2 * n * math.sin(p0)) / n
    phi, lam = math.radians(lat), math.radians(lon - LON0)
    rho = math.sqrt(c - 2 * n * math.sin(phi)) / n
    theta = n * lam
    return rho * math.sin(theta), rho0 - rho * math.cos(theta)


# ------------------------------------------------------------------ shapefile
def read_dbf(data: bytes) -> list[dict[str, str]]:
    n_records, header_len, record_len = struct.unpack("<IHH", data[4:12])
    fields, pos = [], 32
    while data[pos] != 0x0D:
        name = data[pos:pos + 11].split(b"\x00")[0].decode("ascii")
        length = data[pos + 16]
        fields.append((name, length))
        pos += 32
    rows, pos = [], header_len
    for _ in range(n_records):
        rec = data[pos:pos + record_len]
        pos += record_len
        off, row = 1, {}                                  # byte 0 is the deletion flag
        for name, length in fields:
            row[name] = rec[off:off + length].decode("utf-8", "replace").strip()
            off += length
        rows.append(row)
    return rows


def read_shp_polygons(data: bytes) -> list[list[list[tuple[float, float]]]]:
    """Return one list of rings (lon, lat) per record, in file order."""
    out, pos = [], 100
    while pos < len(data):
        _, content_words = struct.unpack(">II", data[pos:pos + 8])
        pos += 8
        content = data[pos:pos + 2 * content_words]
        pos += 2 * content_words
        shape_type = struct.unpack("<i", content[:4])[0]
        if shape_type == 0:
            out.append([])
            continue
        if shape_type != 5:
            raise SystemExit(f"unexpected shape type {shape_type} (polygon = 5)")
        n_parts, n_points = struct.unpack("<ii", content[36:44])
        parts = list(struct.unpack(f"<{n_parts}i", content[44:44 + 4 * n_parts]))
        pts_off = 44 + 4 * n_parts
        pts = [struct.unpack("<2d", content[pts_off + 16 * i: pts_off + 16 * i + 16]) for i in range(n_points)]
        bounds = parts + [n_points]
        out.append([pts[bounds[i]:bounds[i + 1]] for i in range(n_parts)])
    return out


# ------------------------------------------------------------- simplification
def perp_dist(p, a, b) -> float:
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def douglas_peucker(pts: list[tuple[float, float]], tol: float) -> list[int]:
    keep = {0, len(pts) - 1}
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        best, idx = -1.0, None
        for k in range(i + 1, j):
            d = perp_dist(pts[k], pts[i], pts[j])
            if d > best:
                best, idx = d, k
        if idx is not None and best > tol:
            keep.add(idx)
            stack += [(i, idx), (idx, j)]
    return sorted(keep)


def ring_area(pts) -> float:
    return 0.5 * sum(pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1] for i in range(len(pts) - 1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", required=True, help="path to the downloaded cb_2023_us_county_5m.zip")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="output JSON (default dashboard/geo/fl_counties.json)")
    ap.add_argument("--width", type=float, default=1000.0, help="width of the projected drawing in SVG units")
    ap.add_argument("--tolerance", type=float, default=0.5, help="Douglas-Peucker tolerance in SVG units")
    ap.add_argument("--min-area", type=float, default=4.0, help="drop islands smaller than this (SVG units squared)")
    args = ap.parse_args()

    zpath = Path(args.zip)
    zip_sha = hashlib.sha256(zpath.read_bytes()).hexdigest()
    with zipfile.ZipFile(zpath) as z:
        names = {n.rsplit(".", 1)[-1].lower(): n for n in z.namelist() if n.count(".") == 1}
        shp, dbf = z.read(names["shp"]), z.read(names["dbf"])
    records, shapes = read_dbf(dbf), read_shp_polygons(shp)
    if len(records) != len(shapes):
        raise SystemExit("the .dbf and .shp record counts differ")

    fl = [(r, s) for r, s in zip(records, shapes) if r["STATEFP"] == STATEFP]
    if len(fl) != 67:
        raise SystemExit(f"expected 67 Florida counties, found {len(fl)}")

    # project; key shared vertices by their exact source coordinates
    counties = {}
    for rec, rings in fl:
        out_rings = []
        for ring in rings:
            pts = [(albers(lon, lat), (round(lon * 1e7), round(lat * 1e7))) for lon, lat in ring]
            if pts[0][1] == pts[-1][1]:
                pts = pts[:-1]
            out_rings.append(pts)
        counties[rec["COUNTYFP"]] = {"name": rec["NAME"], "rings": out_rings}

    # fit to the requested width (y grows downward in SVG)
    xs = [p[0][0] for c in counties.values() for r in c["rings"] for p in r]
    ys = [p[0][1] for c in counties.values() for r in c["rings"] for p in r]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    scale = args.width / (x1 - x0)
    height = math.ceil((y1 - y0) * scale)

    def to_svg(p):
        return ((p[0] - x0) * scale, (y1 - p[1]) * scale)

    users: dict[tuple[int, int], set[str]] = {}
    for fips, c in counties.items():
        for r in c["rings"]:
            for _, key in r:
                users.setdefault(key, set()).add(fips)

    cache: dict[tuple, list[tuple[int, int]]] = {}

    def simplify_run(run):
        keys = tuple(k for _, k in run)
        flip = keys[-1] < keys[0]
        canon = keys[::-1] if flip else keys
        if canon not in cache:
            pts = [to_svg(p) for p, _ in (run[::-1] if flip else run)]
            cache[canon] = [(round(pts[i][0]), round(pts[i][1])) for i in douglas_peucker(pts, args.tolerance)]
        kept = cache[canon]
        return kept[::-1] if flip else kept

    out = {}
    for fips in sorted(counties):
        c = counties[fips]
        rings_out = []
        for ring in c["rings"]:
            n = len(ring)
            sets = [frozenset(users[k]) for _, k in ring]
            fixed = [i for i in range(n) if sets[i] != sets[i - 1] or sets[i] != sets[(i + 1) % n] or len(sets[i]) > 2]
            if len(fixed) < 2:                                    # island or enclosed ring: fix two far-apart points
                far = max(range(n), key=lambda i: (ring[i][0][0] - ring[0][0][0]) ** 2 + (ring[i][0][1] - ring[0][0][1]) ** 2)
                fixed = sorted({0, far})
            pts: list[tuple[int, int]] = []
            for a, b in zip(fixed, fixed[1:] + [fixed[0] + n]):
                run = [ring[i % n] for i in range(a, b + 1)]
                seg = simplify_run(run)
                pts.extend(seg[:-1])
            dedup = [p for i, p in enumerate(pts) if p != pts[i - 1]] if pts else []
            if len(dedup) >= 3:
                rings_out.append(dedup)
        areas = [abs(ring_area(r + [r[0]])) for r in rings_out]
        biggest = max(range(len(rings_out)), key=lambda i: areas[i])
        kept = [r for i, r in enumerate(rings_out) if i == biggest or areas[i] >= args.min_area]
        d = "".join("M" + " L".join(f"{x} {y}" for x, y in r) + "Z" for r in kept)
        d = d.replace(" L", "L")
        ax = [p[0] for r in kept for p in r]
        ay = [p[1] for r in kept for p in r]
        out[fips] = {"name": c["name"], "d": d, "bbox": [min(ax), min(ay), max(ax), max(ay)]}

    doc = {
        "source": SOURCE_URL,
        "source_vintage": "2023 cartographic boundary file, 1:5,000,000",
        "source_sha256": zip_sha,
        "projection": f"Albers equal-area conic (sphere), lat_1={LAT1}, lat_2={LAT2}, lat_0={LAT0}, lon_0={LON0}; "
                      f"scaled to {args.width:g} units wide, y downward",
        "simplification": f"shared-border-preserving Douglas-Peucker, tolerance {args.tolerance:g} units; "
                          f"islands under {args.min_area:g} square units dropped",
        "viewBox": [0, 0, int(args.width), height],
        "counties": out,
    }
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"zip sha256 {zip_sha}")
    print(f"wrote {path} ({len(out)} counties, {len(text.encode()):,} bytes, viewBox 0 0 {int(args.width)} {height})")


if __name__ == "__main__":
    sys.exit(main())
