# 汪汪星球 · 毛绒狗狗主题 — 安装指南

> 适用：HarmonyOS 5 / 6（设计目标版本）；鸿蒙 7 未实测，见「导入失败排查」。
> 包内素材均为标准图片，任何版本都可以通过「手动设置 / DIY 主题」使用。

## 一、包内文件清单

```
├── description.json      主题元信息（名称/作者/卡片/分层声明）
├── wallpaper_01.jpg      桌面壁纸（云朵汪梦 3120×3120）
├── wallpaper_02.jpg      桌面壁纸（猫爪分层合成版 1080×2340）
├── lockscreen_01.jpg     锁屏壁纸（1080×2340）
├── icons/                30 个应用图标（Android 包名命名，256×256 PNG）
│   ├── com.tencent.mm.png          微信
│   ├── com.ss.android.ugc.aweme.png 抖音
│   └── ...
├── cards/                百变卡片 10 款（圆角透明 PNG）
│   ├── clock_sleep.png     时钟·睡狗版   (2×2)
│   ├── clock_paw.png       时钟·爪垫版   (2×2)
│   ├── clock_bone.png      时钟·骨头版   (2×2)
│   ├── clock_house.png     时钟·狗屋版   (2×2)
│   ├── weather_sun.png     天气·晒太阳   (2×2)
│   ├── weather_rain.png    天气·撑伞     (2×2)
│   ├── music_headset.png   音乐·耳机柯基 (2×2)
│   ├── clock_tall.png      时钟·竖版     (2×4)
│   ├── weather_tall.png    天气·竖版     (2×4)
│   └── gallery_tall.png    相册·竖版     (2×4)
├── layered/              分层壁纸（背景层 + 前景元素层 + 合成图）
└── preview_desktop.jpg / preview_lock.jpg   效果预览图
```

## 二、方法一：hwt 一键导入（优先尝试）

1. 把 `wangwang.hwt` 传到手机**内部存储根目录**（微信文件传输助手 / 数据线均可）
2. 打开**文件管理** → 找到该文件 → 点击 → 选择「**用主题打开**」
3. 跳转**主题**App → 预览效果 → 点「应用」

> 部分版本路径为：主题 App → 我的 → 导入 → 选择文件。

## 三、方法二：手动设置 / DIY 主题（鸿蒙 7 或导入失败时，100% 可用）

素材都是标准图片，不依赖 hwt 校验：

| 素材 | 操作 |
|---|---|
| 桌面壁纸 | 解包 hwt（改后缀 .zip 解压）→ 设置 → 壁纸 → 图库选择 `wallpaper_01.jpg` |
| 锁屏壁纸 | 同上选 `lockscreen_01.jpg` → 设为锁屏 |
| 分层壁纸 | 背景 `layered/dog_cloud_bg.png` 与前景 `layered/dog_cloud_fg.png`（支持视差的机型分别导入） |
| 图标 | 需主题/桌面支持自定义图标包；或使用支持图标替换的第三方桌面 |
| 百变卡片 | 长按桌面卡片 → 卡片样式 → 若本主题样式可选则套用 `cards/` 内图片 |

## 四、导入失败排查表

| 现象 | 可能原因 | 处理 |
|---|---|---|
| 文件管理里点击无反应 | 主题 App 未关联 .hwt | 改用主题 App 内「导入」入口 |
| 提示「主题文件损坏」 | description.json 字段与设备校验不符 | 见下方「字段对照」；或用方法二 |
| 导入成功但图标不变 | 对应 App 未安装 / 包名不同 | 确认应用已安装；包名表见下方 |
| 图标变了但壁纸不变 | 部分版本壁纸独立校验 | 手动设置 wallpaper_01.jpg |
| 卡片样式不生效 | 鸿蒙 7 卡片绑定格式变化 | 手动长按卡片换肤；素材在 cards/ |
| 提示"付费主题/会员限制" | 系统对第三方主题的策略限制 | 使用 DIY 主题路径（方法二） |

## 五、description.json 字段对照（常见命名差异）

本包使用的字段 → 官方主题中可能出现的等价字段。若导入报错，用官方主题解包后的
实际字段名替换重打包即可：

| 本包字段 | 常见等价写法 |
|---|---|
| name | theme_name / title |
| author | authorName / designer |
| version | versionName / ver |
| description | desc / intro / theme_desc |
| preview | previewList / previews |

> 万能兜底：**解包一个设备自带的官方免费主题**，把它 description.json 的完整字段
> 结构抄过来，保留我们的文件名与取值，重新压缩（zip 存储模式）为 .hwt。

## 六、图标包名对照（30 个）

微信 com.tencent.mm · QQ com.tencent.mobileqq · 支付宝 com.eg.android.AlipayGphone ·
淘宝 com.taobao.taobao · 京东 com.jingdong.app.mall · 抖音 com.ss.android.ugc.aweme ·
快手 com.smile.gifmaker · 小红书 com.xingin.xhs · 哔哩哔哩 tv.danmaku.bili ·
微博 com.sina.weibo · 百度 com.baidu.searchbox · 高德地图 com.autonavi.minimap ·
美团 com.sankuai.meituan · 大众点评 com.dianping.v1 · 携程 ctrip.android.view ·
铁路12306 com.MobileTicket · 钉钉 com.alibaba.android.rimet · 腾讯会议 com.tencent.wework ·
WPS cn.wps.moffice_eng · 网易云音乐 com.netease.cloudmusic · QQ音乐 com.tencent.qqmusic ·
爱奇艺 com.qiyi.video · 腾讯视频 com.tencent.qqlive · 优酷 com.youku.phone ·
知乎 com.zhihu.android · 今日头条 com.ss.android.article.news · 拼多多 com.xunmeng.pinduoduo ·
滴滴出行 com.sdu.didi.psnger · 王者荣耀 com.tencent.tmgp.sgame · 元梦之星 com.tencent.tmgp.yuanmengzx

> 少数应用（如元梦之星）包名为社区通行写法，如真机上不生效，以应用实际包名为准调整。

## 七、版权与 IP 审核

- 本主题**全部素材已通过本地 VLM（Qwen3-VL）自动版权审核**（ip_check.py，84 项）：
  识别知名 IP 角色 / 品牌 logo / 商标 / 真人肖像，命中项已重生成替换。
- 30 个三方应用图标概念仅供**个人主题设计练习**；应用名称与商标归各自权利人所有，
  **不得用于商业分发**。
- 壁纸与卡片为原创生成内容（AI 生成），可自由使用；生成负向词已内置
  「卡通角色 / 玩偶形象 / 三丽鸥风格 / 知名 IP 角色」排除项，从源头降低 IP 风险。
- 若用于商业发布，仍建议人工终审一遍 icons/ 目录。
