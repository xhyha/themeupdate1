#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量生成百变卡片母版（狗狗毛绒风格桌面服务卡片）。

用法：
  python3 scripts/batch_cards.py                     # 全部卡片
  python3 scripts/batch_cards.py --only clock_sleep,clock_paw

母版输出到 ComfyUI/output/cards/master/，
之后用 scripts/postprocess_cards.py 裁切并加圆角透明边。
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
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--resume", action="store_true", default=True,
                    help="跳过清单中已成功的条目（默认开）")
    ap.add_argument("--force", action="store_true",
                    help="忽略清单，全部重跑")
    args = ap.parse_args()

    cfg = yaml.safe_load(open(os.path.join(ROOT, "prompts", "cards.yaml"),
                             encoding="utf-8"))
    cards = cfg["cards"]
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        cards = [x for x in cards if x["id"] in wanted]

    base = json.load(open(API, encoding="utf-8"))
    manifest_path = os.path.join(ROOT, "output", "cards_manifest.json")
    manifest = {}
    if os.path.exists(manifest_path):
        try:
            manifest = json.load(open(manifest_path, encoding="utf-8"))
        except Exception:
            manifest = {}

    print(f"共 {len(cards)} 张卡片")
    for i, card in enumerate(cards, 1):
        if args.resume and not args.force and \
                card["id"] in manifest and "error" not in manifest[card["id"]]:
            print(f"[{i}/{len(cards)}] {card['id']} 已完成，跳过（--force 重跑）")
            continue
        prompt = copy.deepcopy(base)
        text = cfg["style"].format(content=card["content"])
        prompt[find(prompt, "TextEncodeQwenImage21")]["inputs"]["prompt"] = \
            "\n".join(l.strip() for l in text.splitlines() if l.strip())
        prompt[find(prompt, "TextEncodeQwenImage21")]["inputs"]["negative_prompt"] = \
            " ".join(cfg["negative"].split())
        w, h = card["size"]
        prompt[find(prompt, "EmptyLatentImage")]["inputs"].update(
            width=w, height=h, batch_size=1)
        ks = find(prompt, "KSampler")
        seed = args.seed if args.seed is not None else int(time.time() * 1000) % (2**48)
        prompt[ks]["inputs"]["seed"] = seed + i
        prompt[find(prompt, "SaveImage")]["inputs"]["filename_prefix"] = \
            f"cards/master/{card['id']}"

        print(f"[{i}/{len(cards)}] {card['id']} {w}×{h}")
        t0 = time.time()
        try:
            pid = cc.submit(prompt)
            item = cc.wait(pid, timeout=args.timeout, verbose=False)
            outs = cc.outputs(item)
            manifest[card["id"]] = {
                "size": card["size"], "seed": seed + i,
                "outputs": [p for p, _ in outs],
                "seconds": round(time.time() - t0, 1),
            }
            print(f"  完成 {os.path.basename(outs[0][0])} {time.time()-t0:.1f}s")
        except Exception as ex:
            print(f"  失败: {ex}")
            manifest[card["id"]] = {"size": card["size"], "error": str(ex)}
        json.dump(manifest, open(manifest_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    print("清单 ->", manifest_path)


if __name__ == "__main__":
    main()
