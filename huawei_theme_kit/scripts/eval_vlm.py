#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VLM 语义评估 v2：用本地 Qwen3-VL（ComfyUI TextGenerateV2）对素材做语义质检。

覆盖 OCR 无法覆盖的场景：
  - 艺术字/糖霜奶油字（OCR 弱项）
  - 主体是否符合预期（与 prompts 库的 motif 对照）
  - 残缺/畸变/污渍等语义缺陷
  - 壁纸满版无框检查

输出：
  output/eval/vlm_report.json
  控制台逐项摘要

用法：
  python3 scripts/eval_vlm.py                 # 全量（图标+壁纸+卡片）
  python3 scripts/eval_vlm.py --only icons    # 只评估图标
  python3 scripts/eval_vlm.py --limit 5       # 只评前 5 张（快速验证）
"""
import argparse
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_client as cc  # noqa: E402
import yaml  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELIVER = os.path.join(ROOT, "output", "deliver")
OUT_JSON = os.path.join(ROOT, "output", "eval", "vlm_report.json")

SYSTEM = "你是主题素材质检员。只输出一个 JSON 对象，不要输出任何其他文字或解释。"

ICON_PROMPT = """检查这张应用图标，输出 JSON：
{"has_text": 图中是否出现文字/字母/数字（含艺术字、糖霜字）,
 "text_content": "出现的文字内容，无则为空字符串",
 "subject": "主体描述，12 字以内",
 "has_defect": 是否存在残缺/畸变/污渍/明显瑕疵,
 "defect_desc": "缺陷描述，无则为空字符串"}"""

WALL_PROMPT = """检查这张手机/桌面壁纸，输出 JSON：
{"has_text": 图中是否出现文字/字母/数字,
 "text_content": "文字内容，无则为空",
 "is_fullbleed": 画面是否满版（无白边/无画框/无水印）,
 "subject": "场景描述，15 字以内",
 "has_defect": 是否存在明显瑕疵（残缺/畸变/污渍/接缝）,
 "defect_desc": "缺陷描述，无则为空"}"""

CARD_PROMPT = """检查这张桌面卡片插画，输出 JSON：
{"has_text": 是否出现文字/数字,
 "text_content": "文字内容，无则为空",
 "subject": "卡面内容，12 字以内",
 "has_defect": 是否存在瑕疵,
 "defect_desc": "缺陷描述，无则为空"}"""


def vlm_ask(image_path, prompt, max_length=220):
    """提交单次 VLM 问答，返回生成的文本。
    LoadImage 只接受 input 目录内的相对文件名，先暂存图片。"""
    import hashlib
    import shutil
    input_dir = "/root/ComfyUI/input"
    os.makedirs(input_dir, exist_ok=True)
    digest = hashlib.md5(image_path.encode()).hexdigest()[:10]
    fname = f"vlm_{digest}_{os.path.basename(image_path)}"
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
                         "image": ["1", 0], "max_length": max_length,
                         "thinking": False, "use_default_template": True,
                         "sampling_mode": "off",
                         "system_prompt": SYSTEM}},
        "4": {"class_type": "SaveText",
              "inputs": {"filename_prefix": f"vlm_eval/{int(time.time()*1000)}",
                         "text": ["3", 0], "format": "txt"}},
    }
    item = cc.wait(cc.submit(p), timeout=600, verbose=False)
    outs = item.get("outputs", {})
    for nid, o in outs.items():
        if "text" in o:
            for t in o["text"]:
                if isinstance(t, dict) and "full_text" in t:
                    return t["full_text"]
                if isinstance(t, str):
                    return t
    # SaveText 的 outputs 结构兜底：从磁盘读
    import glob as g
    files = sorted(g.glob("/root/ComfyUI/output/vlm_eval/*.txt"), key=os.path.getmtime)
    if files:
        return open(files[-1], encoding="utf-8").read()
    raise RuntimeError("VLM 无输出")


def parse_json(text):
    """从回复中提取 JSON（容忍 markdown 围栏/前后缀）。"""
    t = text.strip()
    if "```" in t:
        t = t.split("```")[1].replace("json", "", 1)
    start = t.find("{")
    end = t.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(t[start:end + 1])
        except json.JSONDecodeError:
            pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="icons,walls,cards")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--resume", action="store_true", default=True)
    args = ap.parse_args()
    only = set(args.only.split(","))

    # 旧版式兼容：prompts 库的主体预期（用于“主体符合度”人工对照参考）
    icons_cfg = yaml.safe_load(open(os.path.join(ROOT, "prompts", "icons.yaml"),
                                    encoding="utf-8"))
    icon_expect = {x["id"]: (x["app"], x["motif"][:20]) for x in icons_cfg["icons"]}

    report_path = OUT_JSON
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    results = {"items": []}
    if args.resume and os.path.isfile(report_path):
        try:
            results = json.load(open(report_path, encoding="utf-8"))
        except Exception:
            results = {"items": []}
    done = {(x["group"], x["name"]) for x in results["items"]}

    def evaluate(group, name, path, prompt, expect=""):
        if (group, name) in done:
            return
        reply = None
        for attempt in (1, 2):   # VLM 偶发执行失败（模型重载/OOM），重试一次
            t0 = time.time()
            try:
                reply = vlm_ask(path, prompt)
                break
            except Exception as e:
                err = str(e)[:150]
                print(f"  ! [{group}] {name} 第{attempt}次执行失败: {err[:80]}")
                time.sleep(12)
        if reply is None:
            results["items"].append({"group": group, "name": name,
                                     "error": "VLM 执行连续失败"})
            print(f"  ✗ [{group}] {name}: VLM 连续失败，已记录")
            return
        obj = parse_json(reply) or {}
        item = {"group": group, "name": name, "subject": obj.get("subject", ""),
                "has_text": obj.get("has_text", False),
                "text_content": obj.get("text_content", ""),
                "has_defect": obj.get("has_defect", False),
                "defect_desc": obj.get("defect_desc", ""),
                "is_fullbleed": obj.get("is_fullbleed", None),
                "expect": expect, "seconds": round(time.time() - t0, 1)}
        results["items"].append(item)
        flags = []
        if item["has_text"]:
            flags.append(f"文字:{item['text_content'][:20]}")
        if item["has_defect"]:
            flags.append(f"瑕疵:{item['defect_desc'][:30]}")
        if item["is_fullbleed"] is False:
            flags.append("非满版")
        mark = "✗" if flags else "✓"
        print(f"  {mark} [{group}] {name}  {item['subject']}"
              + (f"  {'; '.join(flags)}" if flags else ""))
        json.dump(results, open(report_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

    todo = []
    if "icons" in only:
        for f in sorted(glob.glob(os.path.join(DELIVER, "icons", "256", "*.png"))):
            name = os.path.basename(f)
            cid = name.replace(".png", "").split("_00001_")[0]
            expect = icon_expect.get(cid, ("", ""))[0]
            todo.append(("图标", name, f, ICON_PROMPT, expect))
    if "walls" in only:
        for f in sorted(glob.glob(os.path.join(DELIVER, "wallpapers", "*.jpg"))):
            name = os.path.basename(f)
            if "native" in name:
                continue
            todo.append(("壁纸", name, f, WALL_PROMPT, ""))
    if "cards" in only:
        for f in sorted(glob.glob(os.path.join(DELIVER, "cards", "*.png"))):
            name = os.path.basename(f)
            todo.append(("卡片", name, f, CARD_PROMPT, ""))

    if args.limit:
        todo = todo[:args.limit]
    print(f"待评估 {len(todo)} 项（已跳过 {len(done) & len(todo)} 缓存）")
    for group, name, path, prompt, expect in todo:
        evaluate(group, name, path, prompt, expect)
        json.dump(results, open(report_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

    # 汇总
    items = results["items"]
    text_hits = [x for x in items if x.get("has_text")]
    defect_hits = [x for x in items if x.get("has_defect")]
    not_full = [x for x in items if x.get("is_fullbleed") is False]
    print("\n===== VLM 语义评估摘要 =====")
    print(f"  评估总数: {len(items)}")
    print(f"  文字残留: {len(text_hits)}"
          + (f" -> {[x['name'] + ':' + x['text_content'][:15] for x in text_hits][:5]}"
             if text_hits else ""))
    print(f"  语义瑕疵: {len(defect_hits)}"
          + (f" -> {[x['name'] for x in defect_hits][:5]}" if defect_hits else ""))
    print(f"  非满版: {len(not_full)}")
    print("报告 ->", report_path)


if __name__ == "__main__":
    main()
