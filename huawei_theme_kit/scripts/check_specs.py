#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
华为主题素材规范自检（HarmonyOS 5/6）。

检查项：
  图标    PNG / 256×256 / 单边 256 / 背景不透明或分层成对 / 文件 < 1MB
  静态壁纸 JPG / 桌面 3120×3120、手机 1080×2340 / 单张 < 3MB / sRGB
  动态壁纸 MP4(H.264) / 1080×2340 / 25~60fps / ≤20s / ≤20MB

用法：
  python3 scripts/check_specs.py                 # 检查 output/deliver 下全部
  python3 scripts/check_specs.py --icons          # 只查图标
  python3 scripts/check_specs.py --wallpapers
  python3 scripts/check_specs.py --videos
  python3 scripts/check_specs.py --root /path     # 指定交付目录
  python3 scripts/check_specs.py --json           # 输出机器可读结果

返回码：0 = 全部通过；1 = 有不合格项。
"""
import argparse
import glob
import json
import os
import subprocess
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ICON_SIZE = (256, 256)
ICON_MAX_BYTES = 1 * 1024 * 1024
DESKTOP_SIZE = (3120, 3120)
MOBILE_SIZE = (1080, 2340)
WALL_MAX_BYTES = 3 * 1024 * 1024
VIDEO_SIZE = (1080, 2340)
VIDEO_MAX_BYTES = 20 * 1024 * 1024
VIDEO_MAX_SECONDS = 20.0
VIDEO_FPS_RANGE = (25.0, 60.0)


class Report:
    def __init__(self):
        self.rows = []

    def add(self, kind, name, ok, detail):
        self.rows.append({"kind": kind, "name": name, "ok": bool(ok), "detail": detail})

    def render(self):
        icon = {"ok": "\033[32m✓\033[0m", "bad": "\033[31m✗\033[0m"}
        total_bad = 0
        current = None
        for r in self.rows:
            if r["kind"] != current:
                current = r["kind"]
                print(f"\n== {current} ==")
            mark = icon["ok"] if r["ok"] else icon["bad"]
            if not r["ok"]:
                total_bad += 1
            print(f"  {mark} {r['name']}  {r['detail']}")
        print(f"\n合计 {len(self.rows)} 项，不合格 {total_bad} 项")
        return total_bad


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f}{unit}" if unit != "B" else f"{int(n)}B"
        n /= 1024.0


def probe_video(path):
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height,r_frame_rate,pix_fmt",
        "-show_entries", "format=duration,size",
        "-of", "json", path,
    ]
    out = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if out.returncode != 0:
        raise RuntimeError(out.stdout.decode("utf-8", "ignore")[-500:])
    d = json.loads(out.stdout.decode("utf-8", "ignore"))
    st = d["streams"][0]
    num, den = st["r_frame_rate"].split("/")
    fps = float(num) / float(den or 1)
    return {
        "codec": st.get("codec_name"),
        "width": st.get("width"),
        "height": st.get("height"),
        "pix_fmt": st.get("pix_fmt"),
        "fps": round(fps, 3),
        "duration": round(float(d["format"].get("duration") or 0), 3),
        "bytes": int(d["format"].get("size") or 0),
    }


# ------------------------------------------------------------------ 图标
def check_icons(report, root):
    base = os.path.join(root, "icons")
    flat = os.path.join(base, "256")
    layered = os.path.join(base, "layered")

    files = sorted(glob.glob(os.path.join(flat, "*.png")))
    if not files:
        report.add("图标", flat, False, "目录不存在或为空")
        return

    for f in files:
        name = os.path.basename(f)
        problems = []
        try:
            im = Image.open(f)
        except Exception as e:
            report.add("图标", name, False, f"无法打开: {e}")
            continue
        if im.format != "PNG":
            problems.append(f"格式 {im.format}")
        if im.size != ICON_SIZE:
            problems.append(f"尺寸 {im.size[0]}×{im.size[1]}")
        size = os.path.getsize(f)
        if size > ICON_MAX_BYTES:
            problems.append(f"体积 {human(size)}")

        detail = (f"PNG {im.size[0]}×{im.size[1]} {human(size)}"
                  if not problems else "；".join(problems))
        report.add("图标", name, not problems, detail)

    # 分层成对检查
    if os.path.isdir(layered):
        fgs = sorted(glob.glob(os.path.join(layered, "*_fg.png")))
        bgs = sorted(glob.glob(os.path.join(layered, "*_bg.png")))
        ids_fg = {os.path.basename(x)[:-7] for x in fgs}
        ids_bg = {os.path.basename(x)[:-7] for x in bgs}
        missing = sorted(ids_fg ^ ids_bg)
        if missing:
            report.add("图标分层", "配对", False, "缺少配对: " + ", ".join(missing[:10]))
        elif fgs:
            report.add("图标分层", "配对", True, f"{len(fgs)} 组前景/背景")
        for f in fgs:
            try:
                im = Image.open(f)
            except Exception as e:
                report.add("图标分层", os.path.basename(f), False, f"无法打开: {e}")
                continue
            ok = im.mode == "RGBA" and im.size == ICON_SIZE
            detail = f"{im.mode} {im.size[0]}×{im.size[1]}"
            if not ok:
                detail = "前景层应为 256×256 RGBA，实际 " + detail
            report.add("图标分层", os.path.basename(f), ok, detail)


# ------------------------------------------------------------------ 壁纸
def check_wallpapers(report, root):
    base = os.path.join(root, "wallpapers")
    files = sorted(glob.glob(os.path.join(base, "*.jpg")))
    if not files:
        report.add("静态壁纸", base, False, "目录不存在或为空")
        return

    for f in files:
        name = os.path.basename(f)
        problems = []
        try:
            im = Image.open(f)
        except Exception as e:
            report.add("静态壁纸", name, False, f"无法打开: {e}")
            continue
        low = name.lower()
        if "desktop" in low or "3120" in low:
            want, label = DESKTOP_SIZE, "桌面"
        elif "mobile" in low or "1080x2340" in low:
            want, label = MOBILE_SIZE, "手机"
        else:
            want, label = None, "未知"
            problems.append("文件名无法判断类型（需含 desktop/mobile）")
        if want and im.size != want:
            problems.append(f"{label}应为 {want[0]}×{want[1]}，实际 {im.size[0]}×{im.size[1]}")
        size = os.path.getsize(f)
        if size > WALL_MAX_BYTES:
            problems.append(f"体积 {human(size)} > 3MB")
        if im.mode != "RGB":
            problems.append(f"色彩模式 {im.mode}（建议 RGB/sRGB）")

        detail = (f"{label} JPG {im.size[0]}×{im.size[1]} {human(size)}"
                  if not problems else "；".join(problems))
        report.add("静态壁纸", name, not problems, detail)


# ------------------------------------------------------------------ 视频
def check_videos(report, root):
    base = os.path.join(root, "live_wallpaper")
    files = sorted(glob.glob(os.path.join(base, "*.mp4")))
    if not files:
        report.add("动态壁纸", base, False, "目录不存在或为空")
        return

    for f in files:
        name = os.path.basename(f)
        if "_preview_" in name or name.startswith("preview_"):
            continue  # 预览视频不是交付物，不参与规范检查
        problems = []
        try:
            info = probe_video(f)
        except Exception as e:
            report.add("动态壁纸", name, False, f"ffprobe 失败: {e}")
            continue
        if info["width"] != VIDEO_SIZE[0] or info["height"] != VIDEO_SIZE[1]:
            problems.append(f"尺寸 {info['width']}×{info['height']}")
        if info["codec"] != "h264":
            problems.append(f"编码 {info['codec']}")
        fps = info["fps"]
        if not (VIDEO_FPS_RANGE[0] <= fps <= VIDEO_FPS_RANGE[1]):
            problems.append(f"帧率 {fps}")
        if info["duration"] > VIDEO_MAX_SECONDS:
            problems.append(f"时长 {info['duration']:.2f}s")
        if info["bytes"] > VIDEO_MAX_BYTES:
            problems.append(f"体积 {human(info['bytes'])}")

        detail = (f"H.264 {info['width']}×{info['height']} {fps}fps "
                  f"{info['duration']:.2f}s {human(info['bytes'])}"
                  if not problems else "；".join(problems))
        report.add("动态壁纸", name, not problems, detail)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.join(ROOT, "output", "deliver"))
    ap.add_argument("--icons", action="store_true")
    ap.add_argument("--wallpapers", action="store_true")
    ap.add_argument("--videos", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    only = args.icons or args.wallpapers or args.videos
    report = Report()

    if not only or args.icons:
        check_icons(report, args.root)
    if not only or args.wallpapers:
        check_wallpapers(report, args.root)
    if not only or args.videos:
        check_videos(report, args.root)

    if args.json:
        bad = sum(1 for r in report.rows if not r["ok"])
        print(json.dumps({"ok": bad == 0, "bad": bad, "items": report.rows},
                         ensure_ascii=False, indent=2))
    else:
        bad = report.render()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
