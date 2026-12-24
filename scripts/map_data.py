# /// script
# requires-python = ">=3.11"
# dependencies = ["pyshp>=3", "shapely>=2", "numpy", "pillow"]
# ///
"""Rebuild the bundled offline atlas with `uv run scripts/map_data.py`.

Sources: Natural Earth (public domain) and GeoNames cities5000 (CC BY 4.0).
Pass a directory containing the source ZIP files to reuse a local download.
"""
import gzip
import json
import math
import sys
import tempfile
from pathlib import Path
from urllib.request import urlretrieve
from zipfile import ZipFile

import numpy as np
import shapefile
from PIL import Image, ImageFilter
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
ATLAS = ROOT / "static" / "atlas"
ATLAS.mkdir(exist_ok=True)
TEMP = tempfile.TemporaryDirectory()
CACHE = Path(sys.argv[1] if len(sys.argv) > 1 else TEMP.name)


def source(name, url):
    path = CACHE / f"{name}.zip"
    if not path.exists():
        urlretrieve(url, path)
    return path


def natural_earth(name, layer, kind="physical"):
    return shapefile.Reader(str(source(name,
        f"https://naturalearth.s3.amazonaws.com/10m_{kind}/ne_10m_{layer}.zip")))


def save(path, data):
    with gzip.open(path, "wt", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, separators=(",", ":"))


# Miller cylindrical projection; screen units are degrees at the equator.
def project(lat):
    return -math.degrees(math.asinh(math.tan(math.radians(lat * .8)))) / .8


def paths(layer, tolerance):
    # Separate islands and rivers so most paths can be culled at regional zooms.
    result = []
    for feature in layer.iterShapes():
        geom = shape(feature).simplify(tolerance, preserve_topology=False)
        for part in getattr(geom, "geoms", [geom]):
            if part.is_empty:
                continue
            left, bottom, right, top = part.bounds
            coords = part.exterior.coords if part.geom_type == "Polygon" else part.coords
            points = " ".join(f"{round(1000*x)},{round(1000*project(y))}" for x, y in coords)
            result.append([round(left, 3), round(project(top), 3), round(right, 3),
                           round(project(bottom), 3), "M" + points])
    return result


countries = [r for r in natural_earth("countries", "admin_0_countries", "cultural").iterRecords()
             if r.LABEL_X is not None and r.LABEL_Y is not None]
cities = list(natural_earth("capitals", "populated_places", "cultural").iterRecords())
labels = [[r.NAME, r.LABEL_X, r.LABEL_Y, max(r.MIN_LABEL, 7 if r.TINY >= 0 else 0)]
          for r in countries]
towns = [[r.NAME_EN or r.NAME, round(r.LONGITUDE, 3), round(r.LATITUDE, 3), r.MIN_ZOOM]
         for r in sorted(cities, key=lambda r: (r.MIN_ZOOM, -r.POP_MAX))]
ranges = []
for feature in natural_earth("ranges", "geography_regions_polys").iterShapeRecords():
    if feature.record.FEATURECLA == "Range/mtn":
        point = shape(feature.shape).representative_point()
        ranges.append([round(point.x, 3), round(point.y, 3), feature.record.MIN_LABEL])
save(ATLAS / "world.json.gz", {
    "land": paths(natural_earth("land", "land"), .029),
    "borders": paths(natural_earth("borders", "admin_0_boundary_lines_land", "cultural"), .012),
    "rivers": paths(natural_earth("rivers", "rivers_lake_centerlines"), .012),
    "lakes": paths(natural_earth("lakes", "lakes"), .009),
    "countries": sorted(labels, key=lambda label: label[3]), "towns": towns,
    "ranges": sorted(ranges, key=lambda r: r[2])
})

# Tint shaded relief, with a warmer ink on the plains and sage in the hills.
relief = source("hillshade", "https://naturalearth.s3.amazonaws.com/10m_raster/SR_HR.zip")
Image.MAX_IMAGE_PIXELS = None
with ZipFile(relief).open("SR_HR.tif") as tif:
    terrain = np.asarray(Image.open(tif))
yy = np.linspace(project(90), project(-90), terrain.shape[0])
rows = np.rint((90 + np.degrees(np.arctan(np.sinh(np.radians(yy * .8)))) / .8)
               * (terrain.shape[0] - 1) / 180).astype(int)
overview = Image.new("RGB", (4096, 2048))
for y in range(4):
    for x in range(8):
        tile = terrain[rows[y*2700:(y+1)*2700], x*2700:(x+1)*2700]
        light = tile.astype(np.float32) - 207
        slopes = Image.fromarray(np.clip(np.abs(light) * 15, 0, 255).astype(np.uint8))
        hills = np.asarray(slopes.filter(ImageFilter.GaussianBlur(5))) / np.float32(210)
        colors = [np.clip(base - hills * depth + light * .57, 0, 255).astype(np.uint8)
                  for base, depth in [(251, 74), (246, 40), (228, 54)]]
        image = Image.fromarray(np.stack(colors, axis=2))
        image.save(ATLAS / f"{x}-{y}.webp", quality=77)
        overview.paste(image.resize((512, 512)), (x*512, y*512))
overview.save(ATLAS / "relief.webp", quality=86)

# GeoNames is sorted by population here to put the most likely exact match first.
english = {str(r.GEONAMESID): r.NAME_EN for r in cities if r.NAME_EN}
regions = {r.ISO_A2_EH: r.NAME_EN for r in sorted(countries, key=lambda r: r.POP_EST)}
places = []
with ZipFile(source("cities5000", "https://download.geonames.org/export/dump/cities5000.zip")).open(
        "cities5000.txt") as file:
    for line in file:
        fields = line.decode().split("\t")
        if fields[7] == "PPLX":  # parts of cities
            continue
        local = fields[1]
        name = english.get(fields[0], local)
        names = list(dict.fromkeys([name, local, fields[2]]))
        if name.endswith(" City"):
            names.append(name[:-5])
        places.append([int(fields[14]), regions.get(fields[8], fields[8]),
                       round(float(fields[4]), 5), round(float(fields[5]), 5), *names])
save(ROOT / "backend" / "data" / "places.json.gz", [row[1:] for row in sorted(places, reverse=True)])
