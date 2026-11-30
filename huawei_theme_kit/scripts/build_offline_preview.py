#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成单文件离线预览页：全部素材以 base64 内嵌（preview_offline.html）。

为什么需要它：隧道/弱网环境下多资源加载容易失败（表现为黑屏）。
单文件版只需要成功拿到 1 个请求即可完整显示，下载后可彻底离线打开。

体积控制：
  手机壁纸/锁屏  -> 720×1560 JPEG q85
  桌面壁纸       -> 1400² JPEG q85
  图标/元素      -> WebP（保留透明）
  动态视频       -> 480×1040 H.264 crf28 无声
总体约 6~9MB。
"""
import base64
import glob
import io
import os
import subprocess
import sys
import tempfile

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELIVER = os.path.join(ROOT, "output", "deliver")
OUT = os.path.join(ROOT, "output", "theme_package", "preview_offline.html")

APPS = {
    "wechat": "微信", "qq": "QQ", "alipay": "支付宝", "taobao": "淘宝",
    "jd": "京东", "douyin": "抖音", "kuaishou": "快手", "xiaohongshu": "小红书",
    "bilibili": "哔哩哔哩", "weibo": "微博", "baidu": "百度", "amap": "高德地图",
    "meituan": "美团", "dianping": "大众点评", "ctrip": "携程", "rail12306": "铁路12306",
    "dingtalk": "钉钉", "tencentmeeting": "腾讯会议", "wps": "WPS",
    "neteasemusic": "网易云音乐", "qqmusic": "QQ音乐", "iqiyi": "爱奇艺",
    "tencentvideo": "腾讯视频", "youku": "优酷", "zhihu": "知乎",
    "toutiao": "今日头条", "pinduoduo": "拼多多", "didi": "滴滴出行",
    "honorofkings": "王者荣耀", "yuanmeng": "元梦之星",
}
DOCK = ["wechat", "alipay", "amap", "neteasemusic"]
GRID = [k for k in APPS if k not in DOCK][:20]
ELTS = {"mole_normal": "地鼠·微笑", "mole_bonked": "地鼠·晕眩",
        "mole_happy": "地鼠·皇冠", "hammer_plush": "毛绒木锤",
        "grass_hole": "草地洞口", "star_gold": "金色星星"}
THEME_NAME = "锤锤乐 · 萌地鼠打地鼠"


def icon(app):
    import glob as g
    return sorted(g.glob(os.path.join(DELIVER, "icons", "256", f"{app}_*.png")))[0]


def jpg_uri(path, size=None, quality=85):
    im = Image.open(path).convert("RGB")
    if size:
        im.thumbnail(size, Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def webp_uri(path, size=None):
    im = Image.open(path).convert("RGBA")
    if size:
        im.thumbnail(size, Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=82)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def mp4_uri(path, width=480):
    """重编码小尺寸无声 mp4，返回 data URI。"""
    tmp = tempfile.mktemp(suffix=".mp4")
    h = int(width * 2340 / 1080 / 2) * 2
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", path,
                    "-vf", f"scale={width}:{h}", "-an",
                    "-c:v", "libx264", "-crf", "28", "-preset", "medium",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp],
                   check=True)
    data = base64.b64encode(open(tmp, "rb").read()).decode()
    os.unlink(tmp)
    return "data:video/mp4;base64," + data, len(data)


def main():
    light = "--light" in sys.argv
    a = "d"  # data uri 变量前缀占位，最终直接内嵌

    # 收集素材
    import yaml
    cfg = yaml.safe_load(open(os.path.join(ROOT, "prompts", "elements.yaml"),
                             encoding="utf-8"))
    pairing = cfg["pairing"]

    def pick_wall(tag, kind):
        import glob as g
        hits = sorted(g.glob(os.path.join(DELIVER, "wallpapers",
                                          f"*_{kind}_*.jpg")))
        for h in hits:
            if tag in os.path.basename(h):
                return h
        return hits[0]

    lock = pick_wall("meadow_day", "mobile")
    desk = pick_wall("meadow_day", "desktop")
    lw = os.path.join(DELIVER, "layered_wallpapers")
    lbg = os.path.join(lw, "meadow_day_mobile_bg.png")
    lfg = os.path.join(lw, "meadow_day_mobile_fg.png")
    vids = sorted(glob.glob(os.path.join(DELIVER, "live_wallpaper", "*_1080x2340.mp4")),
                  key=os.path.getmtime, reverse=True)

    print("编码图片...")
    if light:
        ph, ds, ic, el = (460, 998), (900, 900), (96, 96), (220, 220)
    else:
        ph, ds, ic, el = (720, 1560), (1400, 1400), (140, 140), (320, 320)
    U = {
        "lock": jpg_uri(lock, ph),
        "desk": jpg_uri(desk, ds),
        "lbg": jpg_uri(lbg, ph),
        "lfg": webp_uri(lfg, ph),
        "prev_desk": jpg_uri(os.path.join(DELIVER, "..", "theme_package",
                                          "assets", "preview_desktop.jpg"),
                             (700, 1520)),
    }
    for k in APPS:
        U[f"ic_{k}"] = webp_uri(icon(k), ic)
    for k in ELTS:
        U[f"el_{k}"] = webp_uri(glob.glob(os.path.join(
            DELIVER, "elements", f"{k}*.png"))[0], el)
    # 百变卡片（全部款式内嵌，供点击轮换）
    import glob as _g
    card_files = sorted(_g.glob(os.path.join(DELIVER, "cards", "*.png")))
    for f in card_files:
        cid = os.path.basename(f).replace(".png", "").split("_00001_")[0]
        U[f"card_{cid}"] = webp_uri(f, (300, 600) if "tall" in cid else (300, 300))
    if light:
        merged = os.path.join(DELIVER, "layered_wallpapers",
                              "meadow_day_mobile_merged.jpg")
        U["video"] = jpg_uri(merged, ph)
        video_len = os.path.getsize(merged)
        print(f"  (light 模式：动态壁纸以静帧替代) {video_len/1e3:.0f}KB")
    else:
        print("编码视频...")
        U["video"], video_len = mp4_uri(vids[0])
        print(f"  视频 {video_len/1e6:.1f}MB (base64)")

    grid = "".join(f'<div class="app"><img src="{U[f"ic_{k}"]}">'
                   f'<span>{APPS[k]}</span></div>' for k in GRID)
    dock = "".join(f'<img src="{U[f"ic_{k}"]}">' for k in DOCK)
    all_icons = "".join(f'<div class="app"><img src="{U[f"ic_{k}"]}">'
                        f'<span>{APPS[k]}</span></div>' for k in APPS)
    elts = "".join(f'<div><div class="elt"><img src="{U[f"el_{k}"]}"></div>'
                   f'<div class="eltname">{v}</div></div>' for k, v in ELTS.items())
    card_ids0 = ["score_bronze", "score_silver", "score_gold"]
    card_ids1 = ["mole_sleep", "mole_nurse", "item_hammer"]
    card_ids2 = ["arena_tall", "battle_tall", "night_tall"]
    card0_0 = U["card_score_bronze"]; card1_0 = U["card_mole_sleep"]; card2_0 = U["card_arena_tall"]
    card_gallery = "".join(
        f'<div><div class="elt"><img src="{U[f"card_{cid}"]}"></div>'
        f'<div class="eltname">{cid}</div></div>'
        for ids in (card_ids0, card_ids1, card_ids2) for cid in ids)

    # 暴露为全局名供 HTML f-string 引用
    for cid in card_ids0 + card_ids1 + card_ids2:
        globals()[f"card_{cid}"] = U[f"card_{cid}"]
    for k in ELTS:
        globals()[f"el_{k}"] = U[f"el_{k}"]
    html = f"""<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{THEME_NAME} · 离线预览</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#12161a;color:#e8eaed;font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;padding:32px}}
h1{{font-size:24px;font-weight:600}}.sub{{color:#9aa0a6;margin:6px 0 28px;font-size:13px}}
.row{{display:flex;gap:36px;flex-wrap:wrap;align-items:flex-start}}
.phone{{width:340px;height:736px;border-radius:42px;padding:10px;background:#1c2126;box-shadow:0 20px 50px rgba(0,0,0,.5);position:relative;overflow:hidden;flex:none}}
.screen{{position:absolute;inset:10px;border-radius:34px;overflow:hidden;background-size:cover;background-position:center}}
.cap{{margin-top:12px;font-size:14px;color:#c8ccd0;text-align:center}}
.cap b{{display:block;color:#e8eaed;margin-bottom:2px}}
.status{{display:flex;justify-content:space-between;padding:14px 24px 0;color:#fff;font-size:14px;font-weight:600;text-shadow:0 1px 3px rgba(0,0,0,.5)}}
.lclock{{position:absolute;top:100px;left:30px;color:#fff}}
.lclock .t{{font-size:68px;font-weight:300;text-shadow:0 2px 10px rgba(0,0,0,.4)}}
.lclock .d{{font-size:17px;margin-top:4px;opacity:.92}}
.swipe{{position:absolute;bottom:32px;width:100%;text-align:center;color:#fff;font-size:13px;opacity:.85}}
.widget{{position:absolute;top:56px;left:26px;color:#fff}}
.widget .t{{font-size:52px;font-weight:600;text-shadow:0 2px 8px rgba(0,0,0,.4)}}
.widget .w{{font-size:14px;opacity:.95}}
.grid{{position:absolute;top:212px;left:0;right:0;bottom:104px;display:grid;grid-template-columns:repeat(4,1fr);align-content:start;row-gap:14px;padding:10px 2px 0}}
.app{{display:flex;flex-direction:column;align-items:center;gap:4px}}
.app img{{width:52px;height:52px;border-radius:13px}}
.app span{{font-size:11px;color:#fff;text-shadow:0 1px 3px rgba(0,0,0,.6)}}
.dots{{position:absolute;bottom:94px;width:100%;text-align:center}}
.dots i{{display:inline-block;width:5px;height:5px;border-radius:50%;background:rgba(255,255,255,.4);margin:0 4px}}
.dots i:first-child{{background:#fff}}
.dock{{position:absolute;left:12px;right:12px;bottom:18px;height:66px;border-radius:20px;background:rgba(255,255,255,.16);display:flex;align-items:center;justify-content:space-around}}
.dock img{{width:46px;height:46px;border-radius:12px}}
.screen video{{width:100%;height:100%;object-fit:cover}}
.badge{{position:absolute;top:52px;left:50%;transform:translateX(-50%);background:rgba(0,0,0,.45);color:#fff;font-size:11px;padding:4px 12px;border-radius:999px}}
.panel{{margin-top:34px;background:#161b20;border-radius:22px;padding:24px}}
.panel h2{{font-size:17px;font-weight:600;margin-bottom:16px}}
.eltgrid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:12px}}
.elt{{background:repeating-conic-gradient(#222a31 0 25%,#2a333b 0 50%) 0/18px 18px;border-radius:12px;display:flex;align-items:center;justify-content:center;padding:8px}}
.elt img{{max-width:100%;max-height:140px}}
.eltname{{text-align:center;color:#c8ccd0;font-size:12px;margin-top:6px}}
.sheet{{display:grid;grid-template-columns:repeat(auto-fill,minmax(88px,1fr));gap:16px 6px}}
.wide{{display:flex;gap:20px;flex-wrap:wrap;margin-top:34px}}
.wide img{{width:min(400px,100%);border-radius:16px}}
label{{display:flex;gap:8px;align-items:center;justify-content:center;margin-top:8px;cursor:pointer;font-size:13px;color:#c8ccd0}}
.note{{color:#9aa0a6;font-size:12px;margin-top:16px;line-height:1.7}}
.cards-wrap{{position:absolute;top:64px;left:12px;right:12px;display:flex;gap:8px;flex-wrap:wrap;justify-content:center}}
.card{{border-radius:16%;box-shadow:0 5px 12px rgba(0,0,0,.28);cursor:pointer;transition:transform .18s}}
.card:hover{{transform:scale(1.05) rotate(-1deg)}}
.card.pop{{animation:pop .35s ease}}
@keyframes pop{{0%{{transform:scale(.9)}}55%{{transform:scale(1.08)}}100%{{transform:scale(1)}}}}
.card.wgt{{width:46%}}.card.tall{{width:60%}}
.dog-mascot{{position:absolute;right:8px;bottom:120px;width:72px;cursor:pointer}}
.dog-mascot img{{width:100%;border-radius:40%}}
.dog-mascot.wiggle{{animation:wig .5s ease}}
@keyframes wig{{0%{{transform:rotate(0)}}25%{{transform:rotate(-8deg) scale(1.06)}}60%{{transform:rotate(8deg)}}100%{{transform:rotate(0)}}}}
.heart{{position:absolute;font-size:20px;animation:rise 1s ease-out forwards;pointer-events:none}}
@keyframes rise{{to{{transform:translateY(-60px) scale(1.4);opacity:0}}}}
.pawmark{{position:absolute;width:40px;opacity:.85;pointer-events:none;animation:pawfade 1.1s ease-out forwards}}
@keyframes pawfade{{0%{{transform:scale(.4) rotate(var(--rot));opacity:0}}30%{{opacity:.9;transform:scale(1.05) rotate(var(--rot))}}100%{{transform:scale(1) rotate(var(--rot));opacity:0}}}}
</style></head><body>
<h1>{THEME_NAME}</h1>
<div class="sub">离线单文件预览 · 所有素材已内嵌 · HarmonyOS 5/6 规范素材 · 30 图标 / 8 壁纸 / 分层壁纸 / 动态壁纸</div>

<div class="row">
  <div><div class="phone"><div class="screen" style="background-image:url('{U["lock"]}')">
    <div class="status"><span>12:30</span><span>▮▮ ᯤ ▉</span></div>
    <div class="lclock"><div class="t">12:30</div><div class="d">11月13日 星期五 · 农历九月廿四</div></div>
    <div class="swipe">上滑解锁</div>
  </div></div><div class="cap"><b>锁屏</b></div></div>

  <div><div class="phone"><div class="screen" style="background-image:url('{U["lock"]}')">
    <div class="status"><span>12:30</span><span>▮▮ ᯤ ▉</span></div>
    <div class="widget"><div class="t">12:30</div><div class="w">11月13日 周五 · 22° 晴 · 空气优</div></div>
    <div class="grid">{grid}</div>
    <div class="dots"><i></i><i></i><i></i><i></i></div>
    <div class="dock">{dock}</div>
  </div></div><div class="cap"><b>桌面</b>4×5 图标 + dock</div></div>

  <div><div class="phone"><div class="screen" style="background:#0e1216">
    {'<video src="' + U["video"] + '" autoplay loop muted playsinline></video>'
     if "video" not in U or U["video"].startswith("data:video")
     else '<img src="' + U["video"] + '" style="width:100%;height:100%;object-fit:cover">'}
    <div class="badge">动态壁纸 · 回文无缝循环</div>
  </div></div><div class="cap"><b>动态壁纸</b>Wan 14B · 1080×2340 · 18s</div></div>

  <div><div class="phone"><div class="screen" style="background:#0e1216">
    <img src="{U["lbg"]}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover">
    <img id="fg" src="{U["lfg"]}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;transition:opacity .35s">
    <div class="badge">前景层开关在下方</div>
  </div></div>
  <div class="cap"><b>分层壁纸</b><label><input type="checkbox" id="t" checked>显示前景元素层（3D 毛球）</label></div></div>
</div>

<div class="wide">
  <div><img src="{U["desk"]}"><div class="cap"><b>桌面壁纸 3120×3120</b></div></div>
  <div><img src="{U["prev_desk"]}"><div class="cap"><b>真机效果合成预览</b></div></div>
</div>

<div class="panel"><h2>3D 元素（透明 PNG / WebP）</h2><div class="eltgrid">{elts}</div></div>
<div class="panel"><h2>30 个应用图标</h2><div class="sheet">{all_icons}</div></div>

<div class="note">主题包：锤锤乐.hwt（description.json + wallpaper + lockscreen + cards/ + layered/ + icons/包名.png × 30）。
三方图标仅供个人主题练习，请勿商业分发。本文件为单文件离线版，可直接转发他人打开。</div>

<script>const t=document.getElementById('t'),f=document.getElementById('fg');
t.addEventListener('change',()=>{{f.style.opacity=t.checked?1:0}});

const cardSets={{
  card0:["{card_score_bronze}","{card_score_silver}","{card_score_gold}"],
  card1:["{card_mole_sleep}","{card_mole_nurse}","{card_item_hammer}"],
  card2:["{card_arena_tall}","{card_battle_tall}","{card_night_tall}"]}};
const idx={{card0:0,card1:0,card2:0}};
for(const id of Object.keys(cardSets)){{
  const el=document.getElementById(id);
  el.addEventListener('click',()=>{{
    idx[id]=(idx[id]+1)%cardSets[id].length;
    el.src=cardSets[id][idx[id]];
    el.classList.remove('pop');void el.offsetWidth;el.classList.add('pop');
  }});
}}
const mascot=document.getElementById('mascot');
mascot.addEventListener('click',()=>{{
  mascot.classList.remove('wiggle');void mascot.offsetWidth;mascot.classList.add('wiggle');
  const h=document.createElement('span');h.className='heart';
  h.textContent=['💗','🍬','🍭'][Math.floor(Math.random()*3)];
  const r=mascot.getBoundingClientRect(),p=mascot.offsetParent.getBoundingClientRect();
  h.style.left=(r.left-p.left+r.width/2-10+(Math.random()*30-15))+'px';
  h.style.top=(r.top-p.top-10)+'px';
  mascot.offsetParent.appendChild(h);setTimeout(()=>h.remove(),1000);
}});
const desk=document.getElementById('cardDesk');
desk.addEventListener('click',e=>{{
  const r=desk.getBoundingClientRect();
  const m=document.createElement('img');m.className='pawmark';m.src="{el_hammer_plush}";
  m.style.left=(e.clientX-r.left-20)+'px';m.style.top=(e.clientY-r.top-20)+'px';
  m.style.setProperty('--rot',(Math.random()*60-30)+'deg');
  desk.appendChild(m);setTimeout(()=>m.remove(),1100);
}});</script>
</body></html>"""

    out = OUT.replace("preview_offline.html",
                      "preview_light.html" if light else "preview_offline.html")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(html)
    print("离线预览页:", out, f"{os.path.getsize(out)/1e6:.1f}MB")


if __name__ == "__main__":
    main()
