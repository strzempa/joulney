"""Rasterise the app icon (rounded square + lightning bolt) to PNG without third-party libraries."""

import struct
import sys
import zlib
from pathlib import Path

BOLT = [(36, 8), (16, 36), (29, 36), (25, 56), (48, 26), (34, 26)]  # same as icons/icon.svg (64×64 grid)
BG, FG = (0x0B, 0x7A, 0x6E), (0xFF, 0xFF, 0xFF)


def inside(poly, x, y):
    c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1], strict=True):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def render(size, maskable=False):
    s = size / 64
    r = 0 if maskable else 14 * s
    pad = 0.12 if maskable else 0.0  # keep the bolt inside the maskable safe zone
    poly = [((x - 32) * (1 - 2 * pad) * s + size / 2, (y - 32) * (1 - 2 * pad) * s + size / 2) for x, y in BOLT]
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            cx, cy = x + 0.5, y + 0.5
            dx, dy = max(r - cx, cx - (size - r), 0), max(r - cy, cy - (size - r), 0)
            if r and dx * dx + dy * dy > r * r:
                row += b"\0\0\0\0"
                continue
            row += bytes(FG if inside(poly, cx, cy) else BG) + b"\xff"
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) + \
        chunk(b"IDAT", raw) + chunk(b"IEND", b"")


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "web/icons")
    out.mkdir(parents=True, exist_ok=True)
    (out / "icon-192.png").write_bytes(render(192))
    (out / "icon-512.png").write_bytes(render(512, maskable=True))
    print("icons written to", out)
