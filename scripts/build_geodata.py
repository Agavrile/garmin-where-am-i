#!/usr/bin/env python3
"""Build real, memory-safe offline geographic datasets for Garmin Instinct 3 Solar 45mm.

Reads cached Natural Earth GeoJSON files from data_cache/:
  - countries_110m.geojson          (real world countries)
  - admin1_10m.geojson              (real ADM1 subdivisions WORLDWIDE, split per country!)
  - populated_places_10m.geojson    (ALL European settlements + major global cities + capitals)

Generates:
  - resources/json/jsonData.xml
  - resources/json/countries_meta.json  [iso, name, climate, minLon, maxLon, minLat, maxLat, capLon10, capLat10]
  - resources/json/world_polys_<k>.json
  - resources/json/adm1_<ISO>.json      (loaded on-demand ONLY for current country -> low RAM!)
  - resources/json/cities_<k>.json      [name, iso, adm1, lat1000, lon1000]  (no population bloat!)
  - source/GeoDataIndex.mc
"""

import json
import math
import shutil
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data_cache"
JSON_DIR = ROOT / "resources" / "json"

CHAR_MAP = str.maketrans({
    "ă": "a", "â": "a", "î": "i", "ș": "s", "ş": "s", "ț": "t", "ţ": "t",
    "Ă": "A", "Â": "A", "Î": "I", "Ș": "S", "Ş": "S", "Ț": "T", "Ţ": "T",
    "é": "e", "è": "e", "ê": "e", "ë": "e", "á": "a", "à": "a", "ä": "a",
    "å": "a", "ã": "a", "ó": "o", "ò": "o", "ö": "o", "ô": "o", "õ": "o",
    "ø": "o", "ú": "u", "ù": "u", "ü": "u", "û": "u", "í": "i", "ì": "i",
    "ï": "i", "ñ": "n", "ç": "c", "ž": "z", "š": "s", "č": "c", "ć": "c",
    "ł": "l", "ń": "n", "ś": "s", "ź": "z", "ż": "z", "ř": "r", "ě": "e",
    "ý": "y", "đ": "d", "ß": "ss", "æ": "ae", "œ": "oe",
    "É": "E", "È": "E", "Ê": "E", "Á": "A", "À": "A", "Ä": "A", "Å": "A",
    "Ó": "O", "Ö": "O", "Ô": "O", "Ø": "O", "Ú": "U", "Ü": "U", "Í": "I",
    "Ñ": "N", "Ç": "C", "Ž": "Z", "Š": "S", "Č": "C", "Ć": "C", "Ł": "L",
    "’": "'", "–": "-", "—": "-",
})


def clean_ascii(text: str, max_len: int = 24) -> str:
    if not text:
        return "Unknown"
    s = text.translate(CHAR_MAP).encode("ascii", "ignore").decode("ascii").strip()
    return (s or "Unknown")[:max_len]


def get_country_iso(props: dict) -> str:
    for key in ("ISO_A2_EH", "ISO_A2", "WB_A2", "iso_a2"):
        val = (props.get(key) or "").upper().strip()
        if val and val != "-99" and len(val) == 2:
            return val
    a3 = (props.get("ADM0_A3") or props.get("adm0_a3") or "XX").upper()
    if a3 == "FRA":
        return "FR"
    if a3 == "NOR":
        return "NO"
    if a3 == "KOS":
        return "XK"
    return a3[:2]


def perp_dist(pt, start, end) -> float:
    x, y = pt
    x1, y1 = start
    x2, y2 = end
    dx = x2 - x1
    dy = y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(x - x1, y - y1)
    t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def douglas_peucker(pts, tol: float):
    if len(pts) <= 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = True
    keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        lo, hi = stack.pop()
        if hi - lo <= 1:
            continue
        max_d = -1.0
        idx = lo
        for i in range(lo + 1, hi):
            d = perp_dist(pts[i], pts[lo], pts[hi])
            if d > max_d:
                max_d = d
                idx = i
        if max_d > tol:
            keep[idx] = True
            stack.append((lo, idx))
            stack.append((idx, hi))
    return [p for p, k in zip(pts, keep) if k]


def extract_rings(geom: dict):
    gtype = geom.get("type")
    coords = geom.get("coordinates") or []
    rings = []
    if gtype == "Polygon":
        if coords:
            rings.append([(p[0], p[1]) for p in coords[0]])
    elif gtype == "MultiPolygon":
        for poly in coords:
            if poly and poly[0]:
                rings.append([(p[0], p[1]) for p in poly[0]])
    return rings


def ring_area(ring) -> float:
    if len(ring) < 3:
        return 0.0
    s = 0.0
    for i in range(len(ring)):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % len(ring)]
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


def simplify_ring_to_flat_int(ring, tol: float, scale: float):
    simp = douglas_peucker(ring, tol)
    if len(simp) < 4:
        return None
    flat = []
    prev = None
    for lon, lat in simp:
        ix = int(round(lon * scale))
        iy = int(round(lat * scale))
        if (ix, iy) != prev:
            flat.append(ix)
            flat.append(iy)
            prev = (ix, iy)
    if len(flat) >= 6 and (flat[0] != flat[-2] or flat[1] != flat[-1]):
        flat.extend([flat[0], flat[1]])
    return flat if len(flat) >= 8 else None


def classify_climate(lat: float, lon: float, iso: str, subdiv: str = "") -> str:
    """Expanded Köppen-inspired compact climate labels for the 62x62 Instinct sub-window."""
    sub_l = (subdiv or "").lower()

    # Alpine / high-mountain regions worldwide
    alpine_keywords = (
        "alps", "tirol", "tyrol", "valais", "graub", "bern", "uri", "glarus",
        "savoie", "aosta", "trentino", "bolzano", "brasov", "prahova", "arges",
        "sibiu", "alba", "hunedoara", "harghita", "covasna", "suceava", "maramures",
        "carpath", "andorra", "pyren", "tatra", "rodopi", "smolyan", "blagoevgrad",
        "tibet", "xizang", "qinghai", "sikkim", "ladakh", "kashmir", "nepal",
        "bhutan", "colorado", "wyoming", "montana", "andes", "cusco", "puno",
    )
    if iso in ("CH", "NP", "BT", "KG", "TJ") or any(k in sub_l for k in alpine_keywords):
        return "ALPN"

    alat = abs(lat)

    # Polar / Ice cap & Tundra
    if iso in ("AQ", "GL") or alat >= 70:
        return "POLAR"
    if alat >= 65:
        return "TUND"

    # Hot desert belt
    desert_isos = {
        "EG", "LY", "DZ", "TN", "EH", "MR", "SA", "AE", "QA", "BH", "KW", "OM",
        "YE", "JO", "IQ", "IR", "IL", "NA", "BW", "TM", "AZ", "SD", "DJ",
    }
    if iso in desert_isos and 13 <= alat <= 38:
        return "DESRT"
    if iso == "AU" and 18 <= alat <= 32 and 118 <= lon <= 142:
        return "DESRT"
    if iso == "US" and 31 <= lat <= 37 and -118 <= lon <= -108:
        return "DESRT"

    # Semi-arid / Steppe
    steppe_isos = {"MN", "KZ", "UZ", "AF", "PK", "SY", "ML", "NE", "TD", "SO", "ER"}
    if iso in steppe_isos and 10 <= alat <= 50:
        return "STEP"

    # Tropical: rainforest, monsoon, savanna
    if alat < 10:
        return "TROP"
    if alat < 22:
        monsoon_isos = {"IN", "BD", "MM", "TH", "LA", "KH", "VN", "PH", "LK"}
        if iso in monsoon_isos:
            return "MONS"
        rainforest_isos = {"BR", "CO", "EC", "PE", "ID", "MY", "BN", "PG", "CD", "CG", "GA", "CM"}
        if iso in rainforest_isos:
            return "TROP"
        return "SAVN"

    # Boreal / Subarctic
    if alat >= 58:
        return "BORE"

    # Mediterranean
    med_isos = {"ES", "PT", "IT", "GR", "CY", "MT", "HR", "ME", "AL", "LB", "MA"}
    if iso in med_isos and alat < 46:
        return "MED"
    if iso == "TR" and lat < 39.5:
        return "MED"
    if iso == "ZA" and lat < -32 and lon < 22:
        return "MED"
    if iso == "US" and 32 <= lat <= 40 and lon < -118:
        return "MED"

    # Humid subtropical
    if 22 <= alat <= 35:
        if iso in ("US", "CN", "JP", "KR", "TW", "AR", "UY", "BR", "ZA", "AU"):
            return "HUM-S"

    # Temperate oceanic vs continental
    oceanic_isos = {"GB", "IE", "FR", "BE", "NL", "DK", "LU", "NO", "IS", "NZ"}
    if iso in oceanic_isos and lon < 14:
        return "T-OC"
    if iso == "CL" and lat < -38:
        return "T-OC"
    if iso == "US" and lat >= 41 and lon < -120:
        return "T-OC"

    return "T-C"


def write_json_compact(path: Path, obj) -> int:
    text = json.dumps(obj, separators=(",", ":"), ensure_ascii=True)
    path.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def main():
    if JSON_DIR.exists():
        shutil.rmtree(JSON_DIR)
    JSON_DIR.mkdir(parents=True, exist_ok=True)

    # 0. Pre-scan populated places to extract capitals (adm0cap == 1) per country ISO
    raw_places = json.load(open(CACHE / "populated_places_10m.geojson", encoding="utf-8"))["features"]
    capitals_by_iso = {}
    for feat in raw_places:
        props = feat["properties"]
        if props.get("adm0cap") == 1:
            iso = get_country_iso(props)
            lat = float(props.get("latitude") or 0.0)
            lon = float(props.get("longitude") or 0.0)
            pop = float(props.get("pop_max") or 0.0)
            # If duplicate capital entry, keep the higher-pop one
            if iso not in capitals_by_iso or pop > capitals_by_iso[iso][2]:
                capitals_by_iso[iso] = (lon, lat, pop)

    # 1. Load & process world countries (higher precision for crisp coastlines)
    raw_countries = json.load(open(CACHE / "countries_110m.geojson", encoding="utf-8"))["features"]
    countries_meta = []
    world_polys = []
    valid_isos = set()
    eu_isos = set()

    for feat in raw_countries:
        props = feat["properties"]
        iso = get_country_iso(props)
        name = clean_ascii(props.get("ADMIN") or props.get("NAME") or iso, 22)
        if props.get("CONTINENT") == "Europe":
            eu_isos.add(iso)

        rings = extract_rings(feat["geometry"])
        rings.sort(key=ring_area, reverse=True)
        kept_rings = []
        min_lon, max_lon, min_lat, max_lat = 180.0, -180.0, 90.0, -90.0

        for r in rings[:5]:
            area = ring_area(r)
            if kept_rings and area < 0.6:
                continue
            flat = simplify_ring_to_flat_int(r, tol=0.75, scale=1.0)
            if flat:
                kept_rings.append(flat)
                for j in range(0, len(flat), 2):
                    lo, la = flat[j], flat[j + 1]
                    min_lon = min(min_lon, lo)
                    max_lon = max(max_lon, lo)
                    min_lat = min(min_lat, la)
                    max_lat = max(max_lat, la)

        if not kept_rings:
            continue

        valid_isos.add(iso)
        cidx = len(countries_meta)
        mid_lat = (min_lat + max_lat) * 0.5
        mid_lon = (min_lon + max_lon) * 0.5
        climate = classify_climate(mid_lat, mid_lon, iso, name)

        # Capital coordinates scaled x10 (or -9999 if unknown e.g. Antarctica)
        if iso in capitals_by_iso:
            cap_lon10 = int(round(capitals_by_iso[iso][0] * 10.0))
            cap_lat10 = int(round(capitals_by_iso[iso][1] * 10.0))
        else:
            cap_lon10 = -9999
            cap_lat10 = -9999

        # [iso, name, climate, minLon, maxLon, minLat, maxLat, capLon10, capLat10]
        countries_meta.append([
            iso, name, climate,
            int(min_lon), int(max_lon), int(min_lat), int(max_lat),
            cap_lon10, cap_lat10,
        ])
        world_polys.append([cidx, kept_rings])

    WORLD_CHUNK_COUNT = 4
    chunk_size = math.ceil(len(world_polys) / WORLD_CHUNK_COUNT)
    world_chunk_ids = []
    for k in range(WORLD_CHUNK_COUNT):
        slice_data = world_polys[k * chunk_size : (k + 1) * chunk_size]
        rid = f"world_polys_{k}"
        sz = write_json_compact(JSON_DIR / f"{rid}.json", slice_data)
        world_chunk_ids.append(rid)
        print(f"  {rid}.json: {len(slice_data)} countries, {sz} bytes")

    meta_sz = write_json_compact(JSON_DIR / "countries_meta.json", countries_meta)
    caps_found = sum(1 for m in countries_meta if m[7] != -9999)
    print(f"  countries_meta.json: {len(countries_meta)} countries ({caps_found} w/ capitals), {meta_sz} bytes")

    # 2. Load & process ADM1 subdivisions WORLDWIDE (on-demand per country -> tiny RAM!)
    raw_adm1 = json.load(open(CACHE / "admin1_10m.geojson", encoding="utf-8"))["features"]
    adm1_by_iso = defaultdict(list)

    for feat in raw_adm1:
        props = feat["properties"]
        iso = get_country_iso(props)
        if iso not in valid_isos:
            continue
        rings = extract_rings(feat["geometry"])
        if not rings:
            continue
        rings.sort(key=ring_area, reverse=True)
        adm1_by_iso[iso].append((props, rings))

    adm1_ids = []
    for iso in sorted(adm1_by_iso.keys()):
        items = adm1_by_iso[iso]
        if len(items) < 1:
            continue

        # Adaptive cap & Douglas-Peucker tolerance so EVERY country stays <= ~12 KB
        if len(items) > 55:
            items.sort(key=lambda x: ring_area(x[1][0]), reverse=True)
            items = items[:55]

        # European countries get finer detail; very large countries get coarser tol to stay compact
        base_tol = 0.045 if iso in eu_isos else 0.14
        if len(items) > 35:
            base_tol *= 1.6
        if iso in ("RU", "CA", "US", "CN", "BR", "AU"):
            base_tol = max(base_tol, 0.35)

        def build_packed(tol_val, max_rings=1):
            out = []
            for props, rings in items:
                sub_name = clean_ascii(props.get("name") or props.get("name_en") or iso, 20)
                kept = []
                for r in rings[:max_rings]:
                    if kept and ring_area(r) < 0.25:
                        continue
                    flat = simplify_ring_to_flat_int(r, tol=tol_val, scale=100.0)
                    if flat:
                        kept.append(flat)
                if not kept:
                    continue
                sample_lat = kept[0][1] / 100.0
                sample_lon = kept[0][0] / 100.0
                clim = classify_climate(sample_lat, sample_lon, iso, sub_name)
                out.append([sub_name, clim, kept])
            return out

        packed = build_packed(base_tol, max_rings=2 if iso in eu_isos else 1)
        if not packed:
            continue

        rid = f"adm1_{iso}"
        sz = write_json_compact(JSON_DIR / f"{rid}.json", packed)

        # Iteratively simplify harder if needed to guarantee low heap usage
        attempt = 0
        while sz > 13500 and attempt < 4:
            attempt += 1
            base_tol *= 1.75
            packed = build_packed(base_tol, max_rings=1)
            if not packed:
                break
            sz = write_json_compact(JSON_DIR / f"{rid}.json", packed)

        if packed and sz <= 16000:
            adm1_ids.append(iso)
        else:
            (JSON_DIR / f"{rid}.json").unlink(missing_ok=True)

    print(f"  Generated {len(adm1_ids)} country ADM1 files worldwide (all <= 16 KB each)")

    # 3. Load & process ALL European settlements + top 600 major global cities (no population field!)
    eu_places = []
    world_places = []

    for feat in raw_places:
        props = feat["properties"]
        iso = get_country_iso(props)
        lat = float(props.get("latitude") or 0.0)
        lon = float(props.get("longitude") or 0.0)
        name = clean_ascii(props.get("nameascii") or props.get("name") or "", 18)
        if not name:
            continue
        adm1 = clean_ascii(props.get("adm1name") or "", 18)
        pop = float(props.get("pop_max") or 0.0)

        # Compact entry (NO population!): [name, iso, adm1, lat*1000, lon*1000]
        entry = [name, iso, adm1, int(round(lat * 1000)), int(round(lon * 1000))]
        if iso in eu_isos:
            if iso == "RU" and lon > 65:
                if pop > 200000:
                    world_places.append((pop, entry))
                continue
            eu_places.append(entry)
        else:
            world_places.append((pop, entry))

    world_places.sort(key=lambda x: x[0], reverse=True)
    global_top = [e for _, e in world_places[:600]]

    buckets_raw = []
    eu_west = [e for e in eu_places if e[4] < 10000]
    eu_cent = [e for e in eu_places if 10000 <= e[4] < 25000]
    eu_east = [e for e in eu_places if e[4] >= 25000]

    for grp in (eu_west, eu_cent, eu_east, global_top):
        grp.sort(key=lambda e: e[3])
        bsize = 180
        for i in range(0, len(grp), bsize):
            chunk = grp[i : i + bsize]
            if chunk:
                buckets_raw.append(chunk)

    city_bucket_meta = []
    for k, chunk in enumerate(buckets_raw):
        rid = f"cities_{k}"
        sz = write_json_compact(JSON_DIR / f"{rid}.json", chunk)
        min_la = min(e[3] for e in chunk)
        max_la = max(e[3] for e in chunk)
        min_lo = min(e[4] for e in chunk)
        max_lo = max(e[4] for e in chunk)
        city_bucket_meta.append([k, min_la, max_la, min_lo, max_lo])

    print(f"  Generated {len(buckets_raw)} settlement buckets ({len(eu_places)} EU + {len(global_top)} global = {len(eu_places)+len(global_top)} total)")

    # 4. Generate resources/json/jsonData.xml
    xml_lines = ['<jsonDataResources>']
    xml_lines.append('    <jsonData id="countries_meta" filename="countries_meta.json"/>')
    for rid in world_chunk_ids:
        xml_lines.append(f'    <jsonData id="{rid}" filename="{rid}.json"/>')
    for iso in adm1_ids:
        xml_lines.append(f'    <jsonData id="adm1_{iso}" filename="adm1_{iso}.json"/>')
    for k in range(len(buckets_raw)):
        xml_lines.append(f'    <jsonData id="cities_{k}" filename="cities_{k}.json"/>')
    xml_lines.append('</jsonDataResources>')
    (JSON_DIR / "jsonData.xml").write_text("\n".join(xml_lines) + "\n", encoding="utf-8")

    # 5. Generate source/GeoDataIndex.mc
    adm1_cases = "\n".join(
        f'        if (iso.equals("{iso}")) {{ return WatchUi.loadResource(Rez.JsonData.adm1_{iso}) as Array; }}'
        for iso in adm1_ids
    )
    world_cases = "\n".join(
        f'        if (chunk == {k}) {{ return WatchUi.loadResource(Rez.JsonData.world_polys_{k}) as Array; }}'
        for k in range(WORLD_CHUNK_COUNT)
    )
    city_cases = "\n".join(
        f'        if (bucket == {k}) {{ return WatchUi.loadResource(Rez.JsonData.cities_{k}) as Array; }}'
        for k in range(len(buckets_raw))
    )
    bucket_meta_mc = ",\n".join(
        f"        [{b[0]}, {b[1]}, {b[2]}, {b[3]}, {b[4]}]"
        for b in city_bucket_meta
    )

    mc = f"""// AUTO-GENERATED by scripts/build_geodata.py - DO NOT EDIT BY HAND.
// Dispatches WatchUi.loadResource() for on-demand JsonData chunks.

import Toybox.Lang;
import Toybox.WatchUi;

module GeoDataIndex {{

    const WORLD_CHUNK_COUNT as Number = {WORLD_CHUNK_COUNT};
    const CITY_BUCKET_COUNT as Number = {len(buckets_raw)};

    // [bucketIndex, minLat*1000, maxLat*1000, minLon*1000, maxLon*1000]
    const CITY_BUCKET_BOUNDS as Array<Array<Number>> = [
{bucket_meta_mc}
    ];

    function loadCountriesMeta() as Array {{
        return WatchUi.loadResource(Rez.JsonData.countries_meta) as Array;
    }}

    function loadWorldChunk(chunk as Number) as Array? {{
{world_cases}
        return null;
    }}

    function loadAdm1(iso as String) as Array? {{
{adm1_cases}
        return null;
    }}

    function loadCityBucket(bucket as Number) as Array? {{
{city_cases}
        return null;
    }}
}}
"""
    (ROOT / "source" / "GeoDataIndex.mc").write_text(mc, encoding="utf-8")
    print("Generated resources/json/jsonData.xml and source/GeoDataIndex.mc")


if __name__ == "__main__":
    main()
