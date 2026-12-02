# -*- coding: utf-8 -*-
"""
gen_icon.py —— 生成程序图标（纯 Python，无需 Pillow）
------------------------------------------------------------------
输出 assets/icon.png（窗口图标）与 assets/icon.ico（exe 图标）。
图案：蓝色圆角方块 + 三根白色柱状条 + 底线，象征体测数据统计。
"""
import os
import struct
import zlib

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

TOP = (0x3B, 0x7B, 0xF7)
BOTTOM = (0x1B, 0x4F, 0xC8)
SS = 4  # 超采样倍数


def _lerp(a, b, t):
    return int(a + (b - a) * t)


def render(size):
    """返回 size×size 的 RGBA 像素行（带抗锯齿）。"""
    n = size * SS
    # 画布：透明
    px = [[(0, 0, 0, 0)] * n for _ in range(n)]
    radius = n * 0.22
    for y in range(n):
        for x in range(n):
            # 圆角矩形判定
            cx = min(max(x, radius), n - radius)
            cy = min(max(y, radius), n - radius)
            dx, dy = x - cx, y - cy
            if dx * dx + dy * dy <= radius * radius:
                t = y / (n - 1)
                px[y][x] = (_lerp(TOP[0], BOTTOM[0], t),
                            _lerp(TOP[1], BOTTOM[1], t),
                            _lerp(TOP[2], BOTTOM[2], t), 255)

    # 白色柱状条（相对坐标）
    bars = [(0.24, 0.52, 0.38), (0.42, 0.36, 0.58), (0.60, 0.24, 0.50)]
    bar_w = n * 0.11
    for bx, by, bh in bars:
        x0, x1 = int(n * bx), int(n * bx + bar_w)
        y0, y1 = int(n * by), int(n * (by + bh))
        for y in range(y0, min(y1, n)):
            for x in range(x0, min(x1, n)):
                if 0 <= x < n and 0 <= y < n:
                    px[y][x] = (255, 255, 255, 255)
    # 底线
    ly0, ly1 = int(n * 0.80), int(n * 0.855)
    for y in range(ly0, min(ly1, n)):
        for x in range(int(n * 0.22), int(n * 0.78)):
            px[y][x] = (255, 255, 255, 255)

    # 下采样（盒式滤波）
    out = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            r = g = b = a = 0
            for dy in range(SS):
                for dx in range(SS):
                    pr, pg, pb, pa = px[y * SS + dy][x * SS + dx]
                    r += pr * pa
                    g += pg * pa
                    b += pb * pa
                    a += pa
            if a == 0:
                row += bytes((0, 0, 0, 0))
            else:
                row += bytes((r // a, g // a, b // a, a // (SS * SS)))
        out.append(bytes(row))
    return out


def write_png(path, size):
    rows = render(size)
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
           chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return png


def write_ico(path, sizes=(256, 128, 64, 48, 32, 16)):
    images = []
    for s in sizes:
        rows = render(s)
        raw = b"".join(b"\x00" + row for row in rows)

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data +
                    struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        ihdr = struct.pack(">IIBBBBB", s, s, 8, 6, 0, 0, 0)
        png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
               chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
        images.append((s, png))

    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    data = b""
    for s, png in images:
        w = 0 if s >= 256 else s
        h = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        data += png
    with open(path, "wb") as fh:
        fh.write(header + entries + data)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    png_path = os.path.join(OUT_DIR, "icon.png")
    ico_path = os.path.join(OUT_DIR, "icon.ico")
    write_png(png_path, 256)
    write_ico(ico_path)
    print("已生成：", png_path)
    print("已生成：", ico_path)


if __name__ == "__main__":
    main()
