#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
评估系统 v1：对已交付素材做内容与技术质量自动评估（不依赖大模型）。

评估项：
  A. 清晰度     拉普拉斯方差（标准化），显著低于同组中位数 → warn/fail
  B. 曝光       平均亮度需在合理区间；统计过曝/过暗像素占比
  C. 文字残留   OCR（eng+chi_sim）：图标/壁纸应为无字设计，检出高置信文字 → fail
  D. 近重复     dHash 感知哈希：同组内汉明距离过小 → warn（疑似重复出图）
  E. 风格一致性 同组图标两两色彩直方图相关性，离群 → warn
  F. 动态壁纸   采样帧清晰度、亮度波动（闪烁）、首尾漂移

输出：
  output/eval/report.json   机器可读完整结果
  控制台摘要 + 每项 0-100 技术质量分

用法：python3 scripts/eval_report.py [--root output/deliver]
"""
import argparse
import glob
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

try:
    import pytesseract
    HAS_OCR = True
except ImportError:
    HAS_OCR = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------- 基础指标
def sharpness(im, target=512):
    """拉普拉斯方差（按短边 512 归一化，跨分辨率可比）。"""
    g = np.asarray(im.convert("L"), dtype=np.float32)
    h, w = g.shape
    scale = min(1.0, target / max(h, w))
    if scale < 1.0:
        g = np.asarray(Image.fromarray(g.astype(np.uint8)).resize(
            (int(w * scale), int(h * scale)), Image.BILINEAR), dtype=np.float32)
    lap = (np.roll(g, 1, 0) + np.roll(g, -1, 0) + np.roll(g, 1, 1) +
           np.roll(g, -1, 1) - 4 * g)
    return float(lap.var())


def exposure(im):
    """返回 (平均亮度 0-255, 过曝占比, 过暗占比)。"""
    g = np.asarray(im.convert("L"), dtype=np.float32)
    return (float(g.mean()), float((g > 245).mean()), float((g < 10).mean()))


def colorfulness(im):
    """Hasler-Süsstrunk 彩色度。"""
    a = np.asarray(im.convert("RGB"), dtype=np.float32)
    rg = a[..., 0] - a[..., 1]
    yb = 0.5 * (a[..., 0] + a[..., 1]) - a[..., 2]
    return float(np.sqrt(rg.std() ** 2 + yb.std() ** 2) +
                 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2))


def dhash(im, size=8):
    """差异感知哈希 -> 64 bit。"""
    g = np.asarray(im.convert("L").resize((size + 1, size), Image.LANCZOS),
                   dtype=np.int16)
    return (g[:, 1:] > g[:, :-1]).flatten()


def hamming(h1, h2):
    return int(np.count_nonzero(h1 != h2))


def ocr_text(path, lang="eng+chi_sim"):
    """OCR，返回 (拼接文本, 最高置信度)。"""
    r = subprocess.run(["tesseract", path, "stdout", "-l", lang, "--psm", "11"],
                       capture_output=True, text=True)
    words = []
    maxconf = 0.0
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 12 and parts[-1].strip() and float(parts[-2]) > 55:
            conf = float(parts[-2])
            txt = parts[11].strip()
            if conf > maxconf:
                maxconf = conf
            if len(txt) >= 2:
                words.append(txt)
    return " ".join(words), maxconf, words


def hist_rgb(im):
    a = np.asarray(im.convert("RGB").resize((128, 128)))
    hist = np.concatenate([np.histogram(a[..., i], bins=32, range=(0, 256),
                                        density=True)[0] for i in range(3)])
    return hist


def hist_corr(h1, h2):
    h1m, h2m = h1 - h1.mean(), h2 - h2.mean()
    d = np.sqrt((h1m ** 2).sum() * (h2m ** 2).sum())
    return float((h1m * h2m).sum() / d) if d else 1.0


# ------------------------------------------------------------- 报告框架
class Report:
    def __init__(self):
        self.items = []

    def add(self, group, name, metric, score, status, detail):
        self.items.append({"group": group, "name": name, "metric": metric,
                           "score": round(score, 1), "status": status,
                           "detail": detail})
        mark = {"pass": "✓", "warn": "!", "fail": "✗"}[status]
        print(f"  {mark} [{group}] {name}  {metric}={score:.0f}  {detail}")

    def summary(self):
        from collections import defaultdict
        g = defaultdict(lambda: [0, 0.0])
        for it in self.items:
            g[it["group"]][0] += 1
            g[it["group"]][1] += it["score"]
        print("\n===== 评估摘要 =====")
        for k, (n, s) in g.items():
            print(f"  {k}: {n} 项, 平均 {s / n:.0f} 分")
        return {k: round(v[1] / v[0], 1) for k, v in g.items()}


def status_of(score):
    return "pass" if score >= 80 else ("warn" if score >= 55 else "fail")


# ------------------------------------------------------------- 各组评估
def eval_icons(rep, files, ocr_on):
    print("\n--- A. 图标评估 ---")
    sharp_all, hists, hashes = [], [], []
    base = {}
    for f in files:
        name = os.path.basename(f)
        im = Image.open(f).convert("RGB")
        sp = sharpness(im)
        sharp_all.append(sp)
        base[name] = {"im": im, "sharp": sp, "hist": hist_rgb(im),
                      "hash": dhash(im)}
    median_sharp = float(np.median(sharp_all))

    for f in files:
        name = os.path.basename(f)
        im = base[name]["im"]
        sp = base[name]["sharp"]
        bright, over, dark = exposure(im)
        colorful = colorfulness(im)

        # 清晰度：相对同组中位数
        s_score = 100 if sp >= median_sharp * 0.5 else (
            60 if sp >= median_sharp * 0.3 else 30)
        rep.add("图标", name, "清晰度", s_score, status_of(s_score),
                f"sharp={sp:.0f} (组中位 {median_sharp:.0f})")

        # 曝光
        e_score = 100 if 45 <= bright <= 215 and over < 0.02 and dark < 0.02 \
            else (70 if over < 0.08 else 40)
        rep.add("图标", name, "曝光", e_score, status_of(e_score),
                f"亮度={bright:.0f} 过曝={over:.1%} 过暗={dark:.1%}")

        # 彩色度（糖果/可爱系期望偏高）
        c_score = 100 if colorful >= 25 else (70 if colorful >= 15 else 45)
        rep.add("图标", name, "色彩丰富度", c_score, status_of(c_score),
                f"colorfulness={colorful:.0f}")

        # OCR 文字检测（图标应为无字设计）
        if ocr_on:
            txt, conf, words = ocr_text(f)
            has_text = len(words) > 0 and conf > 60
            rep.add("图标", name, "文字残留",
                    25 if has_text else 100, "fail" if has_text else "pass",
                    f"检出文字: {words[:3]}" if has_text else "无")

        base[name]["name"] = name

    # 查重 + 风格一致性（成对比较）
    names = list(base)
    dup_flag = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            d = hamming(base[names[i]]["hash"], base[names[j]]["hash"])
            if d <= 4:
                dup_flag.append((names[i], names[j], d))
    if dup_flag:
        for a, b, d in dup_flag:
            rep.add("图标", f"{a} vs {b}", "近重复", 40, "warn",
                    f"dHash 距离 {d}（疑似重复出图）")
    else:
        rep.add("图标", "查重", "近重复", 100, "pass",
                f"{len(names)*(len(names)-1)//2} 对比较，无近重复")

    cors = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            cors.append(hist_corr(base[names[i]]["hist"], base[names[j]]["hist"]))
    cors = np.array(cors)
    low_pair = int((cors < 0.55).sum())
    consistency = float(cors.mean())
    s = 100 if consistency >= 0.75 and low_pair <= len(cors) * 0.03 else \
        (70 if consistency >= 0.6 else 45)
    rep.add("图标", "全组风格一致性", "色彩直方图相关性", s, status_of(s),
            f"均值 {consistency:.2f}，低相关对 {low_pair}/{len(cors)}")


def eval_walls(rep, files, ocr_on):
    print("\n--- B. 壁纸评估 ---")
    for f in files:
        name = os.path.basename(f)
        im = Image.open(f).convert("RGB")
        sp = sharpness(im, target=720)
        bright, over, dark = exposure(im)
        s_score = 100 if sp >= 60 else (70 if sp >= 30 else 40)
        rep.add("壁纸", name, "清晰度", s_score, status_of(s_score),
                f"sharp={sp:.0f}")
        e_score = 100 if 40 <= bright <= 220 and over < 0.05 else \
            (70 if over < 0.15 else 45)
        rep.add("壁纸", name, "曝光", e_score, status_of(e_score),
                f"亮度={bright:.0f} 过曝={over:.1%}")
        if ocr_on:
            txt, conf, words = ocr_text(f)
            has_text = len(words) > 0 and conf > 60
            rep.add("壁纸", name, "文字残留",
                    25 if has_text else 100, "fail" if has_text else "pass",
                    f"检出文字: {words[:3]}" if has_text else "无")


def eval_cards(rep, files):
    print("\n--- C. 百变卡片评估 ---")
    for f in files:
        name = os.path.basename(f)
        im = Image.open(f).convert("RGB")
        sp = sharpness(im)
        s_score = 100 if sp >= 80 else (70 if sp >= 40 else 45)
        rep.add("卡片", name, "清晰度", s_score, status_of(s_score),
                f"sharp={sp:.0f}")


def eval_video(rep, files):
    print("\n--- D. 动态壁纸评估 ---")
    if not files:
        rep.add("动态壁纸", "无交付", "-", 0, "fail", "目录为空")
        return
    f = files[0]
    tmp = "/tmp/opencode/eval_frames"
    os.makedirs(tmp, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", f,
                    "-vf", "select='not(mod(n\\,30))',scale=270:585",
                    "-vsync", "vfr", os.path.join(tmp, "f%03d.jpg")], check=True)
    frames = sorted(glob.glob(os.path.join(tmp, "f*.jpg")))
    sharp_vals, bright_vals, hashes = [], [], []
    for fr in frames:
        im = Image.open(fr).convert("RGB")
        sharp_vals.append(sharpness(im, target=270))
        bright_vals.append(exposure(im)[0])
        hashes.append(dhash(im))
    sharp_vals, bright_vals = np.array(sharp_vals), np.array(bright_vals)
    flick = float(np.abs(np.diff(bright_vals)).mean())
    drift = hamming(hashes[0], hashes[-1])

    s_score = 100 if sharp_vals.mean() >= 25 else (70 if sharp_vals.mean() >= 12 else 45)
    rep.add("动态壁纸", os.path.basename(f), "清晰度(帧均值)", s_score,
            status_of(s_score), f"均值 {sharp_vals.mean():.0f}")
    f_score = 100 if flick < 3 else (70 if flick < 8 else 40)
    rep.add("动态壁纸", os.path.basename(f), "亮度波动(闪烁)", f_score,
            status_of(f_score), f"帧间亮度波动 {flick:.2f}")
    d_score = 100 if drift <= 30 else (70 if drift <= 44 else 40)
    rep.add("动态壁纸", os.path.basename(f), "首尾漂移", d_score,
            status_of(d_score),
            f"dHash 距离 {drift}（回文循环应首尾接近）")
    for d in (tmp,):
        import shutil
        shutil.rmtree(d, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.join(ROOT, "output", "deliver"))
    ap.add_argument("--no-ocr", action="store_true")
    args = ap.parse_args()

    rep = Report()
    icons = sorted(glob.glob(os.path.join(args.root, "icons", "256", "*.png")))
    walls = [f for f in sorted(glob.glob(os.path.join(args.root, "wallpapers",
                                                      "*.jpg")))
             if "native" not in f]
    cards = sorted(glob.glob(os.path.join(args.root, "cards", "*.png")))
    vids = sorted(glob.glob(os.path.join(args.root, "live_wallpaper",
                                         "*_1080x2340.mp4")))

    eval_icons(rep, icons, ocr_on=not args.no_ocr)
    eval_walls(rep, walls, ocr_on=not args.no_ocr)
    eval_cards(rep, cards)
    eval_video(rep, vids)

    summary = rep.summary()
    out = {"summary": summary, "items": rep.items}
    out_path = os.path.join(ROOT, "output", "eval", "report.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("完整报告 ->", out_path)
    warns = sum(1 for it in rep.items if it["status"] != "pass")
    return 1 if any(it["status"] == "fail" for it in rep.items) else 0


if __name__ == "__main__":
    sys.exit(main())
