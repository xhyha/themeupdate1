#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
壁纸后处理：精确尺寸 + JPG 压缩（华为规范：静态壁纸 JPG < 3MB）。

用法：
  python3 scripts/postprocess_wallpapers.py
  python3 scripts/postprocess_wallpapers.py --input /root/ComfyUI/output/wallpapers

输出：
  output/deliver/wallpapers/*.jpg
"""
import argparse
import glob
import json
import os
from io import BytesIO

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_BYTES = 3 * 1024 * 1024


def fit(im, size):
    """等比放大/缩小并居中裁切到目标尺寸。"""
    tw, th = size
    w, h = im.size
    scale = max(tw / w, th / h)
    nw, nh = max(tw, int(round(w * scale))), max(th, int(round(h * scale)))
    im = im.resize((nw, nh), Image.LANCZOS)
    left = (nw - tw) // 2
    top = (nh - th) // 2
    return im.crop((left, top, left + tw, top + th))


def save_jpg_under(im, path, max_bytes=MAX_BYTES):
    im = im.convert("RGB")
    for q in (94, 92, 90, 88, 86, 84, 82, 80, 78, 76, 74, 72, 70, 66, 62):
        buf = BytesIO()
        im.save(buf, format="JPEG", quality=q, optimize=True, progressive=True,
                subsampling=1)
        if buf.tell() <= max_bytes or q == 62:
            with open(path, "wb") as f:
                f.write(buf.getvalue())
            return q, buf.tell()
    return 62, os.path.getsize(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/root/ComfyUI/output/wallpapers")
    ap.add_argument("--output", default=os.path.join(ROOT, "output", "deliver", "wallpapers"))
    args = ap.parse_args()

    os.makedirs(args.output, exist_ok=True)
    files = sorted(glob.glob(os.path.join(args.input, "*.png")))
    if not files:
        print(f"没有找到壁纸 PNG：{args.input}")
        return

    manifest = []
    for f in files:
        name = os.path.splitext(os.path.basename(f))[0]
        if "_native" in name:
            continue
        low = name.lower()
        if "desktop" in low or "3120" in low:
            size = (3120, 3120)
        elif "mobile" in low or "1080x2340" in low:
            size = (1080, 2340)
        else:
            continue
        im = Image.open(f).convert("RGB")
        out = fit(im, size)
        dst = os.path.join(args.output, name + ".jpg")
        q, nbytes = save_jpg_under(out, dst)
        manifest.append({"file": dst, "size": list(size), "quality": q,
                         "bytes": nbytes})
        print(f"  {name}: {size[0]}×{size[1]}  q={q}  {nbytes/1024/1024:.2f}MB")

    json.dump(manifest, open(os.path.join(args.output, "manifest.json"), "w",
                             encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"完成 {len(manifest)} 张 -> {args.output}")


if __name__ == "__main__":
    main()
