#!/usr/bin/env python3
"""Generate simplified monochrome world map data (source/MapData.mc) and
launcher icon (resources/drawables/launcher_icon.png) for instinct3solar45mm.

Map format:
  POLYLINES is a single ByteArray of encoded (x, y) vertices:
    x = round((lon + 180.0) / 360.0 * 254.0)   [0..254]
    y = round((90.0 - lat) / 180.0 * 254.0)    [0..254]
  The sentinel byte 0xFF (255) separates disconnected continent/island outlines.

Run from project root:
    python scripts/build_map.py
"""

import struct
import zlib
from pathlib import Path

# Simplified world continent & major island polylines as (lon, lat) lists.
# Carefully tuned to remain crisp and recognizable on a ~172x76 monochrome MIP canvas.
WORLD_POLYLINES = [
    # North & Central America
    [
        (-168, 66), (-160, 71), (-140, 70), (-125, 70), (-110, 68),
        (-95, 69), (-82, 66), (-79, 60), (-92, 57), (-79, 51),
        (-65, 58), (-56, 52), (-61, 46), (-70, 42), (-76, 36),
        (-81, 25), (-83, 29), (-97, 26), (-95, 19), (-87, 21),
        (-83, 14), (-80, 9), (-78, 8),
        (-84, 10), (-92, 15), (-105, 20), (-110, 24), (-115, 32),
        (-122, 37), (-125, 48), (-136, 57), (-150, 60), (-162, 55),
        (-168, 66),
    ],
    # Greenland
    [
        (-44, 60), (-53, 66), (-60, 76), (-48, 82), (-25, 81),
        (-19, 73), (-28, 66), (-44, 60),
    ],
    # Cuba / Caribbean hint
    [(-84, 22), (-74, 20)],
    # South America
    [
        (-78, 8), (-71, 11), (-62, 10), (-50, 1), (-35, -6),
        (-39, -15), (-42, -23), (-53, -34), (-64, -41), (-67, -54),
        (-73, -53), (-73, -38), (-71, -18), (-81, -5), (-78, 8),
    ],
    # Europe + Scandinavia
    [
        (-9, 37), (-9, 43), (-1, 48), (4, 52), (9, 56),
        (11, 59), (5, 62), (14, 68), (28, 70), (31, 66),
        (21, 61), (27, 60), (19, 55), (14, 54), (24, 56),
        # continues east along northern Eurasia
        (38, 66), (55, 69), (75, 73), (105, 76), (135, 73),
        (170, 67), (178, 65), (160, 56), (142, 54), (135, 44),
        (129, 35), (122, 39), (122, 31), (114, 22), (108, 17),
        (109, 11), (101, 14), (103, 2), (98, 16), (90, 22),
        (80, 14), (77, 8), (72, 21), (66, 25), (56, 27),
        (50, 29), (59, 22), (51, 14), (43, 12), (38, 22),
        (35, 31), (36, 36), (27, 37), (26, 41), (40, 42),
        (31, 46), (28, 41), (22, 38), (19, 42), (13, 45),
        (16, 40), (12, 42), (6, 44), (3, 42), (-5, 36), (-9, 37),
    ],
    # UK & Ireland
    [(-5, 50), (-3, 55), (-5, 58), (1, 53), (1, 51), (-5, 50)],
    [(-10, 52), (-6, 55), (-9, 54), (-10, 52)],
    # Iceland
    [(-24, 64), (-14, 65), (-19, 66), (-24, 64)],
    # Africa
    [
        (-6, 35), (10, 37), (15, 32), (32, 31), (37, 22),
        (43, 12), (51, 11), (42, -2), (40, -14), (35, -25),
        (28, -33), (18, -34), (14, -22), (12, -6), (9, 4),
        (-2, 5), (-12, 7), (-17, 15), (-14, 24), (-6, 35),
    ],
    # Madagascar
    [(44, -25), (49, -13), (50, -18), (46, -25), (44, -25)],
    # Japan
    [(130, 31), (136, 35), (141, 38), (145, 44), (140, 41), (133, 35), (130, 31)],
    # Sumatra / Java
    [(95, 5), (105, -6), (116, -8)],
    # Borneo
    [(109, 1), (117, 6), (118, 0), (112, -3), (109, 1)],
    # Philippines
    [(121, 18), (126, 8), (123, 7)],
    # Australia
    [
        (114, -22), (122, -18), (131, -12), (136, -13), (143, -11),
        (149, -20), (153, -28), (150, -37), (141, -38), (130, -32),
        (115, -34), (114, -22),
    ],
    # Tasmania
    [(145, -41), (148, -41), (147, -43), (145, -41)],
    # New Zealand
    [(173, -35), (178, -38), (174, -41)],
    [(173, -41), (167, -46), (171, -45)],
    # Antarctica (simplified northern rim)
    [
        (-180, -72), (-150, -75), (-120, -72), (-90, -72), (-62, -65),
        (-30, -73), (0, -70), (30, -70), (60, -68), (90, -67),
        (120, -67), (150, -69), (180, -72),
    ],
]


def encode_lon_lat(lon: float, lat: float) -> tuple[int, int]:
    x = max(0, min(254, int(round((lon + 180.0) / 360.0 * 254.0))))
    y = max(0, min(254, int(round((90.0 - lat) / 180.0 * 254.0))))
    return x, y


def render_ascii_preview(polylines, width: int = 86, height: int = 34) -> str:
    grid = [[" " for _ in range(width)] for _ in range(height)]

    def plot_line(x0, y0, x1, y1):
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            if 0 <= x0 < width and 0 <= y0 < height:
                grid[y0][x0] = "#"
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy

    for poly in polylines:
        for (lon0, lat0), (lon1, lat1) in zip(poly, poly[1:]):
            x0 = int(round((lon0 + 180.0) / 360.0 * (width - 1)))
            y0 = int(round((90.0 - lat0) / 180.0 * (height - 1)))
            x1 = int(round((lon1 + 180.0) / 360.0 * (width - 1)))
            y1 = int(round((90.0 - lat1) / 180.0 * (height - 1)))
            plot_line(x0, y0, x1, y1)

    border = "+" + "-" * width + "+"
    lines = [border] + ["|" + "".join(row) + "|" for row in grid] + [border]
    return "\n".join(lines)


def generate_map_data(output_path: Path) -> None:
    encoded = []
    for idx, poly in enumerate(WORLD_POLYLINES):
        if idx > 0:
            encoded.append(0xFF)
        for lon, lat in poly:
            x, y = encode_lon_lat(lon, lat)
            encoded.append(x)
            encoded.append(y)

    byte_lines = []
    for i in range(0, len(encoded), 16):
        chunk = encoded[i : i + 16]
        byte_lines.append("        " + ", ".join(f"0x{b:02X}" for b in chunk))
    body = ",\n".join(byte_lines)

    mc_source = f"""// AUTO-GENERATED by scripts/build_map.py - DO NOT EDIT BY HAND.
// Simplified equirectangular world map polylines for instinct3solar45mm.
//
// Format: ByteArray of (x, y) vertex pairs normalized to [0..254]:
//   x = round((lon + 180.0) / 360.0 * 254.0)
//   y = round((90.0 - lat) / 180.0 * 254.0)
// Value 0xFF (255) acts as a pen-up separator between polylines.

import Toybox.Lang;

module MapData {{

    const SCALE_MAX as Float = 254.0f;
    const PEN_UP as Number = 255;

    const POLYLINES as ByteArray = [
{body}
    ]b;
}}
"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(mc_source, encoding="utf-8")

    print(f"Generated {output_path}")
    print(f"  Polylines: {len(WORLD_POLYLINES)}")
    print(f"  Total bytes: {len(encoded)} bytes")
    print("\nASCII preview:")
    print(render_ascii_preview(WORLD_POLYLINES))


def write_launcher_icon(output_path: Path, size: int = 40) -> None:
    """Create a crisp 40x40 monochrome PNG globe + crosshair launcher icon (stdlib only)."""
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    r = size * 0.40

    rows = []
    for y in range(size):
        row = bytearray([0])  # PNG filter type 0 (None)
        for x in range(size):
            dx = x - cx
            dy = y - cy
            dist = (dx * dx + dy * dy) ** 0.5
            white = False
            # Outer globe circle
            if abs(dist - r) <= 1.1:
                white = True
            # Equator line
            elif dist < r and abs(dy) <= 0.65:
                white = True
            # Meridian ellipse
            elif dist < r and abs(((dx / (r * 0.48)) ** 2 + (dy / r) ** 2) - 1.0) <= 0.14:
                white = True
            # Center pin dot
            elif dist <= 2.4:
                white = True
            val = 255 if white else 0
            row.extend([val, val, val])  # RGB
        rows.append(bytes(row))

    raw = b"".join(rows)

    def png_chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", zlib.compress(raw, level=9))
        + png_chunk(b"IEND", b"")
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(png)
    print(f"Generated {output_path} ({len(png)} bytes, {size}x{size} RGB PNG)")


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent
    generate_map_data(project_root / "source" / "MapData.mc")
    write_launcher_icon(project_root / "resources" / "drawables" / "launcher_icon.png")
