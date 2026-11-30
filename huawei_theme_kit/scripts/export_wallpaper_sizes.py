#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
华为全系机型壁纸尺寸导出器。

输入一张高分辨率母版（竖版为主），自动输出华为全系主流分辨率的壁纸
（等比放大 + 居中安全区裁切）。覆盖：直板旗舰 / 折叠屏内外屏 / 小屏 / 平板。

用法：
  python3 scripts/export_wallpaper_sizes.py --master <母版图片> [--out 输出目录]
  python3 scripts/export_wallpaper_sizes.py --master m.png --sizes 1080x2340,2496x2224

尺寸-机型对照表内置（HUAWEI_SIZES），可用 --list 查看。
"""
import argparse
import glob
import json
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 华为主流机型分辨率（2023-2026 在售/近期机型）
HUAWEI_SIZES = [
    ("mate60_pro",      2772, 1344, "Mate 60 Pro"),
    ("pura90_pro",      2848, 1312, "Pura 90 Pro / Pura 70 Pro"),
    ("mate60",          2720, 1260, "Mate 60"),
    ("pura90",          2640, 1208, "Pura 90"),
    ("nova13_pro",      2776, 1224, "nova 13 Pro"),
    ("nova12",          2712, 1224, "nova 12"),
    ("nova11",          2664, 1200, "nova 11"),
    ("pocket2",         2790, 1188, "Pocket 2（折叠小屏）"),
    ("matex5_inner",    2496, 2224, "Mate X5（折叠屏内屏）"),
    ("matex5_outer",    2208, 2480, "Mate X5（折叠屏外屏）"),
    ("matex6_inner",    2496, 2224, "Mate X6（折叠屏内屏）"),
    ("畅享70",           1600,  720, "畅享 70（入门）"),
    ("matepad_pro12",   2800, 1840, "MatePad Pro 12.2（平板横屏）"),
    ("matepad_air",     3000, 1960, "MatePad Air（平板横屏）"),
    ("watch_gt5",        466,  466, "WATCH GT5（表盘方）"),
    ("watch_ultimate",   466,  466, "WATCH Ultimate（表盘方）"),
]


def export(master, w, h, out_path):
    """等比放大至完全覆盖目标，居中裁切（安全区偏上，主体中下不受影响）。"""
    im = Image.open(master).convert("RGB")
    sw, sh = im.size
    scale = max(w / sw, h / sh)
    nw, nh = max(w, int(sw * scale + 0.5)), max(h, int(sh * scale + 0.5))
    im = im.resize((nw, nh), Image.LANCZOS)
    # 水平居中、垂直偏上裁切（保留顶部留白给时间/通知）
    left = (nw - w) // 2
    top = max(0, min(int((nh - h) * 0.35), nh - h))
    im = im.crop((left, top, left + w, top + h))
    fmt = "JPEG"
    if out_path.endswith(".png"):
        fmt = "PNG"
    im.save(out_path, fmt, quality=92, optimize=True)
    return os.path.getsize(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--master", required=True, help="高分辨率母版图片")
    ap.add_argument("--out", default="output/deliver/wallpaper_sizes")
    ap.add_argument("--sizes", default="", help="逗号分隔 WxH，默认全表")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--png", action="store_true", help="输出 PNG（默认 JPEG）")
    args = ap.parse_args()

    if args.list:
        for key, w, h, label in HUAWEI_SIZES:
            print(f"{key:16s} {w}x{h}  {label}")
        return

    sizes = HUAWEI_SIZES
    if args.sizes:
        custom = []
        for s in args.sizes.split(","):
            w, h = s.lower().split("x")
            custom.append((f"custom_{w}x{h}", int(w), int(h), "自定义"))
        sizes = custom

    os.makedirs(args.out, exist_ok=True)
    manifest = []
    total = 0
    for key, w, h, label in sizes:
        ext = ".png" if args.png else ".jpg"
        out = os.path.join(args.out, f"{key}_{w}x{h}{ext}")
        size = export(args.master, w, h, out)
        manifest.append({"key": key, "label": label, "size": [w, h],
                         "file": out, "bytes": size})
        total += size
        print(f"  {key:16s} {w}x{h}  {size/1024:.0f}KB  {label}")
    json.dump(manifest, open(os.path.join(args.out, "manifest.json"), "w",
                             encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"共 {len(manifest)} 个尺寸，合计 {total/1e6:.1f}MB -> {args.out}")


if __name__ == "__main__":
    main()
