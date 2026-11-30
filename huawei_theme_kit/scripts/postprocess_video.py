#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
动态壁纸后处理：裁切 1080×2340、回文无缝循环、H.264 压缩到 20MB 以内。

华为规范：MP4 / H.264 / 1080×2340 / 25~60fps / ≤20s / ≤20MB。

用法：
  python3 scripts/postprocess_video.py                       # 处理最新一段原始视频
  python3 scripts/postprocess_video.py --input raw.mp4 --duration 18
  python3 scripts/postprocess_video.py --input dir --no-palindrome

输出：
  output/deliver/live_wallpaper/<name>_1080x2340.mp4    交付视频
  output/deliver/live_wallpaper/<name>_preview_720x1560.mp4  预览
"""
import argparse
import glob
import json
import os
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_INPUT = "/root/ComfyUI/output/video"


def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode != 0:
        raise RuntimeError(p.stdout.decode("utf-8", "ignore")[-1500:])
    return p.stdout.decode("utf-8", "ignore")


def probe(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-show_entries", "stream=width,height,r_frame_rate,nb_frames",
               "-show_entries", "format=duration,size",
               "-of", "json", path])
    import json as _j
    d = _j.loads(out)
    st = d["streams"][0]
    num, den = st["r_frame_rate"].split("/")
    fps = float(num) / float(den)
    return {
        "width": st["width"], "height": st["height"], "fps": round(fps, 3),
        "duration": float(d["format"].get("duration") or 0),
        "bytes": int(d["format"].get("size") or 0),
    }


def make_palindrome(src, dst):
    run(["ffmpeg", "-y", "-i", src,
         "-filter_complex",
         "[0:v]split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1[v]",
         "-map", "[v]", "-an", "-c:v", "libx264", "-crf", "14",
         "-preset", "veryfast", "-pix_fmt", "yuv420p", dst])


def encode(src, dst, size, fps, duration, crf, loop=True, extra_vf=None):
    w, h = size
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=increase,"
          f"crop={w}:{h},fps={fps},setsar=1")
    if extra_vf:
        vf += "," + extra_vf
    cmd = ["ffmpeg", "-y"]
    if loop:
        cmd += ["-stream_loop", "-1"]
    cmd += ["-i", src, "-t", str(duration), "-vf", vf, "-an",
            "-c:v", "libx264", "-preset", "slow", "-crf", str(crf),
            "-profile:v", "high", "-level", "5.1", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", "-g", str(int(fps * 2)), dst]
    run(cmd)
    return os.path.getsize(dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=DEFAULT_INPUT)
    ap.add_argument("--output", default=os.path.join(ROOT, "output", "deliver",
                                                    "live_wallpaper"))
    ap.add_argument("--duration", type=float, default=18.0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--size", default="1080x2340")
    ap.add_argument("--max-mb", type=float, default=20.0)
    ap.add_argument("--no-palindrome", action="store_true")
    ap.add_argument("--no-preview", action="store_true")
    args = ap.parse_args()

    src = args.input
    if os.path.isdir(src):
        vids = sorted(glob.glob(os.path.join(src, "**", "*.mp4"), recursive=True),
                      key=os.path.getmtime, reverse=True)
        vids = [v for v in vids if "deliver" not in v]
        if not vids:
            print(f"没有找到原始 MP4：{src}")
            return
        src = vids[0]
    if not os.path.isfile(src):
        print("输入不存在:", src)
        return

    size = tuple(int(x) for x in args.size.lower().split("x"))
    os.makedirs(args.output, exist_ok=True)
    name = os.path.splitext(os.path.basename(src))[0].strip("_")

    info = probe(src)
    print(f"原始: {info['width']}×{info['height']} {info['fps']}fps "
          f"{info['duration']:.2f}s {info['bytes']/1024/1024:.1f}MB")

    tmpdir = tempfile.mkdtemp(prefix="hwvideo_")
    loop_src = src
    if not args.no_palindrome:
        loop_src = os.path.join(tmpdir, "palindrome.mp4")
        make_palindrome(src, loop_src)
        print("  已生成回文循环片段")

    max_bytes = int(args.max_mb * 1024 * 1024)
    dst = os.path.join(args.output, f"{name}_{size[0]}x{size[1]}.mp4")
    crf = 22
    while True:
        n = encode(loop_src, dst, size, args.fps, args.duration, crf)
        print(f"  编码 crf={crf}: {n/1024/1024:.2f}MB")
        if n <= max_bytes or crf >= 32:
            break
        crf += 2

    out_info = probe(dst)
    manifest = {
        "source": src, "deliver": dst, "crf": crf, **out_info,
    }

    if not args.no_preview:
        prev = os.path.join(args.output, f"{name}_preview_720x1560.mp4")
        pc = 26
        while True:
            pn = encode(loop_src, prev, (720, 1560), args.fps,
                        min(args.duration, 15.0), pc, extra_vf=None)
            if pn <= 10 * 1024 * 1024 or pc >= 32:
                break
            pc += 2
        manifest["preview"] = prev
        manifest["preview_mb"] = round(pn / 1024 / 1024, 2)
        print(f"  预览: {pn/1024/1024:.2f}MB")

    mpath = os.path.join(args.output, "manifest.json")
    data = []
    if os.path.exists(mpath):
        try:
            data = json.load(open(mpath, encoding="utf-8"))
        except Exception:
            data = []
    data.append(manifest)
    json.dump(data, open(mpath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    mins, secs = divmod(out_info["duration"], 60)
    print(f"完成 -> {dst}")
    print(f"  {size[0]}×{size[1]}  {out_info['fps']}fps  "
          f"{int(mins)}分{secs:.1f}秒  {out_info['bytes']/1024/1024:.2f}MB  H.264")


if __name__ == "__main__":
    main()
