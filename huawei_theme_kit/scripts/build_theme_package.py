#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 output/deliver 里的素材打包成华为主题包（.hwt），并生成浏览器预览页。

产出：
  output/theme_package/国风青绿.hwt      主题包（zip 格式）
  output/theme_package/preview.html      浏览器预览页（锁屏/桌面/动态三视图）
  output/theme_package/assets/           预览页引用的图片与视频
  output/theme_package/preview_*.jpg     合成的桌面/锁屏预览图

.hwt 结构按社区通用的 EMUI/HarmonyOS 主题格式组织（zip + description.json
+ wallpaper_*.jpg + lockscreen_*.jpg + icons/<包名>.png + preview_*.jpg）。
不同 HarmonyOS 版本对 description.json 字段要求略有差异，真机安装如遇
解析问题，以设备可识别的模板主题解包后对照调整即可。
"""
import json
import os
import shutil
import zipfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELIVER = os.path.join(ROOT, "output", "deliver")
OUT = os.path.join(ROOT, "output", "theme_package")
ASSETS = os.path.join(OUT, "assets")

FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

THEME_NAME = "锤锤乐 · 萌地鼠打地鼠"
THEME_AUTHOR = "ComfyUI 主题工坊"

# 应用 id -> (中文名, Android 包名)。包名为社区常用映射，个别应用
# （如元梦之星）请以真机实际包名为准。
APPS = {
    "wechat":          ("微信", "com.tencent.mm"),
    "qq":              ("QQ", "com.tencent.mobileqq"),
    "alipay":          ("支付宝", "com.eg.android.AlipayGphone"),
    "taobao":          ("淘宝", "com.taobao.taobao"),
    "jd":              ("京东", "com.jingdong.app.mall"),
    "douyin":          ("抖音", "com.ss.android.ugc.aweme"),
    "kuaishou":        ("快手", "com.smile.gifmaker"),
    "xiaohongshu":     ("小红书", "com.xingin.xhs"),
    "bilibili":        ("哔哩哔哩", "tv.danmaku.bili"),
    "weibo":           ("微博", "com.sina.weibo"),
    "baidu":           ("百度", "com.baidu.searchbox"),
    "amap":            ("高德地图", "com.autonavi.minimap"),
    "meituan":         ("美团", "com.sankuai.meituan"),
    "dianping":        ("大众点评", "com.dianping.v1"),
    "ctrip":           ("携程", "ctrip.android.view"),
    "rail12306":       ("铁路12306", "com.MobileTicket"),
    "dingtalk":        ("钉钉", "com.alibaba.android.rimet"),
    "tencentmeeting":  ("腾讯会议", "com.tencent.wework"),
    "wps":             ("WPS", "cn.wps.moffice_eng"),
    "neteasemusic":    ("网易云音乐", "com.netease.cloudmusic"),
    "qqmusic":         ("QQ音乐", "com.tencent.qqmusic"),
    "iqiyi":           ("爱奇艺", "com.qiyi.video"),
    "tencentvideo":    ("腾讯视频", "com.tencent.qqlive"),
    "youku":           ("优酷", "com.youku.phone"),
    "zhihu":           ("知乎", "com.zhihu.android"),
    "toutiao":         ("今日头条", "com.ss.android.article.news"),
    "pinduoduo":       ("拼多多", "com.xunmeng.pinduoduo"),
    "didi":            ("滴滴出行", "com.sdu.didi.psnger"),
    "honorofkings":    ("王者荣耀", "com.tencent.tmgp.sgame"),
    "yuanmeng":        ("元梦之星", "com.tencent.tmgp.yuanmengzx"),
}

DOCK = ["wechat", "alipay", "amap", "neteasemusic"]
GRID = [k for k in APPS if k not in DOCK][:20]  # 桌面 4×5


def icon_path(app_id):
    """按前缀匹配图标文件（批量重跑后编号可能不是 00001）。"""
    import glob
    hits = sorted(glob.glob(os.path.join(DELIVER, "icons", "256", f"{app_id}_*.png")))
    if not hits:
        raise FileNotFoundError(app_id)
    return hits[0]


def wallpapers():
    """[(桌面3120²路径, 锁屏1080×2340路径, 主题id)]，按主题 id 对齐。"""
    desk = {os.path.basename(p).split("_desktop_")[0]: p
            for p in _glob_jpg("wallpapers", "desktop")}
    lock = {os.path.basename(p).split("_mobile_")[0]: p
            for p in _glob_jpg("wallpapers", "mobile")}
    pairs = []
    for i, tid in enumerate(sorted(set(desk) & set(lock)), 1):
        pairs.append((desk[tid], lock[tid], tid, i))
    return pairs


def _glob_jpg(sub, tag):
    import glob
    return sorted(glob.glob(os.path.join(DELIVER, sub, f"*_{tag}_*.jpg")))


def font(size, bold=True):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def draw_status_bar(d, w, time_text="12:30"):
    """鸿蒙状态栏：左时间，右信号/wifi/电量。"""
    y = 22
    d.text((48, y), time_text, font=font(44), fill=(255, 255, 255),
           stroke_width=2, stroke_fill=(60, 60, 60))
    x = w - 48
    # 电量
    d.rounded_rectangle([x - 62, y + 10, x, y + 34], radius=6,
                        outline=(255, 255, 255), width=3)
    d.rectangle([x - 58, y + 14, x - 26, y + 30], fill=(255, 255, 255))
    d.rectangle([x, y + 17, x + 6, y + 27], fill=(255, 255, 255))
    x -= 82
    # wifi（三段弧用折线近似）
    for i, r in enumerate((10, 20, 30)):
        d.arc([x - r, y + 30 - r, x + r, y + 30 + r], 215, 325,
              fill=(255, 255, 255), width=4)
    d.ellipse([x - 4, y + 26, x + 4, y + 34], fill=(255, 255, 255))
    x -= 56
    # 信号格
    for i in range(4):
        h = 10 + i * 7
        d.rectangle([x + i * 12, y + 34 - h, x + i * 12 + 8, y + 34],
                    fill=(255, 255, 255))


def compose_desktop_preview(wall, out_path):
    """1080×2340 鸿蒙桌面合成图：状态栏 + 时钟组件 + 图标阵列 + dock。"""
    W, H = 1080, 2340
    im = Image.open(wall).convert("RGB").resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(im, "RGBA")
    draw_status_bar(d, W, "12:30")

    # 大时钟组件（左上）
    d.text((52, 150), "12:30", font=font(150), fill=(255, 255, 255),
           stroke_width=6, stroke_fill=(50, 50, 50))
    d.text((56, 330), "11月13日 周五", font=font(46, False), fill=(255, 255, 255),
           stroke_width=3, stroke_fill=(50, 50, 50))
    d.text((56, 395), "22° 晴 · 空气优", font=font(40, False), fill=(245, 245, 245),
           stroke_width=3, stroke_fill=(50, 50, 50))

    # 图标阵列 4×5
    cell_w, cell_h = W // 4, 300
    y0 = 620
    mask_r = Image.new("L", (132, 132), 0)
    ImageDraw.Draw(mask_r).rounded_rectangle([0, 0, 131, 131], radius=30, fill=255)
    for idx, app in enumerate(GRID):
        r, c = divmod(idx, 4)
        cx = c * cell_w + cell_w // 2
        cy = y0 + r * cell_h
        ic = Image.open(icon_path(app)).convert("RGB").resize((132, 132),
                                                              Image.LANCZOS)
        im.paste(ic, (cx - 66, cy - 66), mask_r)
        label, _ = APPS[app]
        d.text((cx, cy + 84), label, font=font(34, False),
               fill=(255, 255, 255), anchor="ma",
               stroke_width=3, stroke_fill=(50, 50, 50))

    # 页面指示点
    for i in range(4):
        x = W // 2 - 36 + i * 24
        r = 6 if i == 0 else 4
        d.ellipse([x - r, 2168 - r, x + r, 2168 + r],
                  fill=(255, 255, 255) if i == 0 else (255, 255, 255, 110))

    # dock：半透明圆角条 + 4 图标
    bar = Image.new("RGBA", (W - 80, 210), (255, 255, 255, 46))
    mask = Image.new("L", bar.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, bar.size[0] - 1, 209],
                                           radius=48, fill=255)
    im.paste(bar, (40, 2060), mask)
    d.rounded_rectangle([40, 2060, 40 + bar.size[0] - 1, 2269], radius=48,
                        outline=(255, 255, 255, 60), width=2)
    step = bar.size[0] // 4
    for i, app in enumerate(DOCK):
        cx = 40 + step * i + step // 2
        ic = Image.open(icon_path(app)).convert("RGB").resize((128, 128),
                                                              Image.LANCZOS)
        im.paste(ic, (cx - 64, 2100), mask_r.resize((128, 128)))

    im.save(out_path, quality=92)
    return out_path


def compose_lock_preview(wall, out_path):
    """1080×2340 锁屏合成图：大时钟 + 日期，顶部渐变压暗保证文字可读。"""
    import numpy as np
    W, H = 1080, 2340
    im = Image.open(wall).convert("RGB").resize((W, H), Image.LANCZOS)
    vh = 760
    arr = np.asarray(im).astype(np.float32)
    alpha = np.clip(np.linspace(0.42, 0.0, vh), 0, 1)[:, None, None]
    arr[:vh] = arr[:vh] * (1 - alpha) + np.array([8, 12, 16]) * alpha
    im = Image.fromarray(arr.astype(np.uint8), "RGB")
    d = ImageDraw.Draw(im, "RGBA")
    draw_status_bar(d, W, "12:30")
    d.text((52, 260), "12:30", font=font(190), fill=(255, 255, 255),
           stroke_width=7, stroke_fill=(50, 50, 50))
    d.text((56, 500), "11月13日 星期五", font=font(52, False), fill=(255, 255, 255),
           stroke_width=3, stroke_fill=(50, 50, 50))
    d.text((56, 580), "农历 九月廿四", font=font(44, False), fill=(240, 240, 240),
           stroke_width=3, stroke_fill=(50, 50, 50))
    # 底部解锁提示
    d.text((W // 2, 2180), "上滑解锁", font=font(40, False),
           fill=(255, 255, 255), anchor="ma",
           stroke_width=3, stroke_fill=(50, 50, 50))
    im.save(out_path, quality=92)
    return out_path


def build_hwt(pairs, icon_files):
    pkg_dir = os.path.join(OUT, "_hwt_stage")
    if os.path.isdir(pkg_dir):
        shutil.rmtree(pkg_dir)
    icons_dir = os.path.join(pkg_dir, "icons")
    os.makedirs(icons_dir)

    preferred = [x for x in pairs if x[2] == "meadow_day"]
    desk0, lock0, tid, _ = (preferred or pairs)[0]
    shutil.copy2(desk0, os.path.join(pkg_dir, "wallpaper_01.jpg"))
    shutil.copy2(lock0, os.path.join(pkg_dir, "lockscreen_01.jpg"))
    for app, (_, pkg) in APPS.items():
        shutil.copy2(icon_files[app], os.path.join(icons_dir, pkg + ".png"))

    prev_desk = compose_desktop_preview(lock0, os.path.join(pkg_dir, "preview_desktop.jpg"))
    prev_lock = compose_lock_preview(lock0, os.path.join(pkg_dir, "preview_lock.jpg"))

    # 安装指南入包
    install_md = os.path.join(ROOT, "INSTALL.md")
    if os.path.isfile(install_md):
        shutil.copy2(install_md, os.path.join(pkg_dir, "INSTALL.md"))

    # 百变卡片入包
    cards_src = os.path.join(DELIVER, "cards")
    cards_dir_pkg = os.path.join(pkg_dir, "cards")
    card_files = sorted(f for f in os.listdir(cards_src)
                        if f.endswith(".png")) if os.path.isdir(cards_src) else []
    if card_files:
        os.makedirs(cards_dir_pkg, exist_ok=True)
        for fn in card_files:
            shutil.copy2(os.path.join(cards_src, fn),
                         os.path.join(cards_dir_pkg, fn))

    # 分层壁纸（背景层 + 前景元素层 + 合成图）入包
    layered_src = os.path.join(DELIVER, "layered_wallpapers")
    layered_dir = os.path.join(pkg_dir, "layered")
    layered_meta = []
    for theme in ("meadow_day",):
        bgf = os.path.join(layered_src, f"{theme}_mobile_bg.png")
        fgf = os.path.join(layered_src, f"{theme}_mobile_fg.png")
        mgf = os.path.join(layered_src, f"{theme}_mobile_merged.jpg")
        if os.path.isfile(bgf) and os.path.isfile(fgf):
            os.makedirs(layered_dir, exist_ok=True)
            shutil.copy2(bgf, os.path.join(layered_dir, f"{theme}_bg.png"))
            shutil.copy2(fgf, os.path.join(layered_dir, f"{theme}_fg.png"))
            shutil.copy2(mgf, os.path.join(layered_dir, f"{theme}_merged.jpg"))
            shutil.copy2(mgf, os.path.join(pkg_dir, "wallpaper_02.jpg"))
            layered_meta.append({
                "theme": theme,
                "background": f"layered/{theme}_bg.png",
                "foreground": f"layered/{theme}_fg.png",
                "merged": f"layered/{theme}_merged.jpg",
                "size": [1080, 2340],
            })

    description = {
        "name": THEME_NAME,
        "author": THEME_AUTHOR,
        "version": "1.1.0",
        "description": "可爱糖果甜品主题：阳光草坪锤锤场 / 棉花糖天空 / 冰淇淋山谷等 8 款治愈系壁纸，"
                       "软萌萌地鼠游戏图标，共 8 张桌面壁纸、8 张锁屏、30 个三方应用图标，"
                       "附 3D 地鼠分层壁纸与百变卡片（背景层+前景层，支持视差）。",
        "preview": [os.path.basename(prev_desk), os.path.basename(prev_lock)],
        "wallpaper_count": 2,
        "lockscreen_count": 1,
        "icon_count": len(APPS),
        "layered_wallpaper": layered_meta,
        "versatile_cards": {
            "dir": "cards",
            "count": len(card_files),
            "sizes": ["2x2(640x640)", "2x4(640x1280)"],
            "styles": ["时钟x4", "天气x2", "音乐x1", "相册x1", "竖版x3"],
        },
        "generated_by": "ComfyUI（Qwen-Image 2.1 + Wan 2.2）",
    }
    with open(os.path.join(pkg_dir, "description.json"), "w", encoding="utf-8") as f:
        json.dump(description, f, ensure_ascii=False, indent=2)

    hwt = os.path.join(OUT, f"{THEME_NAME.split(' ')[0]}.hwt")
    with zipfile.ZipFile(hwt, "w", zipfile.ZIP_STORED) as z:
        for base, _, files in os.walk(pkg_dir):
            for fn in sorted(files):
                full = os.path.join(base, fn)
                z.write(full, os.path.relpath(full, pkg_dir))
    return hwt, prev_desk, prev_lock


def build_html(pairs, prev_desk, prev_lock, video):
    icons = {app: icon_path(app) for app in APPS}
    desk0, lock0, tid, _ = pairs[0]
    a = "assets"

    grid_html = "".join(
        f'<div class="app"><img src="{a}/icons/{k}.png">'
        f'<span>{APPS[k][0]}</span></div>'
        for k in GRID)
    dock_html = "".join(
        f'<img src="{a}/icons/{k}.png" alt="{APPS[k][0]}">' for k in DOCK)
    all_icons = "".join(
        f'<div class="app"><img src="{a}/icons/{k}.png">'
        f'<span>{APPS[k][0]}</span></div>' for k in APPS)
    elt_names = {"paw_peach": "草莓甜甜圈", "puppy_golden": "螺旋棒棒糖",
                 "puppy_corgi": "樱桃杯子蛋糕", "bone_plush": "马卡龙三叠",
                 "collar_bell": "彩虹拐杖糖", "doghouse": "软糖小熊"}

    def card_uri(cid):
        return f"{a}/cards/{cid}.png"

    card_groups = {
        "card0": ["clock_sleep", "clock_paw", "clock_bone", "clock_house"],
        "card1": ["weather_sun", "weather_rain", "music_headset"],
        "card2": ["clock_tall", "weather_tall", "gallery_tall"],
    }
    card_sets = {k: [card_uri(c) for c in v] for k, v in card_groups.items()}
    card0_0, card1_0, card2_0 = (card_sets["card0"][0],
                                 card_sets["card1"][0],
                                 card_sets["card2"][0])
    card0_set = ",".join(f"'{u}'" for u in card_sets["card0"])
    card1_set = ",".join(f"'{u}'" for u in card_sets["card1"])
    card2_set = ",".join(f"'{u}'" for u in card_sets["card2"])
    mascot = f"{a}/elements/mole_happy.png"
    paw = f"{a}/elements/hammer_plush.png"
    card_gallery = "".join(
        f'<div><div class="elt"><img src="{card_uri(cid)}"></div>'
        f'<div class="eltname">{cid}</div></div>'
        for group in card_groups.values() for cid in group)
    elt_html = "".join(
        f'<div><div class="elt"><img src="{a}/elements/{k}.png"></div>'
        f'<div class="eltname">{v}</div></div>' for k, v in elt_names.items())

    html = f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{THEME_NAME} · 主题预览</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background:#101418; color:#e8eaed; font-family:"PingFang SC",
         "Microsoft YaHei","Noto Sans CJK SC",sans-serif; padding:36px; }}
  h1 {{ font-size:26px; font-weight:600; }}
  .sub {{ color:#9aa0a6; margin:8px 0 32px; font-size:14px; }}
  .row {{ display:flex; gap:44px; flex-wrap:wrap; align-items:flex-start; }}
  .phone {{ width:360px; height:780px; border-radius:44px; padding:10px;
            background:#1c2126; box-shadow:0 24px 60px rgba(0,0,0,.55);
            position:relative; overflow:hidden; flex:none; }}
  .screen {{ position:absolute; inset:10px; border-radius:36px; overflow:hidden;
             background-size:cover; background-position:center; }}
  .cap {{ margin-top:14px; font-size:15px; color:#c8ccd0; text-align:center; }}
  .cap b {{ display:block; color:#e8eaed; font-weight:600; margin-bottom:2px; }}
  /* 状态栏 */
  .status {{ display:flex; justify-content:space-between; align-items:center;
             padding:16px 26px 0; color:#fff; font-size:15px; font-weight:600;
             text-shadow:0 1px 4px rgba(0,0,0,.4); }}
  .status .r {{ letter-spacing:3px; }}
  /* 锁屏 */
  .lock-clock {{ position:absolute; top:110px; left:34px; color:#fff; }}
  .lock-clock .t {{ font-size:76px; font-weight:300; letter-spacing:2px;
                    text-shadow:0 2px 12px rgba(0,0,0,.35); }}
  .lock-clock .d {{ font-size:19px; margin-top:6px; opacity:.92; }}
  .swipe {{ position:absolute; bottom:38px; width:100%; text-align:center;
            color:#fff; font-size:14px; opacity:.85; }}
  /* 桌面 */
  .widget {{ position:absolute; top:64px; left:30px; color:#fff; }}
  .widget .t {{ font-size:58px; font-weight:600; text-shadow:0 2px 10px rgba(0,0,0,.35); }}
  .widget .w {{ font-size:15px; opacity:.95; margin-top:2px; }}
  .grid {{ position:absolute; top:236px; left:0; right:0; bottom:118px;
           display:grid; grid-template-columns:repeat(4,1fr);
           align-content:start; row-gap:18px; padding:12px 4px 0; }}
  .app {{ display:flex; flex-direction:column; align-items:center; gap:5px; }}
  .app img {{ width:58px; height:58px; border-radius:15px; object-fit:cover;
              filter:drop-shadow(0 3px 6px rgba(0,0,0,.35)); }}
  .app span {{ font-size:12px; color:#fff; text-shadow:0 1px 3px rgba(0,0,0,.55); }}
  .dots {{ position:absolute; bottom:104px; width:100%; text-align:center; }}
  .dots i {{ display:inline-block; width:6px; height:6px; border-radius:50%;
             background:rgba(255,255,255,.4); margin:0 4px; }}
  .dots i:first-child {{ background:#fff; }}
  .dock {{ position:absolute; left:14px; right:14px; bottom:22px; height:74px;
           border-radius:22px; background:rgba(255,255,255,.16);
           backdrop-filter:blur(6px); display:flex; align-items:center;
           justify-content:space-around; }}
  .dock img {{ width:52px; height:52px; border-radius:13px; }}
  /* 动态壁纸 */
  .screen video {{ width:100%; height:100%; object-fit:cover; }}
  .badge {{ position:absolute; top:60px; left:50%; transform:translateX(-50%);
            background:rgba(0,0,0,.45); color:#fff; font-size:12px;
            padding:5px 14px; border-radius:999px; }}
  /* 图标总览 */
  .panel {{ margin-top:40px; background:#161b20; border-radius:24px; padding:28px; }}
  .panel h2 {{ font-size:18px; font-weight:600; margin-bottom:18px; }}
  .sheet {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(96px,1fr));
            gap:20px 8px; }}
  .sheet .app img {{ width:64px; height:64px; }}
  .wide {{ display:flex; gap:24px; flex-wrap:wrap; margin-top:40px; }}
  .wide img {{ width:min(420px,100%); border-radius:18px; }}
  .note {{ color:#9aa0a6; font-size:13px; margin-top:26px; line-height:1.8; }}
  .cards-wrap {{ position:absolute; top:70px; left:14px; right:14px; display:flex;
                 gap:10px; flex-wrap:wrap; justify-content:center; }}
  .card {{ border-radius:18%; box-shadow:0 6px 14px rgba(0,0,0,.28); cursor:pointer;
           transition:transform .18s; }}
  .card:hover {{ transform:scale(1.05) rotate(-1deg); }}
  .card.pop {{ animation:pop .35s ease; }}
  @keyframes pop {{ 0%{{transform:scale(.9)}} 55%{{transform:scale(1.08)}} 100%{{transform:scale(1)}} }}
  .card.wgt {{ width:46%; }}
  .card.tall {{ width:64%; }}
  .dog-mascot {{ position:absolute; right:10px; bottom:96px; width:86px; cursor:pointer;
                 transition:transform .2s; }}
  .dog-mascot img {{ width:100%; border-radius:40%; }}
  .dog-mascot.wiggle {{ animation:wig .5s ease; }}
  @keyframes wig {{ 0%{{transform:rotate(0)}} 25%{{transform:rotate(-8deg) scale(1.06)}}
                   60%{{transform:rotate(8deg)}} 100%{{transform:rotate(0)}} }}
  .heart {{ position:absolute; font-size:22px; animation:rise 1s ease-out forwards;
            pointer-events:none; }}
  @keyframes rise {{ to {{ transform:translateY(-70px) scale(1.4); opacity:0; }} }}
  .pawmark {{ position:absolute; width:44px; opacity:.85; pointer-events:none;
              animation:pawfade 1.1s ease-out forwards; }}
  @keyframes pawfade {{ 0%{{transform:scale(.4) rotate(var(--rot)); opacity:0}}
                       30%{{opacity:.9; transform:scale(1.05) rotate(var(--rot))}}
                       100%{{transform:scale(1) rotate(var(--rot)); opacity:0}} }}
  .app img {{ transition:transform .15s; cursor:pointer; }}
  .app img:hover {{ transform:translateY(-4px) scale(1.06); }}
  .eltgrid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(140px,1fr));
              gap:14px; }}
  .elt {{ background:repeating-conic-gradient(#222a31 0 25%, #2a333b 0 50%) 0/20px 20px;
          border-radius:14px; display:flex; align-items:center; justify-content:center;
          padding:10px; }}
  .elt img {{ max-width:100%; max-height:150px; }}
  .eltname {{ text-align:center; color:#c8ccd0; font-size:12px; margin-top:6px; }}
</style>
</head>
<body>
  <h1>{THEME_NAME}</h1>
  <div class="sub">{THEME_AUTHOR} · HarmonyOS 5/6 规范素材 · Qwen-Image 2.1 + Wan 2.2 生成 · 30 图标 / 8 壁纸 / 动态壁纸</div>

  <div class="row">
    <div><div class="phone"><div class="screen" style="background-image:url('{a}/lock_meadow_day.jpg')">
      <div class="status"><span>12:30</span><span class="r">▮▮ ᯤ ▉</span></div>
      <div class="lock-clock"><div class="t">12:30</div>
        <div class="d">11月13日 星期五 · 农历九月廿四</div></div>
      <div class="swipe">上滑解锁</div>
    </div></div><div class="cap"><b>锁屏</b>水墨/青绿锁屏壁纸 + 大时钟</div></div>

    <div><div class="phone"><div class="screen" style="background-image:url('{a}/lock_meadow_day.jpg')">
      <div class="status"><span>12:30</span><span class="r">▮▮ ᯤ ▉</span></div>
      <div class="widget"><div class="t">12:30</div>
        <div class="w">11月13日 周五 · 22° 晴 · 空气优</div></div>
      <div class="grid">{grid_html}</div>
      <div class="dots"><i></i><i></i><i></i><i></i></div>
      <div class="dock">{dock_html}</div>
    </div></div><div class="cap"><b>桌面</b>4×5 图标阵列 + dock + 页面指示点</div></div>

    <div><div class="phone"><div class="screen">
      <video src="{a}/live_wallpaper.mp4" autoplay loop muted playsinline></video>
      <div class="badge">动态壁纸 · 回文无缝循环</div>
    </div></div><div class="cap"><b>动态壁纸</b>Wan 14B 生成 · 1080×2340 · 18s · H.264</div></div>
  </div>

  <div class="wide">
    <div><img src="{a}/desk_meadow_day.jpg" alt="桌面壁纸"><div class="cap"><b>桌面壁纸 3120×3120</b>阳光草坪锤锤场</div></div>
    <div><img src="{a}/preview_desktop.jpg" alt="桌面合成预览"><div class="cap"><b>真机效果预览图</b>随 .hwt 打包的 preview_desktop.jpg</div></div>
  </div>

  <div class="panel">
    <h2>百变卡片 · 点一下换一款</h2>
    <div class="row">
      <div><div class="phone"><div class="screen" id="cardDesk" style="background-image:url('{a}/lock_meadow_day.jpg')">
        <div class="status"><span>12:30</span><span>▮▮ ᯤ ▉</span></div>
        <div class="cards-wrap">
          <img class="card wgt" id="card0" src="{card0_0}" title="点击切换样式">
          <img class="card wgt" id="card1" src="{card1_0}" title="点击切换样式">
          <img class="card tall" id="card2" src="{card2_0}" title="点击切换样式">
        </div>
        <div class="dots"><i></i><i></i><i></i><i></i></div>
        <div class="dog-mascot" id="mascot"><img src="{mascot}"></div>
      </div></div>
      <div class="cap"><b>百变卡片 · 可交互</b>
        点卡片循环切换款式（时钟×4 / 天气×2 / 音乐），点右下角甜品摸摸有彩蛋，
        在桌面上任意点击会出现甜甜圈印记。</div></div>

      <div style="flex:1;min-width:300px">
        <div class="cardgrid">{card_gallery}</div>
        <div class="note" style="margin-top:14px">全部卡片为圆角透明 PNG（640² / 640×1280），已随主题包交付于 cards/ 目录，
        HarmonyOS 长按桌面卡片即可套用。时钟数字由系统叠加，卡面保持无字设计。</div>
      </div>
    </div>
  </div>

  <div class="panel">
    <h2>3D 糖果元素 · 分层壁纸（前景层可开关 + 点点彩蛋）</h2>
    <div class="row">
      <div><div class="phone"><div class="screen" style="background:#0e1216">
        <img id="layerBg" src="{a}/meadow_day_mobile_bg.png" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover">
        <img id="layerFg" src="{a}/meadow_day_mobile_fg.png" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;transition:opacity .35s">
        <div class="badge">勾选下方开关体验分层</div>
      </div></div>
      <div class="cap"><b>分层壁纸 · 阳光草坪锤锤场</b>
        <label style="display:flex;gap:8px;align-items:center;justify-content:center;margin-top:8px;cursor:pointer">
          <input type="checkbox" id="fgToggle" checked> 显示前景元素层（3D 毛球）</label>
      </div></div>
      <div style="flex:1;min-width:300px">
        <div class="eltgrid">{elt_html}</div>
        <div class="note" style="margin-top:14px">元素为透明 PNG（绿幕抠图管线：纯绿底生成 → 角点泛洪 + HSV 色度键控）。
        前景层内含柔投影与光斑；试试在左侧桌面屏幕上**点一点**，会掉落甜甜圈印记～</div>
      </div>
    </div>
  </div>

  <div class="panel">
    <h2>30 个应用图标（含分层文件）</h2>
    <div class="sheet">{all_icons}</div>
  </div>

  <script>
    const t = document.getElementById('fgToggle'), f = document.getElementById('layerFg');
    t.addEventListener('change', () => {{ f.style.opacity = t.checked ? 1 : 0; }});

    // 百变卡片：点击循环款式
    const cardSets = {{
      card0: [{card0_set}],
      card1: [{card1_set}],
      card2: [{card2_set}],
    }};
    const idx = {{ card0: 0, card1: 0, card2: 0 }};
    for (const id of Object.keys(cardSets)) {{
      const el = document.getElementById(id);
      el.addEventListener('click', () => {{
        idx[id] = (idx[id] + 1) % cardSets[id].length;
        el.src = cardSets[id][idx[id]];
        el.classList.remove('pop'); void el.offsetWidth; el.classList.add('pop');
      }});
    }}

    // 摸摸彩蛋：摇一摇 + 爱心飘出
    const mascot = document.getElementById('mascot');
    mascot.addEventListener('click', (e) => {{
      mascot.classList.remove('wiggle'); void mascot.offsetWidth;
      mascot.classList.add('wiggle');
      const h = document.createElement('span');
      h.className = 'heart'; h.textContent = ['🔨','⭐','🐹'][Math.floor(Math.random()*3)];
      const r = mascot.getBoundingClientRect(), p = mascot.offsetParent.getBoundingClientRect();
      h.style.left = (r.left - p.left + r.width/2 - 10 + (Math.random()*30-15)) + 'px';
      h.style.top = (r.top - p.top - 10) + 'px';
      mascot.offsetParent.appendChild(h);
      setTimeout(() => h.remove(), 1000);
    }});

    // 桌面点击掉甜甜圈印记
    const desk = document.getElementById('cardDesk');
    desk.addEventListener('click', (e) => {{
      const r = desk.getBoundingClientRect();
      const m = document.createElement('img');
      m.className = 'pawmark'; m.src = '{paw}';
      m.style.left = (e.clientX - r.left - 22) + 'px';
      m.style.top = (e.clientY - r.top - 22) + 'px';
      m.style.setProperty('--rot', (Math.random()*60-30) + 'deg');
      desk.appendChild(m);
      setTimeout(() => m.remove(), 1100);
    }});
  </script>

  <div class="note">
    主题包：{THEME_NAME.split(' ')[0]}.hwt（zip 结构：description.json + wallpaper_01.jpg +
    lockscreen_01.jpg + icons/&lt;包名&gt;.png × 30 + preview_*.jpg）。<br>
    说明：HarmonyOS 各版本对 description.json 字段要求略有差异；真机安装如遇解析问题，
    用设备自带主题解包对照字段即可。30 个三方图标概念仅供个人主题设计练习，请勿商业分发。
  </div>
</body>
</html>"""
    page = os.path.join(OUT, "preview.html")
    with open(page, "w", encoding="utf-8") as f:
        f.write(html)
    return page


def main():
    os.makedirs(ASSETS, exist_ok=True)
    pairs = wallpapers()
    if not pairs:
        raise SystemExit("没有找到壁纸交付物，请先运行 batch_wallpapers + postprocess")

    icon_files = {}
    for app in APPS:
        p = icon_path(app)
        if not os.path.isfile(p):
            raise SystemExit(f"缺少图标 {p}")
        icon_files[app] = p

    # 预览页资源
    desk0, lock0, tid, _ = pairs[0]
    shutil.copy2(lock0, os.path.join(ASSETS, "lock_meadow_day.jpg"))
    shutil.copy2(desk0, os.path.join(ASSETS, "desk_meadow_day.jpg"))
    icons_dir = os.path.join(ASSETS, "icons")
    os.makedirs(icons_dir, exist_ok=True)
    for app in APPS:
        shutil.copy2(icon_files[app], os.path.join(icons_dir, app + ".png"))
    vids = _glob_mp4()
    if vids:
        shutil.copy2(vids[0], os.path.join(ASSETS, "live_wallpaper.mp4"))

    # 3D 元素 + 分层壁纸资源
    import glob as _g
    elt_dir = os.path.join(ASSETS, "elements")
    os.makedirs(elt_dir, exist_ok=True)
    for f in sorted(_g.glob(os.path.join(DELIVER, "elements", "*.png"))):
        eid = os.path.basename(f).replace(".png", "").split("_00001_")[0]
        shutil.copy2(f, os.path.join(elt_dir, eid + ".png"))
    cards_dir = os.path.join(ASSETS, "cards")
    os.makedirs(cards_dir, exist_ok=True)
    for f in sorted(_g.glob(os.path.join(DELIVER, "cards", "*.png"))):
        cid = os.path.basename(f).replace(".png", "").split("_00001_")[0]
        shutil.copy2(f, os.path.join(cards_dir, cid + ".png"))
    layered = os.path.join(DELIVER, "layered_wallpapers")
    for fn in ("meadow_day_mobile_bg.png", "meadow_day_mobile_fg.png",
               "meadow_day_mobile_merged.jpg",
               "meadow_day_mobile_fg_arc.png",
               "meadow_day_mobile_merged_arc.jpg"):
        src = os.path.join(layered, fn)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(ASSETS, fn))

    hwt, prev_desk, prev_lock = build_hwt(pairs, icon_files)
    # 预览图同时放到 assets，便于页面引用
    shutil.copy2(prev_desk, os.path.join(ASSETS, "preview_desktop.jpg"))
    page = build_html(pairs, prev_desk, prev_lock,
                      os.path.join(ASSETS, "live_wallpaper.mp4"))

    print("主题包:", hwt, f"({os.path.getsize(hwt)/1024/1024:.1f}MB)")
    print("预览页:", page)
    print("素材目录:", ASSETS)


def _glob_mp4():
    import glob
    vids = sorted(glob.glob(os.path.join(DELIVER, "live_wallpaper", "*_1080x2340.mp4")),
                  key=os.path.getmtime, reverse=True)
    return vids


if __name__ == "__main__":
    main()
