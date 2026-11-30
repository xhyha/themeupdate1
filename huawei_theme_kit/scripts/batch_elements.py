#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量生成 3D 装饰元素母版（1024²，纯洋红背景）。

用法：
  python3 scripts/batch_elements.py                 # 全部元素
  python3 scripts/batch_elements.py --only furball_jade,bear_fluffy
  python3 scripts/batch_elements.py --seed 100      # 固定种子

母版输出到 ComfyUI/output/elements/master/，
之后用 scripts/postprocess_elements.py 抠成透明 PNG。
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
API = os.path.join(ROOT, "workflows", "api", "icon_master.json")


def find(prompt, cls):
    hits = [k for k, v in prompt.items() if v.get("class_type") == cls]
    return hits[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--steps", type=int, default=25)
    ap.add_argument("--timeout", type=int, default=1200)
    ap.add_argument("--resume", action="store_true", default=True,
                    help="跳过清单中已成功的条目（默认开）")
    ap.add_argument("--force", action="store_true",
                    help="忽略清单，全部重跑")
    args = ap.parse_args()

    cfg = yaml.safe_load(open(os.path.join(ROOT, "prompts", "elements.yaml"),
                              encoding="utf-8"))
    elements = cfg["elements"]
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        elements = [x for x in elements if x["id"] in wanted]

    base = json.load(open(API, encoding="utf-8"))
    os.makedirs(os.path.join(ROOT, "output"), exist_ok=True)
    manifest_path = os.path.join(ROOT, "output", "elements_manifest.json")
    manifest = {}
    if os.path.exists(manifest_path):
        try:
            manifest = json.load(open(manifest_path, encoding="utf-8"))
        except Exception:
            manifest = {}

    print(f"共 {len(elements)} 个元素，{args.steps} 步")
    for i, e in enumerate(elements, 1):
        if args.resume and not args.force and \
                e["id"] in manifest and "error" not in manifest[e["id"]]:
            print(f"[{i}/{len(elements)}] {e['id']} 已完成，跳过（--force 重跑）")
            continue
        prompt = copy.deepcopy(base)
        text = cfg["style"].format(subject=e["subject"], detail=e["detail"])
        prompt[find(prompt, "TextEncodeQwenImage21")]["inputs"]["prompt"] = \
            "\n".join(l.strip() for l in text.splitlines() if l.strip())
        prompt[find(prompt, "TextEncodeQwenImage21")]["inputs"]["negative_prompt"] = \
            " ".join(cfg["negative"].split())
        ks = find(prompt, "KSampler")
        prompt[ks]["inputs"]["steps"] = args.steps
        seed = args.seed if args.seed is not None else int(time.time() * 1000) % (2**48)
        prompt[ks]["inputs"]["seed"] = seed + i
        prompt[find(prompt, "SaveImage")]["inputs"]["filename_prefix"] = \
            f"elements/master/{e['id']}"

        print(f"[{i}/{len(elements)}] {e['subject']}")
        t0 = time.time()
        try:
            pid = cc.submit(prompt)
            item = cc.wait(pid, timeout=args.timeout, verbose=False)
            outs = cc.outputs(item)
            manifest[e["id"]] = {
                "subject": e["subject"], "seed": seed + i,
                "outputs": [p for p, _ in outs],
                "seconds": round(time.time() - t0, 1),
            }
            print(f"  完成 {os.path.basename(outs[0][0])} {time.time()-t0:.1f}s")
        except Exception as ex:
            print(f"  失败: {ex}")
            manifest[e["id"]] = {"subject": e["subject"], "error": str(ex)}
        json.dump(manifest, open(manifest_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    print("清单 ->", manifest_path)


if __name__ == "__main__":
    main()
