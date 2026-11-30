#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用 Wan2.2 5B TI2V 生成动态壁纸原始视频。

用法：
  # 先用静态壁纸做首帧，正式生成
  python3 scripts/batch_video.py --image output/deliver/wallpapers/qinglv_sunrise_desktop_3120.jpg

  # 快速预览（512×928 / 49 帧 / 12 步）
  python3 scripts/batch_video.py --image output/deliver/wallpapers/xxx.jpg --preview

之后用 scripts/postprocess_video.py 做 1080×2340、回文循环和 20MB 压缩。
"""
import argparse
import json
import os
import shutil
import sys
import time

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_client as cc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = {
    "5b": os.path.join(ROOT, "workflows", "api", "live_wallpaper_5b.json"),
    "14b": os.path.join(ROOT, "workflows", "api", "live_wallpaper_i2v.json"),
}
INPUT_DIR = os.environ.get("COMFY_INPUT", "/root/ComfyUI/input")

MOTION = (
    "东方美学动态壁纸循环动画。画面中的云雾缓缓流动，晨光在云层间明暗呼吸，"
    "山间薄雾贴地游走，光线柔和，镜头固定，节奏舒缓，画面稳定，无闪烁，无跳变，"
    "无文字，无水印。"
)

MOTION_TEMPLATE = (
    "东方美学动态壁纸循环动画。画面中的{subject}缓慢流动，{motion}，"
    "云雾缓缓游走，光线柔和呼吸，镜头固定，节奏舒缓，无缝循环，"
    "画面稳定，无闪烁，无跳变，无文字，无水印。"
)


def theme_motion(theme_id):
    """从 prompts/wallpapers.yaml 读取主题对应的运动提示词。"""
    path = os.path.join(ROOT, "prompts", "wallpapers.yaml")
    cfg = yaml.safe_load(open(path, encoding="utf-8"))
    for t in cfg["themes"]:
        if t["id"] == theme_id:
            m = t.get("motion") or {}
            if m.get("subject") and m.get("motion"):
                return MOTION_TEMPLATE.format(subject=m["subject"], motion=m["motion"])
            raise SystemExit(f"主题 {theme_id} 缺少 motion 字段")
    raise SystemExit(f"未找到主题 {theme_id}，可选: " +
                     ", ".join(t["id"] for t in cfg["themes"]))


def find(prompt, cls, idx=0):
    hits = [k for k, v in prompt.items() if v.get("class_type") == cls]
    return hits[idx] if len(hits) > idx else None


def stage_image(path):
    """把图片放进 ComfyUI/input，返回 LoadImage 可用的文件名。"""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    os.makedirs(INPUT_DIR, exist_ok=True)
    name = "theme_source_" + os.path.basename(path).replace(" ", "_")
    dst = os.path.join(INPUT_DIR, name)
    if os.path.abspath(path) != os.path.abspath(dst):
        shutil.copy2(path, dst)
    return name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True, help="首帧图片")
    ap.add_argument("--theme", default="",
                    help="主题 id，读取 wallpapers.yaml 的 motion 提示词")
    ap.add_argument("--prompt", default=MOTION)
    ap.add_argument("--width", type=int, default=704)
    ap.add_argument("--height", type=int, default=1280)
    ap.add_argument("--length", type=int, default=121, help="帧数，需 4n+1")
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--cfg", type=float, default=5.0)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--prefix", default="video/live_wallpaper_5b_raw")
    ap.add_argument("--model", choices=["5b", "14b"], default="5b",
                    help="5b=快速省显存；14b=质量更高（I2V 4步LoRA）")
    ap.add_argument("--preview", action="store_true",
                    help="512×928 / 49 帧 / 12 步的快速预览")
    ap.add_argument("--timeout", type=int, default=3600)
    args = ap.parse_args()

    if args.theme:
        args.prompt = theme_motion(args.theme)

    if args.preview:
        args.width, args.height = 512, 928
        args.length, args.steps = 49, 12
        args.prefix = "video/preview_5b"

    prompt = json.load(open(API[args.model], encoding="utf-8"))
    img = find(prompt, "LoadImage")
    ks = find(prompt, "KSampler") if args.model == "5b" else None
    if args.model == "5b":
        lat = find(prompt, "Wan22ImageToVideoLatent")
        prompt[lat]["inputs"].update(width=args.width, height=args.height,
                                     length=args.length, batch_size=1)
    else:
        # 14B I2V：尺寸写进 WanImageToVideo；条件已由该节点重写
        lat = find(prompt, "WanImageToVideo")[0]
        prompt[lat]["inputs"].update(width=args.width, height=args.height,
                                     length=args.length, batch_size=1)
    encs = [k for k, v in prompt.items() if v.get("class_type") == "CLIPTextEncode"]
    encs.sort(key=lambda x: int(x))
    save = find(prompt, "SaveVideo")

    prompt[img]["inputs"]["image"] = stage_image(args.image)
    prompt[lat]["inputs"].update(width=args.width, height=args.height,
                                 length=args.length, batch_size=1)
    prompt[encs[0]]["inputs"]["text"] = args.prompt
    if ks:
        prompt[ks]["inputs"].update(steps=args.steps, cfg=args.cfg)
        if args.seed is not None:
            prompt[ks]["inputs"]["seed"] = args.seed
    else:  # 14B：双段 KSamplerAdvanced
        for k in find(prompt, "KSamplerAdvanced"):
            if args.seed is not None:
                prompt[k]["inputs"]["noise_seed"] = args.seed
        prompt[k]["inputs"]["noise_seed"] = prompt[k]["inputs"].get("noise_seed", 0)
    prompt[save]["inputs"]["filename_prefix"] = args.prefix

    print(f"生成 {args.width}×{args.height} / {args.length} 帧 / {args.steps} 步")
    t0 = time.time()
    pid = cc.submit(prompt)
    item = cc.wait(pid, timeout=args.timeout)
    outs = cc.outputs(item)
    for p, _ in outs:
        print("  输出:", p)
    print(f"完成，用时 {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
