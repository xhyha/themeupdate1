#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
创意风格演示：三个候选方向各生成 3 图标 + 1 壁纸，输出对比海报。

用法：
  python3 scripts/demo_styles.py                # 全部三个风格
  python3 scripts/demo_styles.py --styles cyber,candy
  python3 scripts/demo_styles.py --seed 7

产物：
  ComfyUI output/demo/<style>/icon_<n>.png, wallpaper.png
  output/deliver_demo/styles_sheet.png       对比海报
"""
import argparse
import copy
import glob
import json
import os
import sys
import time

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_client as cc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API_ICON = os.path.join(ROOT, "workflows", "api", "icon_master.json")
API_WALL = os.path.join(ROOT, "workflows", "api", "wallpaper_mobile.json")
DEMO_COMFY = "/root/ComfyUI/output/demo"
SHEET = os.path.join(ROOT, "output", "deliver_demo", "styles_sheet.png")
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"

from demo_styles_extra import EXTRA_STYLES




NEG = ("低分辨率，低画质，模糊，噪点，文字，字母，数字，水印，签名，变形，"
       "脏边，裁切，多个主体，人物")

STYLES = {
    "cyber": {
        "name": "赛博霓虹 · 不夜城",
        "icon_style": (
            "赛博朋克霓虹灯风格应用图标，{subject}。"
            "深蓝黑色玻璃质感底座，青色与品红色霓虹发光描边，反光湿润表面，"
            "雨夜都市氛围，霓虹光晕弥漫，未来感十足，居中构图，超精细。"
            "纯深色背景，图标居中，无文字，无水印。"),
        "wall": (
            "赛博朋克霓虹都市雨夜，竖版满版构图。高耸的摩天楼上布满青色品红霓虹招牌，"
            "湿润的街道倒映着霓虹光，一只佩戴发光项圈的机械狐狸剪影坐在天台边缘俯瞰城市，"
            "雨丝与光晕交织，电影级氛围，超精细，8K。无文字，无水印，无边框。"),
        "icons": [
            ("两只霓虹描边的对话气泡，气泡缝隙流动着青色电光", "微信"),
            ("一枚发光的黑胶唱片，唱针是品红激光束，音符化作霓虹光点", "音乐"),
            ("霓虹描边的复古相机，镜头是发光的青色虹膜，闪光灯.emit品红光晕", "相机"),
        ],
    },
    "candy": {
        "name": "糖果甜品屋",
        "icon_style": (
            "马卡龙甜品风格应用图标，{subject}。"
            "糖霜饼干质感底座，草莓粉、薄荷绿、香草黄马卡龙配色，"
            "奶油裱花细节，糖果珠珠装饰，柔光打光，甜甜的治愈感，居中构图，超精细。"
            "纯色柔和背景，图标居中，无文字，无水印。"),
        "wall": (
            "梦幻糖果甜品小镇，竖版满版构图。姜饼屋房子顶着奶油裱花屋顶，"
            "彩虹糖铺成的铁轨上开着一辆甜甜圈小火车，巧克力河缓缓流过，"
            "棉花糖云朵飘在香草天空，棒棒糖树苗，糖果色治愈系插画，超精细，8K。无文字，无水印。"),
        "icons": [
            ("糖霜饼干做的对话气泡，边缘奶油裱花，撒彩色糖珠", "微信"),
            ("棒棒糖造型的音符，螺旋糖果纹路，绕着奶油丝带", "音乐"),
            ("华夫饼机身的小相机，镜头是巧克力豆，闪光灯是草莓糖", "相机"),
        ],
    },
    "pixel": {
        "name": "像素冒险",
        "icon_style": (
            "16-bit 复古像素风格应用图标，{subject}。"
            "清晰的像素块（大而整齐的 pixel art），怀旧游戏机配色（靛蓝夜空、草绿、暖橙、砖红），"
            "少量 dithering 渐变，深色像素底座边框，居中构图，经典像素游戏图标设计。"
            "纯深色背景，图标居中，无文字，无水印。"),
        "wall": (
            "16-bit 复古像素游戏画面，竖版满版构图。像素星空下的像素小镇，"
            "像素冒险者背着背包站在草坡上眺望，远处有像素火山与城堡，萤火虫像素点在草丛闪烁，"
            "怀旧游戏配色，清晰的像素块与 dithering，经典 JRPG 夜晚场景。无文字，无水印，无边框。"),
        "icons": [
            ("像素剑与盾交叉，盾面有一颗像素红心，剑身反光", "冒险"),
            ("像素小屋，屋顶烟囱冒出像素炊烟，窗户透出暖光", "小屋"),
            ("像素飞空艇悬浮在像素云上，螺旋桨旋转动画帧感", "飞艇"),
        ],
    },
}


from demo_styles_plush import EXTRA_PLUSH_STYLES

STYLES.update(EXTRA_STYLES)
STYLES.update(EXTRA_PLUSH_STYLES)


def find(prompt, cls):
    hits = [k for k, v in prompt.items() if v.get("class_type") == cls]
    return hits[0]


def gen_icon(style, subject, seed, prefix):
    p = json.load(open(API_ICON, encoding="utf-8"))
    p[find(p, "TextEncodeQwenImage21")]["inputs"]["prompt"] = \
        style["icon_style"].format(subject=subject)
    p[find(p, "TextEncodeQwenImage21")]["inputs"]["negative_prompt"] = NEG
    p[find(p, "KSampler")]["inputs"]["seed"] = seed
    p[find(p, "SaveImage")]["inputs"]["filename_prefix"] = prefix
    pid = cc.submit(p)
    item = cc.wait(pid, timeout=600, verbose=False)
    outs = cc.outputs(item)
    return outs[0][0] if outs else None


def gen_wall(style, seed, prefix):
    p = json.load(open(API_WALL, encoding="utf-8"))
    for k, v in p.items():
        if v["class_type"] == "TextEncodeQwenImage21":
            v["inputs"]["prompt"] = style["wall"]
            v["inputs"]["negative_prompt"] = NEG
        if v["class_type"] == "KSampler":
            v["inputs"]["seed"] = seed
        if v["class_type"] == "SaveImage":
            v["inputs"]["filename_prefix"] = prefix
    pid = cc.submit(p)
    item = cc.wait(pid, timeout=900, verbose=False)
    outs = cc.outputs(item)
    return outs[0][0] if outs else None


def font(size):
    return ImageFont.truetype(FONT_BOLD, size)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--styles", default="cyber,candy,pixel")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()
    wanted = [s.strip() for s in args.styles.split(",") if s.strip() in STYLES]

    os.makedirs(DEMO_COMFY, exist_ok=True)
    os.makedirs(os.path.dirname(SHEET), exist_ok=True)

    tiles = []  # (名称, [icon 256s], wall 300x650)
    for si, sid in enumerate(wanted):
        style = STYLES[sid]
        print(f"\n===== {style['name']} =====")
        icon_256 = []
        for i, (subject, app) in enumerate(style["icons"], 1):
            prefix = f"demo/{sid}/icon_{i}"
            out = gen_icon(style, subject, args.seed * 100 + si * 10 + i, prefix)
            im = Image.open(out).convert("RGB")
            im.thumbnail((256, 256), Image.LANCZOS)
            icon_256.append(im)
            print(f"  图标{i} {app} ✓")
        wp = gen_wall(style, args.seed * 100 + 99, f"demo/{sid}/wallpaper")
        wim = Image.open(wp).convert("RGB")
        wim.thumbnail((300, 650), Image.LANCZOS)
        print(f"  壁纸 ✓")
        tiles.append((style["name"], icon_256, wim))

    # 拼对比海报：每列一个风格（图标行 + 壁纸）
    col_w, wall_h, pad = 330, 650, 18
    icon_row_h = 280
    sheet = Image.new("RGB", (col_w * len(tiles) + pad * (len(tiles) + 1),
                              icon_row_h + wall_h + pad * 4 + 70), (18, 20, 24))
    d = ImageDraw.Draw(sheet)
    for i, (name, icons, wall) in enumerate(tiles):
        x0 = pad + i * (col_w + pad)
        d.text((x0, pad), f"{i+1}. {name}", font=font(30), fill=(240, 240, 240))
        for j, ic in enumerate(icons):
            ix = x0 + 10 + j * (col_w - 20) // 3
            sheet.paste(ic, (ix, pad + 48 + (icon_row_h - 48 - ic.size[1]) // 2))
        sheet.paste(wall, (x0 + (col_w - wall.size[0]) // 2,
                           pad + icon_row_h + 30))
    sheet.save(SHEET, optimize=True)
    print("\n对比海报 ->", SHEET)


if __name__ == "__main__":
    main()