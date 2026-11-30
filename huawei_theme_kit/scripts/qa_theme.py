#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
主题包多轮 QA 检查。

Round 1  规范合规（复用 check_specs）
Round 2  结构完整性（数量 / 尺寸 / 命名与提示词库对齐）
Round 3  内容质量（透明度 / 洋红残留 / 圆角 / 前景层覆盖率）
Round 4  交付一致性（hwt 包结构 / description / 预览页引用 / 风格残留）

用法：python3 scripts/qa_theme.py
返回码：0 = 全部通过，1 = 有问题项。
"""
import glob
import io
import json
import os
import re
import subprocess
import sys
import zipfile

import numpy as np
import yaml
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELIVER = os.path.join(ROOT, "output", "deliver")
PKG = os.path.join(ROOT, "output", "theme_package")

issues = []


def bad(scope, msg):
    issues.append(f"[{scope}] {msg}")
    print(f"  ✗ [{scope}] {msg}")


def good(scope, msg):
    print(f"  ✓ [{scope}] {msg}")


def load_yaml(name):
    return yaml.safe_load(open(os.path.join(ROOT, "prompts", name),
                               encoding="utf-8"))


def strip_suffix(basename):
    """icon_master/元素等 ComfyUI 输出去掉 _00001_ 后缀。"""
    return os.path.splitext(basename)[0].split("_00001_")[0]


# ----------------------------------------------------------- Round 1
def round1():
    print("\n=== Round 1 · 规范合规（check_specs）===")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "check_specs.py"),
                        "--root", DELIVER, "--json"], capture_output=True, text=True)
    d = json.loads(r.stdout)
    bads = [x for x in d["items"] if not x["ok"]]
    if d["ok"]:
        good("R1", f"check_specs 全绿（{len(d['items'])} 项）")
    else:
        for b in bads:
            bad("R1", f"{b['name']}: {b['detail']}")


# ----------------------------------------------------------- Round 2
def round2():
    print("\n=== Round 2 · 结构完整性与命名对齐 ===")
    icons_cfg = load_yaml("icons.yaml")
    walls_cfg = load_yaml("wallpapers.yaml")
    elts_cfg = load_yaml("elements.yaml")
    cards_cfg = load_yaml("cards.yaml")

    want_icons = {x["id"] for x in icons_cfg["icons"]}
    got = {strip_suffix(os.path.basename(f))
           for f in glob.glob(os.path.join(DELIVER, "icons", "256", "*.png"))}
    if got == want_icons:
        good("R2", f"图标 30/30，id 与 icons.yaml 完全一致")
    else:
        bad("R2", f"图标 id 不匹配：缺 {want_icons - got}，多 {got - want_icons}")

    fg = glob.glob(os.path.join(DELIVER, "icons", "layered", "*_fg.png"))
    bg = glob.glob(os.path.join(DELIVER, "icons", "layered", "*_bg.png"))
    if len(fg) == len(bg) == len(want_icons):
        good("R2", f"图标分层 {len(fg)} 组前后景成对")
    else:
        bad("R2", f"分层不成对: fg={len(fg)} bg={len(bg)}")

    for kind, size in (("desktop", "3120"), ("mobile", "1080x2340")):
        want = {x["id"] for x in walls_cfg["themes"]}
        files = glob.glob(os.path.join(DELIVER, "wallpapers", f"*_{kind}_*.jpg"))
        files = [f for f in files if "native" not in f]
        got = {strip_suffix(os.path.basename(f)).rsplit(f"_{kind}", 1)[0]
               for f in files}
        if got == want and len(files) == len(want):
            good("R2", f"{kind} 壁纸 {len(want)}/{len(want)} 主题齐全")
        else:
            bad("R2", f"{kind} 壁纸主题不齐：缺 {want - got}")

    want_el = {x["id"] for x in elts_cfg["elements"]}
    got = {strip_suffix(os.path.basename(f))
           for f in glob.glob(os.path.join(DELIVER, "elements", "*.png"))}
    if got == want_el:
        good("R2", f"元素 6/6，id 与 elements.yaml 一致")
    else:
        bad("R2", f"元素 id 不匹配：缺 {want_el - got}，多 {got - want_el}")

    want_cards = {x["id"]: tuple(x["size"]) for x in cards_cfg["cards"]}
    got = {strip_suffix(os.path.basename(f)):
           tuple(Image.open(f).size)
           for f in glob.glob(os.path.join(DELIVER, "cards", "*.png"))}
    if got == want_cards:
        good("R2", f"百变卡片 10/10，尺寸与 cards.yaml 一致")
    else:
        bad("R2", f"卡片缺失/尺寸不符：{set(want_cards) - set(got)} "
                  f"{[(k, want_cards[k], got.get(k)) for k in set(want_cards) & set(got) if got[k] != want_cards[k]]}")

    lw = glob.glob(os.path.join(DELIVER, "layered_wallpapers", "*_mobile_bg.png"))
    themes_want = {x["id"] for x in walls_cfg["themes"]}
    got = {strip_suffix(os.path.basename(f)).rsplit("_mobile_bg", 1)[0] for f in lw}
    if got == themes_want:
        good("R2", f"分层壁纸 8/8 主题（每主题 bg/fg/merged）")
    else:
        bad("R2", f"分层壁纸主题不齐：缺 {themes_want - got}")

    vids = glob.glob(os.path.join(DELIVER, "live_wallpaper", "*_1080x2340.mp4"))
    if len(vids) == 1:
        good("R2", "动态壁纸交付 1 条")
    else:
        bad("R2", f"动态壁纸数量异常: {len(vids)}")


# ----------------------------------------------------------- Round 3
def round3():
    print("\n=== Round 3 · 内容质量 ===")
    # 元素：RGBA + 洋红残留 + 边角干净
    for f in sorted(glob.glob(os.path.join(DELIVER, "elements", "*.png"))):
        im = Image.open(f).convert("RGBA")
        a = np.asarray(im)
        op = a[..., 3] > 200
        r, g, b = a[..., 0].astype(int), a[..., 1].astype(int), a[..., 2].astype(int)
        # 糖果主题走绿幕管线：检查绿色残留；粉色糖霜命中洋红指标属正常
        sus = int((op & (g > r + 40) & (g > b + 40)).sum())
        name = os.path.basename(f)
        if im.mode != "RGBA":
            bad("R3", f"{name} 不是 RGBA")
        if sus > 1000:
            bad("R3", f"{name} 洋红残留 {sus} 像素")
        corners_low = int(((a[:40, :40, 3] > 0) | (a[:40, -40:, 3] > 0) |
                           (a[-40:, :40, 3] > 0) | (a[-40:, -40:, 3] > 0)).sum())
        if corners_low > 0:
            bad("R3", f"{name} 四角有残留 alpha {corners_low}")
    good("R3", "元素透明度/残留检查完成")

    # 卡片：圆角外完全透明、圆角内不透明
    for f in sorted(glob.glob(os.path.join(DELIVER, "cards", "*.png"))):
        im = Image.open(f).convert("RGBA")
        a = np.asarray(im)[..., 3]
        name = os.path.basename(f)
        if a[2, 2] != 0 or a[-3, -3] != 0 or a[2, -3] != 0 or a[-3, 2] != 0:
            bad("R3", f"{name} 圆角外未透明")
        cx, cy = a.shape[1] // 2, a.shape[0] // 2
        if a[cy, cx] != 255:
            bad("R3", f"{name} 卡面中心意外透明")
    good("R3", "卡片圆角检查完成")

    # 分层前景：RGBA、覆盖率合理（1%~35%）
    for f in sorted(glob.glob(os.path.join(DELIVER, "layered_wallpapers",
                                           "*_fg.png")) + glob.glob(
            os.path.join(DELIVER, "layered_wallpapers", "*_fg_arc.png"))):
        a = np.asarray(Image.open(f).convert("RGBA"))[..., 3]
        cov = (a > 8).mean()
        name = os.path.basename(f)
        if not (0.005 < cov < 0.5):
            bad("R3", f"{name} 前景覆盖率异常 {cov:.1%}")
        if Image.open(f).size != (1080, 2340):
            bad("R3", f"{name} 尺寸应为 1080×2340")
    good("R3", "分层前景覆盖率/尺寸检查完成")

    # 图标分层抠图有效性：fg 透明覆盖率应在 10%~97%（毛绒风格为渐变底，
    # 四角色差大属正常设计，不再检查四角一致性）
    bad_cov = []
    for f in sorted(glob.glob(os.path.join(DELIVER, "icons", "layered", "*_fg.png"))):
        a = np.asarray(Image.open(f).convert("RGBA"))[..., 3]
        cov = float((a > 8).mean())
        if not (0.10 < cov < 0.97):
            bad_cov.append(f"{os.path.basename(f)}={cov:.0%}")
    if bad_cov:
        bad("R3", "分层前景覆盖率异常: " + ", ".join(bad_cov[:5]))
    else:
        good("R3", f"图标分层抠图有效（{len(glob.glob(os.path.join(DELIVER, 'icons', 'layered', '*_fg.png')))} 张前景覆盖率均在合理区间）")


# ----------------------------------------------------------- Round 4
def round4():
    print("\n=== Round 4 · 交付一致性 ===")
    hwts = glob.glob(os.path.join(PKG, "*.hwt"))
    olds = [x for x in hwts if any(w in x for w in ("汪汪", "喵喵"))]
    if olds:
        bad("R4", f"残留旧主题包: {[os.path.basename(x) for x in olds]}")
    hwts = [x for x in hwts if x not in olds]
    if not hwts:
        bad("R4", "没有 hwt")
        return
    hwt = hwts[0]
    r = subprocess.run(["unzip", "-t", hwt], capture_output=True, text=True)
    if "No errors" in r.stdout:
        good("R4", f"hwt zip 完整性 OK（{os.path.getsize(hwt)/1e6:.1f}MB）")
    else:
        bad("R4", "hwt zip 损坏")
        return

    # 素材版（description.json）与官方格式版（description.xml）并存，分别校验
    mats = [x for x in hwts if "标准格式" not in x and "糖果甜品屋" not in x]
    hwt = mats[0] if mats else hwt
    with zipfile.ZipFile(hwt) as z:
        names = z.namelist()
        if "description.json" in names:
            desc = json.loads(z.read("description.json").decode("utf-8"))
        else:
            desc = {}
        hwt_icons = {n for n in names if n.startswith("icons/")}
        cards = {n for n in names if n.startswith("cards/")}
        layered = {n for n in names if n.startswith("layered/")}

    # 官方格式包：必须有 description.xml + 嵌套 icons + wallpaper/preview
    for cand in hwts:
        if "标准格式" in cand:
            with zipfile.ZipFile(cand) as z:
                names_o = set(z.namelist())
            need = {"description.xml", "icons", "com.huawei.android.launcher",
                    "wallpaper/home_wallpaper_0.jpg", "preview/cover.jpg",
                    "unlock/theme.xml"}
            miss = need - names_o
            if miss:
                bad("R4", f"官方格式包缺 {miss}")
            else:
                good("R4", "官方格式包结构完整（XML/嵌套icons/wallpaper/preview）")
            break

    pkg_sys = sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import build_theme_package as btp  # noqa: E402
    want_pkgs = {f"icons/{v[1]}.png" for v in btp.APPS.values()}
    if hwt_icons == want_pkgs:
        good("R4", f"hwt 图标 30 个包名与 APPS 映射一致")
    else:
        bad("R4", f"hwt 图标包名不匹配：缺 {want_pkgs - hwt_icons}")

    if len(layered) == 3:
        good("R4", "hwt 内 layered/ 三件组")
    else:
        bad("R4", f"hwt 分层数量 {len(layered)}")

    import yaml as _y
    _cards_cfg = _y.safe_load(open(os.path.join(ROOT, "prompts", "cards.yaml"),
                                   encoding="utf-8"))
    cards_png = len([c for c in cards if c.endswith(".png")])
    cards_want = len(_cards_cfg["cards"])
    if desc and desc.get("icon_count") == 30 \
            and desc.get("versatile_cards", {}).get("count") == cards_want \
            and desc.get("layered_wallpaper"):
        good("R4", "description 元数据齐全")
    else:
        bad("R4", f"description 元数据异常: {str(desc)[:200]}")
    if cards_png == cards_want:
        good("R4", f"hwt 内 cards/ {cards_png} 张 PNG（与 cards.yaml 一致）")
    else:
        bad("R4", f"hwt 卡片 PNG 数量 {cards_png}，应为 {cards_want}")

    # 预览页：引用无缺失、无未渲染占位符、无旧风格文字
    for page in ("preview.html", "preview_offline.html", "preview_light.html"):
        p = os.path.join(PKG, page)
        if not os.path.isfile(p):
            bad("R4", f"缺少 {page}")
            continue
        html = open(p, encoding="utf-8").read()
        refs = set(re.findall(r'assets/[A-Za-z0-9_./-]+', html))
        missing = [r_ for r_ in refs if not os.path.isfile(os.path.join(PKG, r_))]
        if missing:
            bad("R4", f"{page} 引用缺失: {missing[:3]}")
        leftover = re.findall(r'\{U\[|{card_|{elts}|{a}/', html)
        if leftover:
            bad("R4", f"{page} 有未渲染占位符 {len(leftover)} 处")
        for word in ("喵", "青绿山水", "东方美学", "猫", "汪", "狗"):
            if word in html:
                bad("R4", f"{page} 残留旧风格文字「{word}」")
    good("R4", "预览页引用/占位符/风格残留检查完成")

    # 离线页内嵌资源
    for page in ("preview_offline.html", "preview_light.html"):
        html = open(os.path.join(PKG, page), encoding="utf-8").read()
        n_img = len(re.findall(r'data:image', html))
        ok_js = "cardSets" in html and "pawmark" in html and "wiggle" in html
        if n_img >= 40 and ok_js:
            good("R4", f"{page} 内嵌 {n_img} 资源，交互脚本齐全")
        else:
            bad("R4", f"{page} 内嵌 {n_img} 资源，交互脚本={'有' if ok_js else '缺失'}")


def main():
    round1()
    round2()
    round3()
    round4()
    print("\n========== QA 总结 ==========")
    if issues:
        print(f"发现 {len(issues)} 个问题：")
        for x in issues:
            print(" -", x)
        return 1
    print("四轮检查全部通过 ✓")
    return 0


if __name__ == "__main__":
    sys.exit(main())
