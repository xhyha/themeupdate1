#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双风格并行生成器：羊毛毡 + 陶土 · 打地鼠可爱主题"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_client as cc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "output", "dual_theme")
NEG = ("低分辨率，模糊，噪点，文字，水印，裁切，变形，恐怖，写实")

STYLES = {
    "felt": {
        "label": "羊毛毡手作",
        "suffix": "整体呈现手工羊毛毡针毡工艺质感，毡面细微针脚与纤维走向，颜色温柔低饱和，形态略不对称带手作温度，柔和窗光，背景亚麻布纹理",
        "neg": "3D渲染，CG感，塑料感，过度光滑，过度饱和，完美对称",
    },
    "clay": {
        "label": "陶土手作",
        "suffix": "整体呈现手工陶土质感，釉色温润，表面有指纹与手工塑形痕迹，哑光为主局部微釉，柔和自然光，背景原木桌面",
        "neg": "3D渲染，CG感，塑料感，过度光滑，过度饱和，完美对称",
    },
}

ICON_APPS = [
    "微信信使地鼠举木牌气泡", "QQ地鼠企鹅战士举盾", "支付宝地鼠守金山",
    "淘宝地鼠商推宝箱车", "京东地鼠快递员背包裹", "抖音舞台地鼠跳舞",
    "快手地鼠摄影师举相机", "小红书地鼠博主翻攻略", "哔哩哔哩地鼠看电视",
    "微博地鼠举喇叭", "百度地鼠侦探放大镜", "高德地图地鼠探险家",
    "美团地鼠厨师端餐盘", "大众点评地鼠美食家", "携程旅行地鼠背行囊",
    "铁路12306地鼠列车长", "钉钉地鼠号角手", "腾讯会议军师地鼠",
    "WPS文书地鼠写卷轴", "网易云音乐地鼠拉琴", "QQ音乐音符水晶",
    "爱奇艺观影地鼠爆米花", "腾讯视频电影地鼠", "优酷追番地鼠VIP",
    "知乎学者地鼠思考", "今日头条新闻飞鸟", "拼多多地鼠三兄弟叠罗汉",
    "滴滴出行地鼠骑士", "王者荣耀冠军地鼠举金锤", "元梦之星梦境地鼠",
]

WALLS = [
    "阳光草坪锤锤场：奶油绿草地圆洞毛绒地鼠棉花糖云蝴蝶樱花瓣",
    "晚霞锤锤场：晚霞橘粉天空草地洞暖光地鼠剪影星星",
    "花园锤锤：花朵草地洞口迷你木锤郁金香雏菊地鼠看花",
    "果园锤锤：苹果树草地洞口地鼠抱苹果果篮",
    "雪地锤锤：雪地圆洞红围巾地鼠雪花雪人松树",
    "沙滩锤锤：沙滩圆洞草帽地鼠贝壳海星海浪",
    "星夜锤锤：夜晚荧光洞口提灯地鼠萤火虫星空",
    "糖果草地：糖果色草地棒棒糖地鼠棉花糖彩虹",
]


def find(p, cls):
    return [k for k, v in p.items() if v["class_type"] == cls][0]


def gen(icon_base, wall_base, kind, prompt, neg, seed, prefix):
    if kind == "icon":
        p = json.loads(json.dumps(icon_base))
    else:
        p = json.loads(json.dumps(wall_base))
    p[find(p, "TextEncodeQwenImage21")]["inputs"]["prompt"] = prompt
    p[find(p, "TextEncodeQwenImage21")]["inputs"]["negative_prompt"] = neg
    p[find(p, "KSampler")]["inputs"]["seed"] = seed
    p[find(p, "SaveImage")]["inputs"]["filename_prefix"] = prefix
    item = cc.wait(cc.submit(p), timeout=600, verbose=False)
    outs = cc.outputs(item)
    return outs[0][0] if outs else None


def main():
    os.makedirs(OUT, exist_ok=True)
    icon_base = json.load(open(os.path.join(ROOT, "workflows", "api",
                                            "icon_master.json"), encoding="utf-8"))
    wall_base = json.load(open(os.path.join(ROOT, "workflows", "api",
                                            "wallpaper_mobile.json"), encoding="utf-8"))

    for sid, sname, sfx, sneg in [
        ("felt", "羊毛毡手作", "整体呈现手工羊毛毡针毡工艺质感，毡面细微针脚与纤维走向，颜色温柔低饱和，形态略不对称带手作温度，柔和窗光，背景亚麻布纹理"),
        ("clay", "陶土手作", "整体呈现手工陶土质感，釉色温润，表面有指纹与手工塑形痕迹，哑光为主局部微釉，柔和自然光，背景原木桌面"),
    ]:
        sd = os.path.join(OUT, sid)
        os.makedirs(sd, exist_ok=True)
        neg = NEG + "，" + sneg
        print(f"\n{'='*50}\n  {sname} ({sid})\n{'='*50}")

        # 图标 30
        for i, app in enumerate(ICON_APPS):
            prompt = (f"可爱打地鼠游戏风格应用图标，{app}。"
                      f"圆墩地鼠形象（深棕绒毛、粉鼻、奶油肚皮），Q版大头，"
                      f"游戏元素点缀（迷你木锤草地洞口金星计分牌）。{sfx}。"
                      f"纯色柔和背景，图标居中，无文字无水印。")
            seed = 55000 + i
            prefix = f"{sid}/icons/{i+1:02d}"
            f = gen(icon_base, prompt, neg, seed, prefix)
            print(f"  {i+1}/30 {app} {'✓' if f else '✗'}")

        # 壁纸 8
        for i, (name, detail) in enumerate(WALL_THEMES):
            prompt = (f"可爱打地鼠游戏风格手机壁纸，满版全出血。{name}。{detail}。"
                      f"{sfx}。无文字无水印无边框。")
            seed = 66000 + i
            prefix = f"{sid}/walls/{i+1:02d}"
            f = gen(wall_base, prompt, neg, seed, prefix)
            print(f"  壁纸{i+1}/8 {name} {'✓' if f else '✗'}")

    print("\n双风格生成完成 ✓")


if __name__ == "__main__":
    main()
