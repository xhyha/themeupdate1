#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量生成静态壁纸。

用法：
  python3 scripts/batch_wallpapers.py --all --kind desktop
  python3 scripts/batch_wallpapers.py --theme qinglv_sunrise --kind mobile
  python3 scripts/batch_wallpapers.py --all --kind both

desktop: 生成 1536² -> 4x 超分 -> 3120×3120（工作流内完成）
mobile : 生成 1088×2336 -> 1080×2340（工作流内完成）
之后再跑 postprocess_wallpapers.py 转 JPG 并压到 3MB 以内。
"""
import argparse
import copy
import json
import os
import sys
import time

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_client as cc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, "workflows", "api")

TEMPLATE = (
    "可爱萌系自走棋对战风格手机壁纸，满版全出血构图，画面完全铺满整个画布直到四边，没有边框，没有画框。\n"
    "主题：{theme}。{detail}\n"
    "构图：{layout}。色彩：{palette}。"
    "软糖质感 3D 渲染，Q 版三头身圆墩对战兽软萌可爱，奥术光效与金币点缀，"
    "细节丰富但不杂乱，电影级质感，超精细，8K。\n"
    "无文字，无字母，无水印，无边框，无画框，无四角圆角，无边缘留白。"
)


def find_nodes(prompt, class_type):
    return [k for k, v in prompt.items() if v.get("class_type") == class_type]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--theme", default="")
    ap.add_argument("--kind", choices=["desktop", "mobile", "both"], default="both")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--resume", action="store_true", default=True,
                    help="跳过清单中已成功的条目（默认开）")
    ap.add_argument("--force", action="store_true",
                    help="忽略清单，全部重跑")
    args = ap.parse_args()

    cfg = yaml.safe_load(open(os.path.join(ROOT, "prompts", "wallpapers.yaml"),
                              encoding="utf-8"))
    themes = cfg["themes"]
    if args.theme:
        themes = [t for t in themes if t["id"] == args.theme]
    if not args.all and not args.theme:
        print("请指定 --all 或 --theme <id>")
        return

    kinds = ["desktop", "mobile"] if args.kind == "both" else [args.kind]
    manifest_path = os.path.join(ROOT, "output", "wallpapers_manifest.json")
    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
    manifest = {}
    if os.path.exists(manifest_path):
        try:
            manifest = json.load(open(manifest_path, encoding="utf-8"))
        except Exception:
            manifest = {}

    for theme in themes:
        for kind in kinds:
            key = f"{theme['id']}_{kind}"
            if args.resume and not args.force and key in manifest \
                    and "error" not in manifest[key]:
                print(f"[skip] {key} 已完成（--force 重跑）")
                continue
            api_file = ("wallpaper_desktop.json" if kind == "desktop"
                        else "wallpaper_mobile.json")
            prompt = json.load(open(os.path.join(API, api_file), encoding="utf-8"))
            text = TEMPLATE.format(
                theme=theme["theme"], detail=theme["detail"],
                layout=cfg["layouts"][kind], palette=theme["palette"],
            )
            for nid in find_nodes(prompt, "TextEncodeQwenImage21"):
                prompt[nid]["inputs"]["prompt"] = text
                prompt[nid]["inputs"]["negative_prompt"] = " ".join(cfg["negative"].split())
            seed = args.seed if args.seed is not None else int(time.time() * 1000) % (2**48)
            for nid in find_nodes(prompt, "KSampler"):
                prompt[nid]["inputs"]["seed"] = seed
            saves = find_nodes(prompt, "SaveImage")
            # 桌面工作流有两个 SaveImage：原生尺寸 + 超分交付尺寸
            saves.sort(key=lambda x: int(x))
            for idx, nid in enumerate(saves):
                suffix = "_native" if len(saves) > 1 and idx == 0 else ""
                size = "3120" if kind == "desktop" else "1080x2340"
                prompt[nid]["inputs"]["filename_prefix"] = (
                    f"wallpapers/{theme['id']}_{kind}_{size}{suffix}")

            print(f"[{key}] {theme['theme']}")
            t0 = time.time()
            try:
                pid = cc.submit(prompt)
                item = cc.wait(pid, timeout=args.timeout)
                outs = cc.outputs(item)
                manifest[key] = {
                    "theme": theme["theme"],
                    "kind": kind,
                    "seed": seed,
                    "outputs": [p for p, _ in outs],
                    "seconds": round(time.time() - t0, 1),
                }
                print(f"  完成 {len(outs)} 个输出，{time.time()-t0:.1f}s")
            except Exception as e:
                print(f"  失败: {e}")
                manifest[key] = {"theme": theme["theme"], "kind": kind, "error": str(e)}
            json.dump(manifest, open(manifest_path, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)

    print("清单 ->", manifest_path)


if __name__ == "__main__":
    main()
