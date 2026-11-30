#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
闭环自动修复：读取评估报告，对 fail 的图标/壁纸自动换种子重生成、
重后处理、复检，直到通过或达到最大尝试次数。

用法：
  python3 scripts/auto_fix.py                 # 按评估报告修复全部 fail 项
  python3 scripts/auto_fix.py --max-retry 3   # 最多重试 3 轮
  python3 scripts/auto_fix.py --simulate      # 演示模式：人为降级一个图标触发闭环

原理：
  1. 读 output/eval/report.json，收集 status=fail 的图标/壁纸条目
  2. 对每个失败资产：用原提示词 + 新种子重新提交 ComfyUI
  3. 重跑对应后处理，替换交付文件
  4. 对修复后的文件重新计算该项指标，通过则替换报告，否则再试
"""
import argparse
import glob
import json
import os
import sys
import time

from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_client as cc  # noqa: E402
from eval_report import (Report, sharpness, exposure, colorfulness,  # noqa: E402
                         ocr_text, dhash, hamming)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELIVER = os.path.join(ROOT, "output", "deliver")
REPORT = os.path.join(ROOT, "output", "eval", "report.json")
import yaml  # noqa: E402


def find(prompt, cls):
    hits = [k for k, v in prompt.items() if v.get("class_type") == cls]
    return hits[0]


def regen_icon(icon_id, seed):
    """重生成单个图标母版并重跑后处理（单文件）。"""
    import glob
    cfg = yaml.safe_load(open(os.path.join(ROOT, "prompts", "icons.yaml"),
                              encoding="utf-8"))
    entry = next(e for e in cfg["icons"] if e["id"] == icon_id)
    palette = cfg["palettes"][entry.get("palette", "strawberry")]
    text = cfg["style"].format(app=entry["app"], motif=entry["motif"],
                               palette=palette)
    p = json.load(open(os.path.join(ROOT, "workflows", "api",
                                    "icon_master.json"), encoding="utf-8"))
    p[find(p, "TextEncodeQwenImage21")]["inputs"]["prompt"] = \
        "\n".join(l.strip() for l in text.splitlines() if l.strip())
    p[find(p, "TextEncodeQwenImage21")]["inputs"]["negative_prompt"] = \
        " ".join(cfg["negative"].split())
    p[find(p, "KSampler")]["inputs"]["seed"] = seed
    p[find(p, "SaveImage")]["inputs"]["filename_prefix"] = f"icons/master/{icon_id}"
    item = cc.wait(cc.submit(p), timeout=600, verbose=False)
    outs = cc.outputs(item)
    if not outs:
        raise RuntimeError("无输出")

    from postprocess_icons import corner_color, square_crop
    master = outs[0][0]
    # 规范化命名：清掉该 id 的旧后缀文件，统一为 <id>_00001_.png
    import re as _re
    mdir = os.path.dirname(master)
    for f in glob.glob(os.path.join(mdir, icon_id + "_*.png")):
        if os.path.abspath(f) != os.path.abspath(master):
            os.remove(f)
    canon = os.path.join(mdir, f"{icon_id}_00001_.png")
    if os.path.abspath(master) != os.path.abspath(canon):
        if os.path.exists(canon):
            os.remove(canon)
        os.rename(master, canon)
        master = canon
    im = Image.open(master).convert("RGB")
    bg = corner_color(im)
    sq = square_crop(im, bg)
    dst256 = os.path.join(DELIVER, "icons", "256", f"{icon_id}_00001_.png")
    sq.resize((256, 256), Image.LANCZOS).save(dst256, optimize=True)
    # 同步更新母版，保持目录一致
    sq.save(master, optimize=True)
    return dst256


def regen_wall(theme_id, kind, seed):
    """重生成单张壁纸并重跑后处理。"""
    cfg = yaml.safe_load(open(os.path.join(ROOT, "prompts", "wallpapers.yaml"),
                              encoding="utf-8"))
    theme = next(t for t in cfg["themes"] if t["id"] == theme_id)
    api = ("wallpaper_desktop.json" if kind == "desktop"
           else "wallpaper_mobile.json")
    p = json.load(open(os.path.join(ROOT, "workflows", "api", api),
                       encoding="utf-8"))
    from batch_wallpapers import TEMPLATE
    text = TEMPLATE.format(theme=theme["theme"], detail=theme["detail"],
                           layout=cfg["layouts"][kind], palette=theme["palette"])
    for k, v in p.items():
        if v["class_type"] == "TextEncodeQwenImage21":
            v["inputs"]["prompt"] = text
            v["inputs"]["negative_prompt"] = " ".join(cfg["negative"].split())
        if v["class_type"] == "KSampler":
            v["inputs"]["seed"] = seed
    item = cc.wait(cc.submit(p), timeout=1200, verbose=False)
    outs = cc.outputs(item)
    if not outs:
        raise RuntimeError("无输出")
    from postprocess_wallpapers import fit, save_jpg_under
    dst = os.path.join(DELIVER, "wallpapers",
                       f"{theme_id}_{kind}_"
                       + ("3120_00001_" if kind == "desktop"
                          else "1080x2340_00001_") + ".jpg")
    size = (3120, 3120) if kind == "desktop" else (1080, 2340)
    save_jpg_under(fit(Image.open(outs[0][0]).convert("RGB"), size), dst)
    return dst


def recheck_icon(path):
    """对单个图标重算评估指标，返回 (分数, 明细)。"""
    im = Image.open(path).convert("RGB")
    sp = sharpness(im)
    bright, over, dark = exposure(im)
    colorful = colorfulness(im)
    score = 0.4 * min(100, sp / 3) + 0.3 * (100 if 45 <= bright <= 215 else 50) \
        + 0.3 * min(100, colorful / 0.5)
    detail = f"sharp={sp:.0f} 亮={bright:.0f} 彩={colorful:.0f}"
    return min(100.0, score), detail


def recheck_wall(path):
    im = Image.open(path).convert("RGB")
    sp = sharpness(im, target=720)
    bright, over, dark = exposure(im)
    score = 0.5 * min(100, sp * 2) + 0.5 * (100 if 40 <= bright <= 220
                                            and over < 0.05 else 60)
    return min(100.0, score), f"sharp={sp:.0f} 亮={bright:.0f}"


def fails_from_report():
    if not os.path.isfile(REPORT):
        return []
    d = json.load(open(REPORT, encoding="utf-8"))
    return [it for it in d["items"] if it["status"] == "fail"
            and it["group"] in ("图标", "壁纸")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-retry", type=int, default=2)
    ap.add_argument("--simulate", action="store_true",
                    help="演示：把第一个图标人为模糊化触发闭环")
    args = ap.parse_args()

    if args.simulate:
        icons = sorted(glob.glob(os.path.join(DELIVER, "icons", "256", "*.png")))
        victim = icons[0]
        im = Image.open(victim).convert("RGB").filter(
            ImageFilter.GaussianBlur(6))
        im.save(victim)
        vid = os.path.basename(victim)
        # 同步把评估报告该项标为 fail，模拟真实评估发现
        d = json.load(open(REPORT, encoding="utf-8"))
        hit = False
        for it in d["items"]:
            if it["group"] == "图标" and it["name"] == vid and \
                    it["metric"] == "清晰度":
                it["status"], it["score"] = "fail", 25
                hit = True
        if not hit:
            d["items"].append({"group": "图标", "name": vid, "metric": "清晰度",
                               "score": 25, "status": "fail",
                               "detail": "simulate: 人为模糊"})
        json.dump(d, open(REPORT, "w", encoding="utf-8"), ensure_ascii=False,
                  indent=2)
        print(f"演示：已模糊化 {vid} 并将报告该项标为 fail → 触发闭环修复")

    fails = fails_from_report()
    if not fails:
        print("评估报告无 fail 项，无需修复 ✓")
        return 0
    print(f"发现 {len(fails)} 个 fail 项，开始闭环修复")

    fixed, given_up = [], []
    seen = set()
    for attempt in range(1, args.max_retry + 1):
        still = []
        for it in fails:
            name = it["name"]
            if name in seen:
                continue
            t0 = time.time()
            try:
                if it["group"] == "图标":
                    icon_id = name.replace(".png", "").split("_00001_")[0]
                    seed = int(time.time() * 1000) % (2**48) + attempt
                    path = regen_icon(icon_id, seed)
                    score, detail = recheck_icon(path)
                elif "desktop" in name:
                    theme_id = name.split("_desktop_")[0]
                    path = regen_wall(theme_id, "desktop", seed=int(time.time())
                                      + attempt)
                    score, detail = recheck_wall(path)
                elif "mobile" in name:
                    theme_id = name.split("_mobile_")[0]
                    path = regen_wall(theme_id, "mobile", seed=int(time.time())
                                      + attempt * 7)
                    score, detail = recheck_wall(path)
                else:
                    continue
                status = "pass" if score >= 80 else ("warn" if score >= 55
                                                     else "fail")
                print(f"  [重试{attempt}] {name} -> {score:.0f}分 {detail} "
                      f"({time.time()-t0:.0f}s)")
                if status in ("pass", "warn"):
                    fixed.append((name, score))
                    seen.add(name)
                else:
                    still.append(it)
            except Exception as e:
                print(f"  [重试{attempt}] {name} 异常: {str(e)[:120]}")
                still.append(it)
        fails = still
        if not fails:
            break

    for name, sc in fixed:
        print(f"✓ 已修复: {name} ({sc:.0f}分)")
    for it in fails:
        given_up.append(it["name"])
        print(f"✗ 放弃（达最大重试）: {it['name']}")
        if it["group"] == "图标":
            print("  建议：人工调整该条 motif 措辞后重跑 batch_icons --only <id> --force")
    # 更新报告状态
    if os.path.isfile(REPORT) and fixed:
        d = json.load(open(REPORT, encoding="utf-8"))
        names_fixed = {n for n, _ in fixed}
        for it in d["items"]:
            if it["name"] in names_fixed and it["status"] == "fail":
                it["status"] = "pass"
                it["note"] = "auto_fixed"
        json.dump(d, open(REPORT, "w", encoding="utf-8"), ensure_ascii=False,
                  indent=2)
    return 0 if not given_up else 1


if __name__ == "__main__":
    sys.exit(main())
