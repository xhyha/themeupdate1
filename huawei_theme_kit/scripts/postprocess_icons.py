#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
图标后处理：1024 母版 -> HarmonyOS 256×256 PNG（平铺 + 分层）。

用法：
  python3 scripts/postprocess_icons.py
  python3 scripts/postprocess_icons.py --margin 0.03 --no-layered
  python3 scripts/postprocess_icons.py --input /path/to/masters

输出：
  output/icons/1024/<id>.png            裁切后的 1024 预览
  output/icons/256/<id>.png             交付用 256×256 平铺图标
  output/icons/layered/<id>_fg.png      前景层（外部背景透明）
  output/icons/layered/<id>_bg.png      背景层（不透明纯色/微渐变）
  output/icons/contact_sheet.png        30 图标总览
"""
import argparse
import glob
import json
import os

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def corner_color(im, n=24):
    w, h = im.size
    patches = [
        im.crop((0, 0, n, n)), im.crop((w - n, 0, w, n)),
        im.crop((0, h - n, n, h)), im.crop((w - n, h - n, w, h)),
    ]
    px = np.concatenate([np.asarray(p).reshape(-1, 3) for p in patches], axis=0)
    return tuple(int(v) for v in np.median(px, axis=0))


def square_crop(im, bg, tol=20, margin=0.02):
    arr = np.asarray(im).astype(np.int16)
    diff = np.abs(arr - np.array(bg, dtype=np.int16)).max(axis=2)
    mask = diff > tol
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return im
    x0, x1 = xs.min(), xs.max()
    y0, y1 = ys.min(), ys.max()
    w, h = x1 - x0 + 1, y1 - y0 + 1
    side = int(max(w, h) * (1 + margin * 2))
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    box = (cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2)
    canvas = Image.new("RGB", (side, side), bg)
    canvas.paste(im.crop((max(box[0], 0), max(box[1], 0),
                          min(box[2], im.size[0]), min(box[3], im.size[1]))),
                 (max(-box[0], 0), max(-box[1], 0)))
    return canvas


def bg_layer(bg, size=256):
    """上下轻微渐变的背景层，避免死板纯色。"""
    top = tuple(min(255, int(c * 1.08 + 6)) for c in bg)
    bot = tuple(max(0, int(c * 0.86)) for c in bg)
    arr = np.zeros((size, size, 3), dtype=np.uint8)
    for y in range(size):
        t = y / (size - 1)
        arr[y, :, :] = [int(top[i] * (1 - t) + bot[i] * t) for i in range(3)]
    return Image.fromarray(arr, "RGB")


def fg_layer(img, bg, tol=26):
    """把与四角连通的背景抠成透明，得到前景层。"""
    rgb = img.convert("RGB")
    sentinel = (255, 0, 255)
    work = rgb.copy()
    w, h = work.size
    for pt in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        if work.getpixel(pt) != sentinel:
            ImageDraw.floodfill(work, pt, sentinel, thresh=tol * 3)
    arr = np.asarray(work)
    mask = ~np.all(arr == np.array(sentinel, dtype=np.uint8), axis=2)
    # 轻微收缩再羽化，避免锯齿与彩边
    from PIL import ImageFilter
    alpha = Image.fromarray((mask * 255).astype(np.uint8), "L")
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.6))
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/root/ComfyUI/output/icons/master")
    ap.add_argument("--output", default=os.path.join(ROOT, "output", "icons"))
    ap.add_argument("--margin", type=float, default=0.02)
    ap.add_argument("--tol", type=int, default=20)
    ap.add_argument("--no-layered", action="store_true")
    ap.add_argument("--sheet-cols", type=int, default=6)
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.input, "*.png")))
    files = [f for f in files if not os.path.basename(f).startswith(("_", "."))]
    if not files:
        print(f"没有找到母版 PNG：{args.input}\n请先运行 scripts/batch_icons.py")
        return

    out1024 = os.path.join(args.output, "1024")
    out256 = os.path.join(args.output, "256")
    outlayer = os.path.join(args.output, "layered")
    for d in (out1024, out256, outlayer):
        os.makedirs(d, exist_ok=True)

    manifest = []
    thumbs = []
    for f in files:
        name = os.path.splitext(os.path.basename(f))[0]
        im = Image.open(f).convert("RGB")
        bg = corner_color(im)
        sq = square_crop(im, bg, tol=args.tol, margin=args.margin)
        sq.save(os.path.join(out1024, name + ".png"), optimize=True)

        icon = sq.resize((256, 256), Image.LANCZOS)
        icon.save(os.path.join(out256, name + ".png"), optimize=True)
        thumbs.append(icon)

        entry = {"id": name, "source": f, "bg": bg}
        if not args.no_layered:
            bgim = bg_layer(bg, 256)
            fgim = fg_layer(icon, bg)
            bgim.save(os.path.join(outlayer, name + "_bg.png"), optimize=True)
            fgim.save(os.path.join(outlayer, name + "_fg.png"), optimize=True)
            entry["layered"] = [name + "_fg.png", name + "_bg.png"]
        manifest.append(entry)
        print(f"  {name}: 256×256  bg={bg}")

    # 总览图
    cols = args.sheet_cols
    rows = (len(thumbs) + cols - 1) // cols
    cell = 256
    pad = 16
    sheet = Image.new("RGB", (cols * cell + (cols + 1) * pad,
                              rows * cell + (rows + 1) * pad), (18, 20, 22))
    for i, t in enumerate(thumbs):
        r, c = divmod(i, cols)
        sheet.paste(t, (pad + c * (cell + pad), pad + r * (cell + pad)))
    sheet.save(os.path.join(args.output, "contact_sheet.png"), optimize=True)

    json.dump(manifest, open(os.path.join(args.output, "manifest.json"), "w",
                             encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"完成 {len(files)} 个图标 -> {out256}")


if __name__ == "__main__":
    main()
