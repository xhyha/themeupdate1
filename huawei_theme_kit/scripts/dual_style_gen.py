#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
双风格并行生成器：羊毛毡手作 + 陶土手作
一次跑完全部资产（图标/壁纸/元素/卡片），按风格分目录存储。

用法：
  python3 scripts/generate_dual_style.py               # 全量
  python3 scripts/generate_dual_style.py --icons-only  # 只出图标
"""
import json, os, sys, time, copy, glob, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_client as cc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_BASE = os.path.join(ROOT, "output", "dual_style")

STYLES = {
    "felt": {
        "label": "羊毛毡手作",
        "icon_suffix": "。整体呈现手工羊毛毡针毡工艺质感，毡面细微针脚与纤维走向，颜色温柔低饱和（燕麦棕/奶油白/雾霾蓝），形态略不对称带手作温度，柔和窗光，背景亚麻布纹理",
        "wall_suffix": "。整体呈现手工羊毛毡针毡工艺微缩场景，毡面细微针脚与纤维走向，颜色温柔低饱和（燕麦棕/雾霾蓝/鼠尾草绿/脏粉/奶油白），形态略不对称带手作温度，柔和窗光浅景深，背景亚麻布纹理",
        "neg_extra": "3D渲染，CG感，塑料感，过度光滑，过度饱和，完美对称",
    },
    "clay": {
        "label": "陶土手作",
        "icon_suffix": "。整体呈现手工陶土质感，釉色温润（陶白/柿釉/黛绿/赭石），表面有指纹与手工塑形痕迹，边缘修坯不规则，哑光为主局部微釉，柔和自然光，背景原木桌面",
        "wall_suffix": "。整体呈现手工陶土微缩场景，釉色温润，表面有指纹与手工塑形痕迹，边缘修坯不规则，哑光为主局部微釉，柔和自然光，背景原木桌面",
        "neg_extra": "3D渲染，CG感，塑料感，过度光滑，过度饱和，完美对称",
    },
}

# 打地鼠图标概念（30 个应用 × 游戏世界观）
ICON_CONCEPTS = [
    ("wechat", "信使地鼠举木牌气泡"), ("qq", "地鼠企鹅战士举盾"),
    ("alipay", "地鼠守金山抱金币"), ("taobao", "地鼠商推宝箱车"),
    ("jd", "地鼠快递员背锤包裹"), ("douyin", "舞台地鼠跳舞"),
    ("kuaishou", "地鼠摄影师举相机"), ("xiaohongshu", "地鼠博主翻攻略"),
    ("bilibili", "地鼠看电视"), ("weibo", "地鼠举喇叭"),
    ("baidu", "地鼠侦探放大镜"), ("amap", "地鼠探险家地图"),
    ("meituan", "地鼠厨师端餐盘"), ("dianping", "地鼠美食家胡萝卜"),
    ("ctrip", "旅行地鼠背行囊"), ("rail12306", "地鼠列车长"),
    ("dingtalk", "地鼠号角手吹号角"), ("tencentmeeting", "军师地鼠水晶桌"),
    ("wps", "文书地鼠写卷轴"), ("neteasemusic", "音乐地鼠拉琴"),
    ("qqmusic", "音符水晶"), ("iqiyi", "观影地鼠爆米花"),
    ("tencentvideo", "电影地鼠草幕"), ("youku", "追番地鼠VIP座"),
    ("zhihu", "学者地鼠石碑思考"), ("toutiao", "新闻飞鸟报纸"),
    ("pinduoduo", "地鼠三兄弟叠罗汉"), ("didi", "地鼠骑士骑马驹"),
    ("honorofkings", "冠军地鼠举金锤杯"), ("yuanmeng", "梦境地鼠睡弯月"),
]

WALL_THEMES = [
    ("meadow_day", "阳光草坪锤锤场",
     "奶油绿草地上排布圆滚滚地洞洞口，毛绒地鼠从洞口探头，棉花糖云朵和粉色蝴蝶，樱花花瓣飘落"),
    ("meadow_dusk", "晚霞锤锤场",
     "晚霞橘粉天空下草地洞口发暖光，地鼠剪影在洞口张望，初现的星星"),
    ("garden_flower", "花园锤锤",
     "花朵草地上地洞周围插着迷你木锤，郁金香雏菊环绕，一只地鼠从洞里探头看花"),
    "farm_fruit|果园锤锤|苹果树草地上的地洞旁一只地鼠抱着苹果坐在洞边果篮散落",
    ("snow_field", "雪地锤锤",
     "雪地上圆洞口旁戴红围巾的地鼠探头，雪花缓缓飘落远处有雪人松树"),
    ("beach_sand", "沙滩锤锤",
     "沙滩圆洞旁戴草帽的地鼠探头，周围贝壳海星散落海浪轻拍"),
    ("night_glow", "星夜锤锤",
     "夜晚草地上洞口边缘发柔和荧光提灯笼的地鼠从洞口探头萤火虫环绕星空璀璨"),
    ("candy_meadow", "糖果草地",
     "糖果色草地上圆洞口旁插棒棒糖当标记地鼠从洞口探头咬棉花糖彩虹横跨天空"),
]

ELEMENTS = {
    "felt": [
        ("mole_felt_normal", "圆墩深棕毛绒地鼠从毡面洞口探头闭眼微笑带腮红两只小爪扒洞口"),
        ("mole_felt_bonked", "被敲晕的毛绒地鼠蚊香圈眩晕眼头顶转三颗小星星舌头微吐"),
        ("mole_felt_happy", "开心毛绒地鼠举爪欢呼戴金色小皇冠张嘴大笑"),
        ("hammer_felt", "毛绒木锤奶油色植绒锤头带缝线纹理深棕锤柄侧面金色星星"),
        ("grass_hole_felt", "毡面草地洞口翠绿草地边缘深棕软土切面洞边一朵小毡花"),
        ("star_felt_gold", "金色软糖五角星圆角边缘带微笑表情微微发光"),
        ("coin_felt_gold", "金色金币正面印爪印浮雕边缘圆润微微倾斜带闪光"),
    ],
    "clay": [
        ("mole_clay_normal", "陶土圆墩地鼠从洞口探头闭眼微笑带腮红两只小爪扒洞口"),
        ("mole_clay_bonked", "被敲晕的陶土地鼠蚊香圈眩晕眼头顶转三颗小星星舌头微吐"),
        ("mole_clay_happy", "开心陶土地鼠举爪欢呼戴金色小皇冠张嘴大笑"),
        ("hammer_clay", "陶土木锤奶油色釉面锤头带手工塑形纹理深棕釉面锤柄侧面金色星星"),
        ("grass_hole_clay", "陶土草地洞口翠绿釉面草地边缘深棕陶土切面洞边一朵陶土小花"),
        ("star_clay_gold", "金色陶土五角星圆角边缘带微笑表情哑光微釉"),
        ("coin_clay_gold", "金色陶土金币正面印爪印浮雕边缘圆润微微倾斜哑光微釉"),
    ],
}

CARDS = {
    "felt": [
        ("score_bronze_f", "铜框分数卡圆墩地鼠打哈欠铜色六边形框角落铜色骨头装饰"),
        ("score_silver_f", "银框分数卡圆墩地鼠举小锤子银色六边形框角落银色星星装饰"),
        ("score_gold_f", "金框分数卡圆墩地鼠戴皇冠举金色大锤金色发光六边形框角落金色星星"),
        ("mole_sleep_f", "睡觉地鼠卡圆墩地鼠蜷成球睡觉头顶停蝴蝶"),
        ("mole_nurse_f", "护士地鼠卡圆墩地鼠戴护士帽举玩具针管"),
        ("item_hammer_f", "装备锤卡发光金色大锤立六边形石台上锤头缠星星光带"),
        ("arena_tall_f", "竖版打地鼠全景草地六洞口地鼠们探头上方蓝天白云留白"),
        ("battle_tall_f", "竖版锤击时刻地鼠举金锤星星四溅黄昏草地上方留白"),
        ("night_tall_f", "竖版星夜锤场夜晚荧光洞口地鼠提灯上方星空萤火虫留白"),
    ],
    "clay": [
        ("score_bronze_c", "铜框分数卡圆墩地鼠打哈欠铜色六边形框角落铜色骨头装饰"),
        ("score_silver_c", "银框分数卡圆墩地鼠举小锤子银色六边形框角落银色星星装饰"),
        ("score_gold_c", "金框分数卡圆墩地鼠戴皇冠举金色大锤金色发光六边形框角落金色星星"),
        ("mole_sleep_c", "睡觉地鼠卡圆墩地鼠蜷成球睡觉头顶停蝴蝶"),
        ("mole_nurse_c", "护士地鼠卡圆墩地鼠戴护士帽举玩具针管"),
        ("item_hammer_c", "装备锤卡发光金色大锤立六边形石台上锤头缠星星与光带"),
        ("arena_tall_c", "竖版打地鼠全景草地六洞口地鼠们探头上方蓝天白云留白"),
        ("battle_tall_c", "竖版锤击时刻地鼠举金锤星星四溅黄昏草地上方留白"),
        ("night_tall_c", "竖版星夜锤场夜晚荧光洞口地鼠提灯上方星空萤火虫留白"),
    ],
}


def find(p, cls):
    return [k for k, v in p.items() if v['class_type'] == cls][0]


def gen_icon(style_cfg, subject, seed, prefix):
    p = json.load(open(os.path.join(ROOT, "workflows", "api", "icon_master.json"),
                       encoding="utf-8"))
    prompt = (
        f"可爱打地鼠游戏风格应用图标，{subject}。"
        f"圆墩地鼠形象（深棕绒毛、粉鼻、奶油肚皮），Q 版大头，"
        f"游戏元素点缀（迷你木锤、草地洞口、金星、计分牌）"
        f"{style_cfg['icon_suffix']}。"
        f"纯色柔和背景，图标居中，无文字，无水印。")
    p[find(p, 'TextEncodeQwenImage21')]['inputs']['prompt'] = prompt
    p[find(p, 'TextEncodeQwenImage21')]['inputs']['negative_prompt'] = NEG + "，" + style_cfg['neg_extra']
    p[find(p, 'KSampler')]['inputs']['seed'] = seed
    p[find(p, 'SaveImage')]['inputs']['filename_prefix'] = prefix
    item = cc.wait(cc.submit(p), timeout=300, verbose=False)
    return cc.outputs(item)[0][0] if cc.outputs(item) else None


def gen_wall(style_cfg, theme_detail, seed, prefix):
    p = json.load(open(os.path.join(ROOT, "workflows", "api",
                                    "wallpaper_mobile.json"), encoding="utf-8"))
    prompt = (
        f"可爱打地鼠游戏风格手机壁纸，满版全出血构图，画面完全铺满整个画布直到四边。"
        f"{theme_detail}"
        f"{style_cfg['wall_suffix']}。"
        f"无文字，无字母，无水印，无边框，无四角圆角，无边缘留白。")
    for k, v in p.items():
        if v['class_type'] == 'TextEncodeQwenImage21':
            v['inputs']['prompt'] = prompt
            v['inputs']['negative_prompt'] = NEG + "，" + style_cfg['neg_extra']
        if v['class_type'] == 'KSampler':
            v['inputs']['seed'] = seed
    item = cc.wait(cc.submit(p), timeout=900, verbose=False)
    return cc.outputs(item)[0][0] if cc.outputs(item) else None


def gen_element(style_cfg, subject, seed, prefix):
    p = json.load(open(os.path.join(ROOT, "workflows", "api",
                                    "icon_master.json"), encoding="utf-8"))
    prompt = (
        f"3D 渲染可爱打地鼠游戏风格装饰元素，{subject}。"
        f"软糖质感 3D 渲染，圆润饱满，Q 版比例，柔光打光带轻微透光，"
        f"游戏道具的精致感与可爱感并存"
        f"{style_cfg['icon_suffix']}。"
        f"居中构图占画面约 60%，纯绿色背景（#00FF00 平涂），"
        f"无地面，无投影，无其他物体，无文字，无水印。")
    p[find(p, 'TextEncodeQwenImage21')]['inputs']['prompt'] = prompt
    p[find(p, 'TextEncodeQwenImage21')]['inputs']['negative_prompt'] = NEG + "，" + style_cfg['neg_extra']
    p[find(p, 'KSampler')]['inputs']['seed'] = seed
    p[find(p, 'SaveImage')]['inputs']['filename_prefix'] = prefix
    item = cc.wait(cc.submit(p), timeout=300, verbose=False)
    return cc.outputs(item)[0][0] if cc.outputs(item) else None


def gen_card(style_cfg, content, seed, prefix):
    p = json.load(open(os.path.join(ROOT, "workflows", "api",
                                    "icon_master.json"), encoding="utf-8"))
    prompt = (
        f"可爱打地鼠游戏风格桌面卡片插画，{content}。"
        f"软糖质感 3D 渲染，圆墩地鼠形象 Q 版可爱，柔光打光带轻微透光，"
        f"卡面边框装饰精致（草地纹理、星星、木锤元素），背景虚化的草地光效"
        f"{style_cfg['icon_suffix']}。"
        f"纯色柔和背景，主体居中偏下，上方留白给信息，无文字，无数字，无水印，无边框。")
    p[find(p, 'TextEncodeQwenImage21')]['inputs']['prompt'] = prompt
    p[find(p, 'TextEncodeQwenImage21')]['inputs']['negative_prompt'] = NEG + "，" + style_cfg['neg_extra']
    p[find(p, 'KSampler')]['inputs']['seed'] = seed
    p[find(p, 'SaveImage')]['inputs']['filename_prefix'] = prefix
    item = cc.wait(cc.submit(p), timeout=600, verbose=False)
    return cc.outputs(item)[0][0] if cc.outputs(item) else None


NEG = ("低分辨率，低画质，模糊，噪点，过曝，构图混乱，文字，字母，数字，水印，"
       "签名，多余装饰，变形，恐怖，写实，脏边，裁切，多个主体，透视错误")
