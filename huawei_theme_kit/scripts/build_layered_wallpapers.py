#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
分层壁纸合成：背景层（原生壁纸）+ 前景层（3D 元素簇，透明 PNG）+ 合成预览。

前景层布局（1080×2340）：
  - 右下大毛球（半出血，最有层次感）
  - 左下中毛球
  - 右上小毛球悬浮
  - 少量光斑点缀
  每个元素带模糊投影（画在前景层内），视差浮动时更真实。

用法：
  python3 scripts/build_layered_wallpapers.py                       # 全部配对主题
  python3 scripts/build_layered_wallpapers.py --themes qinglv_sunrise

输出（output/deliver/layered_wallpapers/）：
  <theme>_mobile_bg.png      背景层 1080×2340 RGB
  <theme>_mobile_fg.png      前景层 1080×2340 RGBA（元素簇）
  <theme>_mobile_merged.jpg  合成效果 JPG <3MB
"""
import argparse
import glob
import json
import os

import numpy as np
import yaml
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1080, 2340
COMFY_OUT = "/root/ComfyUI/output/wallpapers"


def latest_native(theme):
    """优先用 ComfyUI 原生 PNG（1088×2336），退回交付 JPG。"""
    hits = sorted(glob.glob(os.path.join(
        COMFY_OUT, f"{theme}_mobile_1080x2340_native_*.png")), key=os.path.getmtime)
    if hits:
        return Image.open(hits[-1]).convert("RGB")
    hits = sorted(glob.glob(os.path.join(
        ROOT, "output", "deliver", "wallpapers", f"{theme}_mobile_*.jpg")))
    if not hits:
        raise SystemExit(f"找不到 {theme} 的手机壁纸")
    return Image.open(hits[-1]).convert("RGB")


def load_element(eid):
    import glob
    hits = sorted(glob.glob(os.path.join(ROOT, "output", "deliver", "elements",
                                         f"{eid}*.png")))
    if not hits:
        raise SystemExit(f"缺少元素 {eid}（先跑 batch_elements.py）")
    return Image.open(hits[0]).convert("RGBA")


def paste_with_shadow(canvas, elem, center, size, shadow_alpha=90):
    """缩放元素 -> 画柔投影 -> 贴元素。返回实际内容底边（供布局参考）。"""
    e = elem.resize((size, int(size * elem.size[1] / elem.size[0])), Image.LANCZOS)
    x, y = center
    x = int(x - e.size[0] / 2)
    y = int(y - e.size[1] / 2)
    # 投影：alpha -> 偏移模糊 -> 半透明黑
    sh = e.split()[3].filter(ImageFilter.GaussianBlur(size * 0.06))
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow = Image.new("RGBA", e.size, (10, 14, 18, shadow_alpha))
    overlay.paste(shadow, (x + int(size * 0.04), y + int(size * 0.10)), sh)
    canvas.alpha_composite(overlay)
    canvas.alpha_composite(e, (x, y))
    return y + e.size[1]


def bokeh(canvas, rng, n=14):
    """细碎光斑点缀。"""
    d = ImageDraw.Draw(canvas, "RGBA")
    for _ in range(n):
        x, y = int(rng.integers(0, W)), int(rng.integers(int(H * 0.18), int(H * 0.62)))
        r = int(rng.integers(3, 9))
        a = int(rng.integers(36, 90))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 250, 235, a))


def compose_fg(eids, seed=7, style="cluster"):
    rng = np.random.default_rng(seed)
    fg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    elems = {e: load_element(e) for e in eids}

    if style == "cluster":
        # 右下大球半出血
        paste_with_shadow(fg, elems[eids[0]], (W - 120, H - 200), 430)
        # 左下中球
        paste_with_shadow(fg, elems[eids[1]], (110, H - 320), 300)
        # 右上小悬浮球
        paste_with_shadow(fg, elems[eids[2]], (W - 190, int(H * 0.24)), 170,
                          shadow_alpha=70)
    elif style == "arc":
        # 底边一排三球，大小起伏
        paste_with_shadow(fg, elems[eids[0]], (150, H - 260), 330)
        paste_with_shadow(fg, elems[eids[1]], (W // 2 + 40, H - 180), 420)
        paste_with_shadow(fg, elems[eids[2]], (W - 140, H - 340), 250)
        # 顶部一颗小云
        if "cloud_fluffy" in elems:
            paste_with_shadow(fg, elems["cloud_fluffy"],
                              (230, int(H * 0.20)), 200, shadow_alpha=60)

    bokeh(fg, rng)
    return fg


def save_jpg_under(im, path, max_bytes=3 * 1024 * 1024):
    im = im.convert("RGB")
    for q in (94, 92, 90, 88, 86, 84, 82, 80, 76, 72):
        buf = im.copy()
        buf.save(path, format="JPEG", quality=q, optimize=True,
                 progressive=True, subsampling=0)
        if os.path.getsize(path) <= max_bytes:
            return q
    return q


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--themes", default="")
    ap.add_argument("--styles", default="cluster,arc")
    args = ap.parse_args()

    cfg = yaml.safe_load(open(os.path.join(ROOT, "prompts", "elements.yaml"),
                              encoding="utf-8"))
    pairing = cfg["pairing"]
    themes = args.themes.split(",") if args.themes else list(pairing)
    styles = args.styles.split(",")

    out = os.path.join(ROOT, "output", "deliver", "layered_wallpapers")
    os.makedirs(out, exist_ok=True)

    manifest = []
    for theme in themes:
        if theme not in pairing:
            continue
        eids = pairing[theme]
        bg = latest_native(theme).resize((W, H), Image.LANCZOS)
        bg_path = os.path.join(out, f"{theme}_mobile_bg.png")
        bg.save(bg_path, optimize=True)
        for style in styles:
            fg = compose_fg(eids, seed=hash(theme) % 10000, style=style)
            suffix = "" if style == "cluster" else f"_{style}"
            fg_path = os.path.join(out, f"{theme}_mobile_fg{suffix}.png")
            fg.save(fg_path, optimize=True)
            merged = Image.alpha_composite(bg.convert("RGBA"), fg)
            merged_path = os.path.join(out, f"{theme}_mobile_merged{suffix}.jpg")
            q = save_jpg_under(merged, merged_path)
            manifest.append({
                "theme": theme, "style": style,
                "bg": bg_path, "fg": fg_path, "merged": merged_path,
                "quality": q, "bytes": os.path.getsize(merged_path),
            })
            print(f"  {theme} [{style}] fg {os.path.getsize(fg_path)/1024:.0f}KB"
                  f"  merged {os.path.getsize(merged_path)/1024/1024:.2f}MB q={q}")

    json.dump(manifest, open(os.path.join(out, "manifest.json"), "w",
                             encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"完成 {len(manifest)} 组 -> {out}")


if __name__ == "__main__":
    main()
