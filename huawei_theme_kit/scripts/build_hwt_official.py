#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
按华为官方真实主题结构打包 hwt（格式参照官方免费主题样本逆向）。

与自研"素材版"包的区别：
  - description.xml（HwTheme XML，非 JSON）
  - icons 是嵌套 zip：<包名>.png ×30
  - com.huawei.android.launcher 嵌套 zip（桌面组件配色 theme.xml）
  - wallpaper/home_wallpaper_0.jpg + lockscreen_0.jpg + cover 系列
  - preview/ 五张标准预览图

输出：
  output/theme_package/汪汪星球_标准格式.hwt
"""
import glob
import io
import os
import shutil
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELIVER = os.path.join(ROOT, "output", "deliver")
OUT = os.path.join(ROOT, "output", "theme_package")

FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

TITLE = "锤锤乐"
TITLE_CN = "锤锤乐 · 萌地鼠打地鼠"
AUTHOR = "ComfyUI 主题工坊"

# 与 build_theme_package.py 的 APPS 包名映射保持一致
APPS = {
    "wechat": "com.tencent.mm", "qq": "com.tencent.mobileqq",
    "alipay": "com.eg.android.AlipayGphone", "taobao": "com.taobao.taobao",
    "jd": "com.jingdong.app.mall", "douyin": "com.ss.android.ugc.aweme",
    "kuaishou": "com.smile.gifmaker", "xiaohongshu": "com.xingin.xhs",
    "bilibili": "tv.danmaku.bili", "weibo": "com.sina.weibo",
    "baidu": "com.baidu.searchbox", "amap": "com.autonavi.minimap",
    "meituan": "com.sankuai.meituan", "dianping": "com.dianping.v1",
    "ctrip": "ctrip.android.view", "rail12306": "com.MobileTicket",
    "dingtalk": "com.alibaba.android.rimet", "tencentmeeting": "com.tencent.wework",
    "wps": "cn.wps.moffice_eng", "neteasemusic": "com.netease.cloudmusic",
    "qqmusic": "com.tencent.qqmusic", "iqiyi": "com.qiyi.video",
    "tencentvideo": "com.tencent.qqlive", "youku": "com.youku.phone",
    "zhihu": "com.zhihu.android", "toutiao": "com.ss.android.article.news",
    "pinduoduo": "com.xunmeng.pinduoduo", "didi": "com.sdu.didi.psnger",
    "honorofkings": "com.tencent.tmgp.sgame", "yuanmeng": "com.tencent.tmgp.yuanmengzx",
}
DOCK = ["wechat", "alipay", "amap", "neteasemusic"]
GRID = [k for k in APPS if k not in DOCK][:20]

DESCRIPTION_XML = """<?xml version="1.0" encoding="UTF-8"?>
<HwTheme>
    <title>{title}</title>
    <title-cn>{title_cn}</title-cn>
    <author>{author}</author>
    <designer>{author}</designer>
    <screen>FHD</screen>
    <version>5.0.5</version>
    <font>Default</font>
    <font-cn>默认</font-cn>
</HwTheme>"""

LAUNCHER_XML = """<?xml version="1.0" encoding="utf-8"?>
<hwthemes>
    <!-- 桌面图标投影 -->
    <color name="icon_shadow">#00000000</color>
    <!-- 一键清理字体颜色 -->
    <color name="widget_text_color">#FFFFFFFF</color>
</hwthemes>"""

UNLOCK_XML = """<?xml version="1.0" encoding="utf-8"?>
<HWTheme>
   <item style="magazine"/>
</HWTheme>"""


def icon_path(app):
    import glob
    return sorted(glob.glob(os.path.join(DELIVER, "icons", "256", f"{app}_*.png")))[0]


def font(size, bold=True):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def wall_desktop():
    hits = [h for h in glob.glob(os.path.join(DELIVER, "wallpapers",
                                              "meadow_day_desktop_*.jpg"))]
    return Image.open(hits[0]).convert("RGB")


def wall_lock():
    hits = [h for h in glob.glob(os.path.join(DELIVER, "wallpapers",
                                              "meadow_day_mobile_*.jpg"))]
    return Image.open(hits[0]).convert("RGB")


def compose_desktop_preview(wall):
    """1080×2340 桌面合成：状态栏 + 时钟 + 4×5 图标 + dock + 指示点。"""
    W, H = 1080, 2340
    im = wall.resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(im, "RGBA")
    mask_r = Image.new("L", (132, 132), 0)
    ImageDraw.Draw(mask_r).rounded_rectangle([0, 0, 131, 131], radius=30, fill=255)
    d.text((48, 22), "12:30", font=font(44), fill=(255, 255, 255),
           stroke_width=2, stroke_fill=(60, 60, 60))
    d.text((52, 150), "12:30", font=font(150), fill=(255, 255, 255),
           stroke_width=6, stroke_fill=(50, 50, 50))
    d.text((56, 330), "11月18日 周三", font=font(46, False), fill=(255, 255, 255),
           stroke_width=3, stroke_fill=(50, 50, 50))
    cell_w, cell_h = W // 4, 300
    y0 = 620
    for idx, app in enumerate(GRID):
        r, c = divmod(idx, 4)
        cx = c * cell_w + cell_w // 2
        cy = y0 + r * cell_h
        ic = Image.open(icon_path(app)).convert("RGB").resize((132, 132),
                                                              Image.LANCZOS)
        im.paste(ic, (cx - 66, cy - 66), mask_r)
        from build_theme_package import APPS
        d.text((cx, cy + 84), APPS[app][0], font=font(34, False),
               fill=(255, 255, 255), anchor="ma",
               stroke_width=3, stroke_fill=(50, 50, 50))
    for i in range(4):
        x = W // 2 - 36 + i * 24
        r = 6 if i == 0 else 4
        d.ellipse([x - r, 2168 - r, x + r, 2168 + r],
                  fill=(255, 255, 255) if i == 0 else (255, 255, 255, 110))
    bar = Image.new("RGBA", (W - 80, 210), (255, 255, 255, 46))
    m = Image.new("L", bar.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, bar.size[0] - 1, 209],
                                        radius=48, fill=255)
    im.paste(bar, (40, 2060), m)
    step = bar.size[0] // 4
    for i, app in enumerate(DOCK):
        cx = 40 + step * i + step // 2
        ic = Image.open(icon_path(app)).convert("RGB").resize((128, 128),
                                                              Image.LANCZOS)
        im.paste(ic, (cx - 64, 2100), mask_r.resize((128, 128)))
    return im


def compose_lock_preview(wall):
    import numpy as np
    W, H = 1080, 2340
    im = wall.resize((W, H), Image.LANCZOS)
    arr = np.asarray(im).astype(np.float32)
    alpha = np.clip(np.linspace(0.42, 0.0, 760), 0, 1)[:, None, None]
    arr[:760] = arr[:760] * (1 - alpha) + np.array([8, 12, 16]) * alpha
    im = Image.fromarray(arr.astype(np.uint8), "RGB")
    d = ImageDraw.Draw(im, "RGBA")
    d.text((48, 22), "12:30", font=font(44), fill=(255, 255, 255),
           stroke_width=2, stroke_fill=(60, 60, 60))
    d.text((52, 260), "12:30", font=font(190), fill=(255, 255, 255),
           stroke_width=7, stroke_fill=(50, 50, 50))
    d.text((56, 500), "11月18日 星期三", font=font(52, False), fill=(255, 255, 255),
           stroke_width=3, stroke_fill=(50, 50, 50))
    d.text((W // 2, 2180), "上滑解锁", font=font(40, False), fill=(255, 255, 255),
           anchor="ma", stroke_width=3, stroke_fill=(50, 50, 50))
    return im


def compose_widget_preview(wall):
    """卡片预览：壁纸 + 三张百变卡片摆件。"""
    W, H = 1080, 2340
    im = wall.resize((W, H), Image.LANCZOS).convert("RGBA")
    cards = sorted(glob.glob(os.path.join(DELIVER, "cards", "*.png")))
    sq = [c for c in cards if "tall" not in c][:3]
    tall = [c for c in cards if "tall" in c][:1]
    pos, sizes = [(90, 200), (W - 90, 200), (W // 2, 620)], 300
    for c, p in zip(sq, pos):
        im_c = Image.open(c).convert("RGBA")
        im_c.thumbnail((sizes, sizes), Image.LANCZOS)
        im.alpha_composite(im_c, (p[0] - im_c.size[0] // 2, p[1]))
    if tall:
        im_c = Image.open(tall[0]).convert("RGBA")
        im_c.thumbnail((420, 840), Image.LANCZOS)
        im.alpha_composite(im_c, (W - im_c.size[0] - 60, H - im_c.size[1] - 700))
    return im.convert("RGB")


def main():
    pkg = os.path.join(OUT, "_hwt_official_stage")
    if os.path.isdir(pkg):
        shutil.rmtree(pkg)
    os.makedirs(pkg)

    wall_d = wall_desktop()
    wall_l = wall_lock()

    # description.xml
    with open(os.path.join(pkg, "description.xml"), "w", encoding="utf-8-sig") as f:
        f.write(DESCRIPTION_XML.format(title=TITLE, title_cn=TITLE_CN, author=AUTHOR))

    # icons 嵌套 zip
    icons_buf = io.BytesIO()
    with zipfile.ZipFile(icons_buf, "w", zipfile.ZIP_DEFLATED) as z:
        for app, pkgname in APPS.items():
            z.write(icon_path(app), f"{pkgname}.png")
    with open(os.path.join(pkg, "icons"), "wb") as f:
        f.write(icons_buf.getvalue())

    # launcher 嵌套 zip（组件配色）
    launcher_buf = io.BytesIO()
    with zipfile.ZipFile(launcher_buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("theme.xml", LAUNCHER_XML)
    with open(os.path.join(pkg, "com.huawei.android.launcher"), "wb") as f:
        f.write(launcher_buf.getvalue())

    # unlock / wallpaper / preview
    os.makedirs(os.path.join(pkg, "unlock"), exist_ok=True)
    with open(os.path.join(pkg, "unlock", "theme.xml"), "w", encoding="utf-8-sig") as f:
        f.write(UNLOCK_XML)

    wp = os.path.join(pkg, "wallpaper")
    os.makedirs(wp, exist_ok=True)
    home = wall_d.copy()
    home.thumbnail((2160, 2160), Image.LANCZOS)
    home.save(os.path.join(wp, "home_wallpaper_0.jpg"), quality=90)
    wall_l.save(os.path.join(wp, "lockscreen_0.jpg"), quality=92)
    cover = wall_d.copy()
    cover.thumbnail((480, 480), Image.LANCZOS)
    cover.save(os.path.join(wp, "cover_wallpaper_0.jpg"), quality=88)
    blur = cover.filter(ImageFilter.GaussianBlur(12))
    blur.save(os.path.join(wp, "cover_blurwallpaper_0.jpg"), quality=88)

    pv = os.path.join(pkg, "preview")
    os.makedirs(pv, exist_ok=True)
    compose_desktop_preview(wall_l).save(os.path.join(pv, "preview_icons_0.jpg"),
                                         quality=90)
    compose_lock_preview(wall_l).save(os.path.join(pv, "preview_unlock_0.jpg"),
                                      quality=90)
    compose_widget_preview(wall_l).save(os.path.join(pv, "preview_widget_0.jpg"),
                                        quality=90)
    cover = wall_d.copy()
    cover.thumbnail((600, 840), Image.LANCZOS)
    cover.save(os.path.join(pv, "cover.jpg"), quality=90)
    small = Image.open(icon_path("wechat")).convert("RGB")
    small.thumbnail((120, 120), Image.LANCZOS)
    small.save(os.path.join(pv, "icon_small.jpg"), quality=90)

    # 额外交付物（引擎忽略不影响；用户可在文件管理中直接取用）
    # layered 的 PNG 较大，改由 theme_bundle.zip 交付，官方包只带 cards
    for src_folder, dst in ((os.path.join(DELIVER, "cards"), "cards"),):
        if os.path.isdir(src_folder):
            shutil.copytree(src_folder, os.path.join(pkg, dst),
                            dirs_exist_ok=True,
                            ignore=lambda d, names: [n for n in names
                                                     if n == "manifest.json"])
    install_md = os.path.join(ROOT, "INSTALL.md")
    if os.path.isfile(install_md):
        shutil.copy2(install_md, os.path.join(pkg, "INSTALL.md"))

    hwt = os.path.join(OUT, f"{TITLE}_标准格式.hwt")
    if os.path.exists(hwt):
        os.remove(hwt)
    with zipfile.ZipFile(hwt, "w", zipfile.ZIP_DEFLATED) as z:
        for parent, _, files in os.walk(pkg):
            for fn in sorted(files):
                full = os.path.join(parent, fn)
                z.write(full, os.path.relpath(full, pkg))
    print("标准格式 hwt:", hwt, f"({os.path.getsize(hwt)/1e6:.1f}MB)")
    print("结构:")
    with zipfile.ZipFile(hwt) as z:
        for n in z.namelist()[:8]:
            print("  ", n)
        print("   ... 共", len(z.namelist()), "项")


if __name__ == "__main__":
    main()
