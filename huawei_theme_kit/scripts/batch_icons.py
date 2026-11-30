#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量生成 30 个应用图标母版（1024×1024 PNG）。

用法：
  python3 scripts/batch_icons.py                # 全部 30 个，正式模型 25 步
  python3 scripts/batch_icons.py --turbo        # 用 Turbo 模型 8 步（快速预览）
  python3 scripts/batch_icons.py --only wechat,alipay --steps 12
  python3 scripts/batch_icons.py --limit 3      # 只跑前 3 个

生成的母版位于 ComfyUI/output/icons/master/，再用 postprocess_icons.py 输出 256×256。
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


def load_icons():
    with open(os.path.join(ROOT, "prompts", "icons.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def build_prompt(cfg, entry):
    palette = cfg["palettes"][entry.get("palette", "strawberry")]
    text = cfg["style"].format(app=entry["app"], motif=entry["motif"], palette=palette)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def find_node(prompt, class_type, occurrence=0):
    hits = [k for k, v in prompt.items() if v.get("class_type") == class_type]
    return hits[occurrence] if len(hits) > occurrence else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="逗号分隔的图标 id")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--steps", type=int, default=25)
    ap.add_argument("--seed", type=int, default=None, help="固定种子；默认每个图标随机")
    ap.add_argument("--turbo", action="store_true")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--resume", action="store_true", default=True,
                    help="跳过清单中已成功的条目（默认开）")
    ap.add_argument("--force", action="store_true",
                    help="忽略清单，全部重跑")
    args = ap.parse_args()

    cfg = load_icons()
    icons = cfg["icons"]
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        icons = [x for x in icons if x["id"] in wanted]
    if args.limit:
        icons = icons[: args.limit]

    api_file = "icon_master_turbo.json" if args.turbo else "icon_master.json"
    with open(os.path.join(API, api_file), encoding="utf-8") as f:
        base = json.load(f)

    manifest_path = os.path.join(ROOT, "output", "icons_manifest.json")
    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
    manifest = {}
    if os.path.exists(manifest_path):
        try:
            manifest = json.load(open(manifest_path, encoding="utf-8"))
        except Exception:
            manifest = {}

    print(f"共 {len(icons)} 个图标，模型={'Turbo' if args.turbo else 'Base'}，步数={args.steps}")
    for i, entry in enumerate(icons, 1):
        if args.resume and not args.force and \
                entry["id"] in manifest and "error" not in manifest[entry["id"]]:
            print(f"[{i}/{len(icons)}] {entry['id']} 已完成，跳过（--force 重跑）")
            continue
        prompt = copy.deepcopy(base)
        enc = find_node(prompt, "TextEncodeQwenImage21")
        ks = find_node(prompt, "KSampler")
        unet = find_node(prompt, "UNETLoader")
        save = find_node(prompt, "SaveImage")
        prompt[enc]["inputs"]["prompt"] = build_prompt(cfg, entry)
        prompt[enc]["inputs"]["negative_prompt"] = " ".join(cfg["negative"].split())
        prompt[ks]["inputs"]["steps"] = args.steps
        if args.seed is not None:
            prompt[ks]["inputs"]["seed"] = args.seed + i
        else:
            prompt[ks]["inputs"]["seed"] = int(time.time() * 1000) % (2**48) + i
        if args.turbo:
            prompt[unet]["inputs"]["unet_name"] = "qwen_image_2.1_turbo_int8_convrot.safetensors"
        prompt[save]["inputs"]["filename_prefix"] = f"icons/master/{entry['id']}"

        print(f"[{i}/{len(icons)}] {entry['app']} ({entry['id']})")
        t0 = time.time()
        try:
            pid = cc.submit(prompt)
            item = cc.wait(pid, timeout=args.timeout)
            outs = cc.outputs(item)
            manifest[entry["id"]] = {
                "app": entry["app"],
                "seed": prompt[ks]["inputs"]["seed"],
                "steps": args.steps,
                "turbo": args.turbo,
                "outputs": [p for p, _ in outs],
                "seconds": round(time.time() - t0, 1),
            }
            print(f"  完成 {os.path.basename(outs[0][0]) if outs else '(无输出)'} "
                  f"{time.time()-t0:.1f}s")
        except Exception as e:
            print(f"  失败: {e}")
            manifest[entry["id"]] = {"app": entry["app"], "error": str(e)}
        json.dump(manifest, open(manifest_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

    print("清单 ->", manifest_path)


if __name__ == "__main__":
    main()
