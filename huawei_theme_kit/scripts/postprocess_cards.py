#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
百变卡片后处理：母版 -> 圆角透明 PNG（鸿蒙服务卡片样式）。

用法：
  python3 scripts/postprocess_cards.py

输出：
  output/deliver/cards/<id>.png      圆角透明 PNG
  output/deliver/cards/manifest.json
"""
import argparse
import glob
import json
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RADIUS_RATIO = 0.11  # 鸿蒙卡片圆角比例（相对短边）


def round_corners(im):
    """按短边比例加圆角透明边。"""
    w, h = im.size
    radius = int(min(w, h) * RADIUS_RATIO)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1],
                                           radius=radius, fill=255)
    out = im.convert("RGBA")
    out.putalpha(mask)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/root/ComfyUI/output/cards/master")
    ap.add_argument("--output", default=os.path.join(ROOT, "output", "deliver",
                                                     "cards"))
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.input, "*.png")))
    if not files:
        raise SystemExit(f"没有找到卡片母版：{args.input}（先跑 batch_cards.py）")
    os.makedirs(args.output, exist_ok=True)

    manifest = []
    for f in files:
        name = os.path.splitext(os.path.basename(f))[0]
        im = round_corners(Image.open(f))
        dst = os.path.join(args.output, name + ".png")
        im.save(dst, optimize=True)
        manifest.append({"id": name, "file": dst, "size": list(im.size),
                         "bytes": os.path.getsize(dst)})
        print(f"  {name}: {im.size[0]}×{im.size[1]}  {os.path.getsize(dst)/1024:.0f}KB")

    json.dump(manifest, open(os.path.join(args.output, "manifest.json"), "w",
                             encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"完成 {len(manifest)} 张卡片 -> {args.output}")


if __name__ == "__main__":
    main()
