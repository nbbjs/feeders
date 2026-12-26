#!/usr/bin/env python3
"""Generate Feeders icons from the delivered 1024px source (tools/Feeders-1024.png).

v0.1.4 之前这里是纯 Python 画「蓝方块 + 白三角」；2026-12-26 用户给了新版
图标素材包（渐变蓝底立体图标），改为从素材源图缩放出全套尺寸。
零第三方依赖：自己解 PNG（RGBA/RGB 8-bit）、区域平均缩放、再写 PNG，
所以在没装 Pillow 的构建机上也能跑。

产出
----
  package/app/ui/images/icon_{32..512}.png   飞牛按场景取图
  package/app/ui/images/icon-64.png / icon-256.png   中划线兼容
  package/ICON.PNG (64) / ICON_256.PNG (256) 安装器读的包图标
  web/public/favicon.png (64) / apple-touch-icon.png (192)
  static/favicon.png / apple-touch-icon.png  已构建前端产物同步更新（存在时）
"""
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "tools" / "Feeders-1024.png"
IMG_DIR = ROOT / "package" / "app" / "ui" / "images"
PKG = ROOT / "package"


def read_png(path):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"不是 PNG: {path}")
    pos = 8
    idat = b""
    w = h = bit = ctype = interlace = None
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, bit, ctype, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif tag == b"IDAT":
            idat += chunk
        elif tag == b"IEND":
            break
    if bit != 8 or interlace != 0 or ctype not in (2, 6):
        raise ValueError(f"只支持 8-bit 非隔行 RGB/RGBA PNG: bit={bit} ctype={ctype} interlace={interlace}")
    bpp = 4 if ctype == 6 else 3
    raw = zlib.decompress(idat)
    stride = w * bpp
    rows = []
    prev = bytearray(stride)
    off = 0
    for _ in range(h):
        f = raw[off]
        line = bytearray(raw[off + 1:off + 1 + stride])
        off += 1 + stride
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 1:
                line[i] = (line[i] + a) & 0xFF
            elif f == 2:
                line[i] = (line[i] + b) & 0xFF
            elif f == 3:
                line[i] = (line[i] + ((a + b) >> 1)) & 0xFF
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        rows.append(line)
        prev = line
    if bpp == 3:
        rgba = []
        for line in rows:
            out = bytearray(w * 4)
            for x in range(w):
                out[x * 4:x * 4 + 3] = line[x * 3:x * 3 + 3]
                out[x * 4 + 3] = 255
            rgba.append(out)
        return w, h, rgba
    return w, h, rows


def resize_rgba(w, h, rows, size):
    """区域平均缩放（alpha 预乘避免透明边缘发黑）。"""
    out = []
    sx = w / size
    sy = h / size
    for y in range(size):
        y0, y1 = y * sy, (y + 1) * sy
        iy0, iy1 = int(y0), min(int(y1 + 0.999999), h)
        row = bytearray(size * 4)
        for x in range(size):
            x0, x1 = x * sx, (x + 1) * sx
            ix0, ix1 = int(x0), min(int(x1 + 0.999999), w)
            r = g = b = a = wsum = 0.0
            for syi in range(iy0, iy1):
                wy = min(y1, syi + 1) - max(y0, syi)
                if wy <= 0:
                    continue
                line = rows[syi]
                for sxi in range(ix0, ix1):
                    wx = min(x1, sxi + 1) - max(x0, sxi)
                    if wx <= 0:
                        continue
                    wt = wx * wy
                    p = sxi * 4
                    pa = line[p + 3] / 255.0
                    r += line[p] * pa * wt
                    g += line[p + 1] * pa * wt
                    b += line[p + 2] * pa * wt
                    a += line[p + 3] * wt
                    wsum += wt
            if wsum == 0:
                continue
            a8 = max(0, min(255, round(a / wsum)))
            p = x * 4
            if a8 == 0:
                row[p:p + 4] = b"\x00\x00\x00\x00"
            else:
                aw = a / 255.0
                row[p] = max(0, min(255, round(r / aw)))
                row[p + 1] = max(0, min(255, round(g / aw)))
                row[p + 2] = max(0, min(255, round(b / aw)))
                row[p + 3] = a8
        out.append(row)
    return out


def write_png(path, w, h, rows):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)


def main():
    if not SRC.exists():
        raise SystemExit(f"找不到素材源图：{SRC}")
    w, h, rows = read_png(SRC)
    cache = {}

    def out(path, size):
        if size not in cache:
            cache[size] = resize_rgba(w, h, rows, size)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_png(path, size, size, cache[size])

    # UI 里 `images/icon_{0}.png` 的 9 个尺寸（与 MemoPad 同一套）
    for s in (32, 48, 64, 96, 128, 144, 192, 256, 512):
        out(IMG_DIR / f"icon_{s}.png", s)
    # fnOS 另外会按 `icon-64.png` / `icon-256.png`（中划线）取图标
    for s in (64, 256):
        out(IMG_DIR / f"icon-{s}.png", s)
    # fnOS desktop/package icons: 64px and 256px
    out(PKG / "ICON.PNG", 64)
    out(PKG / "ICON_256.PNG", 256)
    # 前端网页图标（public + 已构建 static）
    for base in (ROOT / "web" / "public", ROOT / "static"):
        if base.is_dir():
            out(base / "favicon.png", 64)
            out(base / "apple-touch-icon.png", 192)
    print("icons written")


if __name__ == "__main__":
    main()
