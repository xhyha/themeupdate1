#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IP 防侵权检测：用本地 Qwen3-VL 判定素材是否包含
可识别的知名 IP 角色 / 品牌 logo / 商标 / 真人形象 / 受版权保护的创意角色。

覆盖：糖果主题全部交付物 + 演示素材（四新风格）。

输出：
  output/eval/ip_report.json
  控制台摘要（风险项列出，无风险计数）
"""
import argparse
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_client as cc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELIVER = os.path.join(ROOT, "output", "deliver")
OUT_JSON = os.path.join(ROOT, "output", "eval", "ip_report.json")

SYSTEM = "你是知识产权审核员。只输出一个 JSON 对象，不要输出任何其他文字。"

PROMPT = """版权审核这张图片。判断图中是否包含以下任何一类内容：
1. 可识别的知名卡通/动漫/游戏/影视 IP 角色（如皮卡丘、哆啦A梦、 Disney/三丽鸥/任天堂角色、罗小黑等）
2. 真实品牌 logo 或商标（苹果、耐克、可口可乐等）
3. 可识别的真人（名人/明星肖像）
4. 现实中存在的知名艺术作品的直接复刻
输出 JSON：
{"ip_risk": 是否存在上述内容,
 "found": "具体识别出的内容，无则为空字符串",
 "confidence": high|medium|low}
注意：原创的通用可爱动物/食物/物品形象不算 IP 角色。"""


def vlm_ask(image_path, prompt):
    import hashlib
    import shutil
    input_dir = "/root/ComfyUI/input"
    os.makedirs(input_dir, exist_ok=True)
    digest = hashlib.md5(image_path.encode()).hexdigest()[:10]
    fname = f"ip_{digest}_{os.path.basename(image_path)}"
    dst = os.path.join(input_dir, fname)
    if not os.path.isfile(dst):
        shutil.copy2(image_path, dst)
    p = {
        "1": {"class_type": "LoadImage", "inputs": {"image": fname}},
        "2": {"class_type": "CLIPLoader",
              "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors",
                         "type": "qwen_image", "device": "default"}},
        "3": {"class_type": "TextGenerateV2",
              "inputs": {"clip": ["2", 0], "prompt": prompt,
                         "image": ["1", 0], "max_length": 180,
                         "thinking": False, "use_default_template": True,
                         "sampling_mode": "off", "system_prompt": SYSTEM}},
        "4": {"class_type": "SaveText",
              "inputs": {"filename_prefix": f"vlm_eval/ip_{int(time.time()*1e6)%1e12:.0f}",
                         "text": ["3", 0], "format": "txt"}},
    }
    for attempt in (1, 2):
        try:
            item = cc.wait(cc.submit(p), timeout=600, verbose=False)
            break
        except Exception:
            if attempt == 2:
                raise
            import time as _t
            _t.sleep(10)
    import glob as g
    files = sorted(g.glob("/root/ComfyUI/output/vlm_eval/*.txt"),
                   key=os.path.getmtime)
    return open(files[-1], encoding="utf-8").read()


def parse_json(text):
    t = text.strip()
    if "```" in t:
        t = t.split("```")[1].replace("json", "", 1)
    a, b = t.find("{"), t.rfind("}")
    if 0 <= a < b:
        try:
            return json.loads(t[a:b + 1])
        except json.JSONDecodeError:
            pass
    return {}


def collect():
    files = []
    for sub in ("icons/256", "cards"):
        files += [(f"糖果/{sub.split('/')[-1]}",
                   os.path.basename(f), f)
                  for f in sorted(glob.glob(os.path.join(DELIVER, sub, "*.png")))
                  if "manifest" not in f]
    files += [("糖果/壁纸", os.path.basename(f), f) for f in
              sorted(glob.glob(os.path.join(DELIVER, "wallpapers", "*.jpg")))
              if "native" not in f]
    # 演示素材（四新风格）
    demo = "/root/ComfyUI/output/demo"
    for style in ("squishy", "mood", "soda", "fortune"):
        for f in sorted(glob.glob(os.path.join(demo, style, "*.png"))):
            files.append((f"演示/{style}", os.path.basename(f), f))
    return files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    files = collect()
    if args.limit:
        files = files[:args.limit]

    results = {"items": [], "risks": []}
    if os.path.isfile(OUT_JSON):
        try:
            old = json.load(open(OUT_JSON, encoding="utf-8"))
            results = old if isinstance(old, dict) and "items" in old else results
        except Exception:
            pass
    done = {x["name"] for x in results["items"]}

    todo = [(g, n, f) for g, n, f in files if n not in done]
    print(f"待 IP 审核 {len(todo)} 项（缓存命中 {len(done)}）")
    for i, (group, name, path) in enumerate(todo, 1):
        try:
            reply = vlm_ask(path, PROMPT)
        except Exception as e:
            results["items"].append({"group": group, "name": name,
                                     "error": str(e)[:150]})
            print(f"  ! [{group}] {name}: {str(e)[:60]}")
            continue
        obj = parse_json(reply) or {}
        risk = bool(obj.get("ip_risk"))
        item = {"group": group, "name": name,
                "ip_risk": risk,
                "found": obj.get("found", ""),
                "confidence": obj.get("confidence", ""),
                "reply_raw": reply[:200]}
        results["items"].append(item)
        if risk:
            results["risks"].append({"group": group, "name": name,
                                     "found": obj.get("found", "")})
            print(f"  ⚠ [{i}/{len(todo)}] {group}/{name}: {obj.get('found','')[:60]}")
        else:
            print(f"  ✓ [{i}/{len(todo)}] {group}/{name}")
        json.dump(results, open(OUT_JSON, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

    n_risk = len(results["risks"])
    print(f"\n===== IP 审核摘要 =====")
    print(f"  总数 {len(results['items'])} 项，风险 {n_risk} 项"
          + (f": {[(r['name'], r['found'][:30]) for r in results['risks']]}"
             if n_risk else "，全部干净 ✓"))
    json.dump(results, open(OUT_JSON, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("报告 ->", OUT_JSON)


if __name__ == "__main__":
    main()
