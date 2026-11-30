#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
元素后处理：母版（纯洋红背景）-> 透明 PNG。

复用图标管线的四角中值色 + 泛洪填充抠图。

用法：
  python3 scripts/postprocess_elements.py
  python3 scripts/postprocess_elements.py --max-side 800

输出：
  output/deliver/elements/<id>.png     透明 RGBA（内容紧致裁切 + 少量留边）
"""
import argparse
import glob
import json
import os

from PIL import Image, ImageDraw, ImageFilter
import numpy as np

# 复用图标管线
sys_path = os.path.dirname(os.path.abspath(__file__))
sys_path and None
import sys
sys.path.insert(0, sys_path)
from postprocess_icons import corner_color  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def dekey_magenta(im):
    """全局键掉残余绿幕（含暗部绿阴影）。HSV 色相约 106°~212°（绿→青）且
    饱和度足够判为绿幕；糖果配色（粉/红/黄/棕/紫）均不含该色相带。"""
    import numpy as np
    hsv = np.asarray(im.convert("RGB").convert("HSV")).astype(np.int16)
    rgba = np.asarray(im.convert("RGBA")).copy()
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    hue_hit = ((h >= 45) & (h <= 150))  # 63°~212°：黄绿到青色带（绿幕反光常偏黄绿）
    hit = hue_hit & (s > 60) & (v > 45)
    rgba[..., 3][hit] = 0
    # 软化边缘：对命中区膨胀 1px 后再整体收缩羽化，去掉半透明洋红晕
    hitmask = Image.fromarray((hit * 255).astype(np.uint8), "L")
    hitmask = hitmask.filter(ImageFilter.MaxFilter(3))
    hm = np.asarray(hitmask) > 0
    rgba[..., 3][hm] = 0
    out = Image.fromarray(rgba, "RGBA")
    a = out.split()[3].filter(ImageFilter.MinFilter(3))
    out.putalpha(a)
    return out


def cutout(img, tol=26):
    """四角取背景色，从四角泛洪填充，返回 RGBA。"""
    rgb = img.convert("RGB")
    bg = corner_color(rgb)
    sentinel = (255, 0, 255)
    work = rgb.copy()
    w, h = work.size
    for pt in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
               (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]:
        if work.getpixel(pt) != sentinel:
            try:
                ImageDraw.floodfill(work, pt, sentinel, thresh=tol * 3)
            except Exception:
                pass
    arr = np.asarray(work)
    mask = ~np.all(arr == np.array(sentinel, dtype=np.uint8), axis=2)
    alpha = Image.fromarray((mask * 255).astype(np.uint8), "L")
    # 收缩 1px + 轻羽化，去掉洋红残留与锯齿
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(
        ImageFilter.GaussianBlur(1.2))
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out, bg


def trim(im, pad=24, thresh=8):
    """按 alpha 紧致裁切，四周留 pad 像素。"""
    a = np.asarray(im.split()[3])
    ys, xs = np.where(a > thresh)
    if len(xs) == 0:
        return im
    x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad, im.size[0])
    y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad, im.size[1])
    return im.crop((x0, y0, x1, y1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/root/ComfyUI/output/elements/master")
    ap.add_argument("--output", default=os.path.join(ROOT, "output", "deliver",
                                                     "elements"))
    ap.add_argument("--max-side", type=int, default=800)
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.input, "*.png")))
    if not files:
        raise SystemExit(f"没有找到母版：{args.input}（先跑 batch_elements.py）")
    os.makedirs(args.output, exist_ok=True)

    manifest = []
    for f in files:
        name = os.path.splitext(os.path.basename(f))[0]
        im, bg = cutout(Image.open(f))
        im = dekey_magenta(im)
        im = trim(im)
        # 限长边
        scale = min(1.0, args.max_side / max(im.size))
        if scale < 1.0:
            im = im.resize((max(1, int(im.size[0] * scale)),
                            max(1, int(im.size[1] * scale))), Image.LANCZOS)
        dst = os.path.join(args.output, name + ".png")
        im.save(dst, optimize=True)
        coverage = float((np.asarray(im.split()[3]) > 8).mean())
        manifest.append({"id": name, "file": dst, "size": list(im.size),
                         "bg": list(bg), "coverage": round(coverage, 3),
                         "bytes": os.path.getsize(dst)})
        print(f"  {name}: {im.size[0]}×{im.size[1]}  "
              f"{os.path.getsize(dst)/1024:.0f}KB  覆盖率{coverage:.0%}")

    json.dump(manifest, open(os.path.join(args.output, "manifest.json"), "w",
                             encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"完成 {len(manifest)} 个 -> {args.output}")


if __name__ == "__main__":
    main()
