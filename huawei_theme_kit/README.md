# 华为主题素材生成套件（ComfyUI · HarmonyOS 5/6）

一套基于本地 ComfyUI 的华为主题素材生产线：**应用图标、静态壁纸、动态壁纸**，
风格为**可爱猫咪风**（软萌 Q 版猫咪、马卡龙配色、奶油质感、治愈系），
此前另有一套东方美学 / 国风版本（提示词库可切回）。

- 图像模型：**Qwen-Image 2.1**（base int8，25 步；turbo 8 步可选）
- 视频模型：**Wan2.2 5B TI2V**（推荐）／ Wan2.2 14B I2V・首尾帧（可选高质）
- 备选写实：FLUX.3 Klein（可选）
- 运行环境：RTX 5090 32GB · ComfyUI 0.45.0 · SageAttention

---

## 1. 目录结构

```
huawei_theme_kit/
├── workflows/            # UI 格式工作流（可直接拖进 ComfyUI 网页）
│   ├── 01_icon_master_qwen.json          图标母版 1024（25 步）
│   ├── 02_icon_master_qwen_turbo.json    图标母版（turbo 8 步）
│   ├── 03_wallpaper_desktop_3120.json    桌面壁纸 1536² → 4x 超分 → 3120²
│   ├── 04_wallpaper_mobile_1080x2340.json 手机壁纸 1088×2336 → 1080×2340
│   ├── 05_live_wallpaper_wan22_5b.json   动态壁纸（Wan2.2 5B，推荐）
│   ├── 06_live_wallpaper_wan22_i2v.json  动态壁纸（14B I2V，可选）
│   ├── 07_live_wallpaper_wan22_flf2v.json 动态壁纸（14B 首尾帧，可选）
│   ├── 08_flux3_klein_t2i.json           备选写实（FLUX.3，可选）
│   └── api/              # API 格式，供 scripts/*.py 自动跑批
├── prompts/
│   ├── icons.yaml        # 30 个应用图标概念 + 5 套配色
│   └── wallpapers.yaml   # 8 个国风壁纸主题（静态构图 + 运动提示词）
├── scripts/
│   ├── download_models.sh      模型下载（ModelScope 优先，hf-mirror 回退）
│   ├── build_workflows.py      重新生成全部工作流（改参数后运行）
│   ├── comfy_client.py         ComfyUI HTTP 客户端
│   ├── batch_icons.py          批量生成 30 个图标母版
│   ├── batch_wallpapers.py     批量生成 8 主题静态壁纸
│   ├── batch_video.py          Wan 5B 动态壁纸生成
│   ├── postprocess_icons.py    图标 → 256 PNG / 分层 / 总览图
│   ├── postprocess_wallpapers.py 壁纸 → 精确尺寸 JPG <3MB
│   ├── postprocess_video.py    视频 → 1080×2340 回文循环 H.264 ≤20MB
│   └── check_specs.py          华为规范自检
└── output/
    ├── icons_manifest.json     生成记录
    └── deliver/                # 最终交付物（check_specs 检查这里）
```

## 2. 华为主题规范速查（本套件的目标输出）

| 素材 | 格式 | 尺寸 | 其他硬性要求 |
|---|---|---|---|
| 应用图标 | PNG | 256×256 | 30 个三方图标；支持分层（前景透明 + 背景不透明） |
| 桌面壁纸 | JPG | 3120×3120 | 单张 < 3MB |
| 手机壁纸 | JPG | 1080×2340 | 单张 < 3MB |
| 动态壁纸 | MP4 (H.264) | 1080×2340 | 25~60fps、≤20s、≤20MB；建议 30fps + 18s 回文循环 |

## 3. 环境准备

```bash
# Python 依赖（/root/venv 已装好的情况下跳过）
pip install pyyaml pillow numpy

# 系统工具
apt install -y ffmpeg aria2   # 已装可跳过
```

启动 ComfyUI（本机已用 8800 端口）：

```bash
cd /root/ComfyUI
nohup /root/venv/bin/python main.py --listen --enable-cors-header \
  --port 8800 --use-sage-attention > /tmp/opencode/comfy.log 2>&1 &
```

## 4. 下载模型

必装（约 35GB，带宽 ~3.6MiB/s 时约 3 小时）：

```bash
bash scripts/download_models.sh
```

可选高质模型（约 +49GB：Wan 14B 双模型 + LoRA + FLUX.3 Klein）：

```bash
DOWNLOAD_OPTIONAL=1 bash scripts/download_models.sh
```

模型清单与去向：

| 文件 | 大小 | 目录 | 用途 |
|---|---|---|---|
| qwen_image_2.1_int8_convrot.safetensors | 6.7GB | diffusion_models | 图标/壁纸主模型 |
| qwen_image_2.1_turbo_int8_convrot.safetensors | ~6.7GB | diffusion_models | 快速版（可选） |
| qwen3vl_8b_int8_convrot.safetensors | ~8GB | text_encoders | Qwen 文本编码器 |
| qwen_image_2.1_vae_bf16.safetensors | ~0.3GB | vae | Qwen VAE |
| wan2.2_ti2v_5B_fp16.safetensors | 10GB | diffusion_models | 动态壁纸（推荐） |
| wan2.2_vae.safetensors | 1.4GB | vae | Wan2.2 VAE |
| umt5_xxl_fp8_e4m3fn_scaled.safetensors | 6.2GB | text_encoders | Wan 文本编码器 |
| 4x-UltraSharp.pth | ~65MB | upscale_models | 桌面壁纸 4x 超分 |

> 下载源说明：默认走 ModelScope（`modelscope.cn`），实测比 hf-mirror 快约 4-5 倍；
> FLUX.3 官方仓库是 gated，脚本用镜像 `ml-resources/flux-3-image-klein-comfy`。
> aria2 断点续传安全，中断后重跑同一脚本即可接着下。

## 5. 一条龙生产流程

```bash
cd /root/huawei_theme_kit

# ① 图标：30 个母版（1024²）→ 256 PNG + 分层 + 总览图
python3 scripts/batch_icons.py --turbo          # 先快速过一遍看风格
python3 scripts/batch_icons.py                  # 正式 25 步
python3 scripts/postprocess_icons.py            # -> output/icons/（需 --deliver 见下）

# ② 静态壁纸：8 主题 × 桌面/手机
python3 scripts/batch_wallpapers.py --all --kind both
python3 scripts/postprocess_wallpapers.py --output output/deliver/wallpapers

# ③ 动态壁纸：先用静态壁纸当首帧
python3 scripts/batch_video.py --image output/deliver/wallpapers/qinglv_sunrise_desktop_3120.jpg --preview
python3 scripts/batch_video.py --image output/deliver/wallpapers/qinglv_sunrise_desktop_3120.jpg
python3 scripts/postprocess_video.py            # -> output/deliver/live_wallpaper/

# ③.5 3D 元素 + 分层壁纸（前景透明 PNG，支持视差）
python3 scripts/batch_elements.py                       # 生成 6 种 3D 元素母版
python3 scripts/postprocess_elements.py                 # 抠图 -> 透明 PNG
python3 scripts/build_layered_wallpapers.py             # 合成 bg/fg/merged 三件组
# 元素配色与主题的搭配见 prompts/elements.yaml 的 pairing；可 --themes/--styles 单测

# ④ 打包华为主题 + 浏览器预览页（output/theme_package/）
python3 scripts/build_theme_package.py
cd output/theme_package && python3 -m http.server 8900   # 打开 http://127.0.0.1:8900/preview.html

# ⑤ 规范自检
python3 scripts/check_specs.py
```

> 注意：`postprocess_icons.py` 默认输出到 `output/icons/`；若要走规范自检，
> 用 `--output output/deliver/icons` 把 256 PNG 与分层一起放进去：
>
> ```bash
> python3 scripts/postprocess_icons.py --output output/deliver/icons
> python3 scripts/check_specs.py --icons
> ```

常用参数：

```bash
batch_icons.py     --only wechat,alipay --steps 12   # 指定图标 / 步数
batch_icons.py     --seed 42                          # 固定种子便于复现
batch_wallpapers.py --theme ink_peak --kind mobile    # 单主题单类型
batch_video.py     --width 704 --height 1280 --length 121 --steps 20 --cfg 5
postprocess_video.py --duration 18 --fps 30 --no-palindrome
```

## 6. 工作流参数速记

**Qwen-Image 2.1**（01-04 工作流）
- `UNETLoader → QwenImage21Cache → KSampler`（Cache 必须串在中间）
- 采样：steps 25 / cfg 1.0 / euler / simple / denoise 1.0
- Turbo 版：steps 8，其余相同
- 图标画布 1024²；桌面壁纸 1536²；手机壁纸 1088×2336（接近 1080×2340 比例）

**Wan2.2 5B TI2V**（05 工作流，推荐）
- `Wan22ImageToVideoLatent(704, 1280, 121, 1)`，121 帧 @24fps ≈ 5s 原始片段
- KSampler：steps 20 / cfg 5.0 / uni_pc / simple；`ModelSamplingSD3 shift=8`
- 显存不够时用 `--preview`（512×928 / 49 帧 / 12 步）

**Wan2.2 14B I2V / FLF2V**（06/07 工作流，可选）
- 4-step LoRA 加速：高噪 0→2、低噪 2→10000；steps 4 / cfg 1.0 / euler / simple / shift 5
- FLF2V 首尾帧放同一张图可得到天然无缝循环

**循环与交付**：原始片段较短，`postprocess_video.py` 用 ffmpeg 回文
（正放+倒放拼接）扩展到 18s 并保证首尾无缝，再 H.264 CRF 自适应压到 20MB 内。

## 7. 提示词维护

- 图标概念与配色：`prompts/icons.yaml`（30 条 `icons:` 条目，5 套马卡龙 `palettes:`）
- 壁纸主题：`prompts/wallpapers.yaml`（`desktop`/`mobile` 两种构图 + `motion` 运动描述）
- 负向词已内置在脚本与工作流中，改完 YAML 重跑批量脚本即生效，无需重建工作流。
- 若改了工作流结构，编辑 `scripts/build_workflows.py` 后运行
  `python3 scripts/build_workflows.py` 重新生成 UI + API 两套 JSON。

## 8. 实测性能（RTX 5090 32GB · SageAttention）

| 任务 | 参数 | 用时 |
|---|---|---|
| 图标母版 1024²（Base） | 25 步 | 首张 44s（含加载），之后 ~6s/张 |
| 图标母版 1024²（Turbo） | 8 步 | ~8s/张 |
| 桌面壁纸 1536² → 3120² | 25 步 + 4x 超分 | ~20s |
| 手机壁纸 1088×2336 | 25 步 | ~16s |
| Wan 5B 704×1280 | 121 帧 / 20 步 | ~124s |
| Wan 14B I2V 704×1520 | 81 帧 / 4 步 LoRA | ~160s |
| Wan 14B FLF2V 704×760 | 81 帧 / 4 步 LoRA | ~60s |
| FLUX.3 Klein 1024² | 15 步 | ~14s |
| 回文循环 + 1080×2340 编码 | 18s @30fps | ~1-2min |

> 注意：Wan 14B 的 `WanImageToVideo` / `WanFirstLastFrameToVideo` 节点会把首帧
>（或尾帧）嵌入重写进条件向量，采样器的 positive/negative **必须接这两个节点的输出**，
> 直接接文本编码的条件会导致输出灰图。工作流已按此修正。

## 9. 常见问题

| 现象 | 处理 |
|---|---|
| `value_not_in_list: vae_name/clip_name...` | 对应模型还没下完，看 `download_models.sh` 输出 |
| `Invalid image file: theme_source.png` | 正常，动态壁纸工作流需要先跑 `batch_video.py --image ...` 注入首帧 |
| aria2 下载中断留下 `.aria2` 文件 | 重跑脚本会自动续传；确认无 `.aria2` 残留才算完成 |
| 下载速度掉到几十 KiB/s | ModelScope 单连接会慢，脚本已用 16 连接分块；也可手动换回退 URL |
| 图标抠图边缘有彩边 | `postprocess_icons.py` 已做收缩+羽化；仍明显就加大 `--margin` |
| 视频超 20MB | `postprocess_video.py` 会自动提高 CRF 重编码，无需手动干预 |

## 10. 版权与使用说明

- 30 个三方应用图标概念仅供**个人主题设计练习**；微信、淘宝等名称与对应商标
  归各自权利人所有，含商标元素的成品**不得商业分发**。
- 生成的山水/花鸟等原创壁纸与动态壁纸可自由使用。
- 模型许可：Qwen-Image、Wan2.2 遵循其官方许可（详见各模型仓库）。


## 评估与闭环

```bash
python3 scripts/eval_report.py     # v1 技术质量：清晰度/曝光/OCR文字/查重/一致性/视频稳定性
python3 scripts/eval_vlm.py        # v2 语义评估：Qwen3-VL 检艺术字/主体/瑕疵/满版
python3 scripts/auto_fix.py        # 闭环：评估 fail 项自动换种子重生成并复检
bash scripts/run_all.sh            # 一键全流程（元素→图标→壁纸→卡片→分层→视频→打包→QA→评估）
bash scripts/run_all.sh icons qa   # 只跑指定阶段
```
评估报告：`output/eval/report.json`（v1）+ `output/eval/vlm_report.json`（v2 语义）

## 远程预览隧道（自动看门狗）

```bash
setsid bash scripts/tunnel_watchdog.sh &    # 启动后常驻
```
- 每 5 分钟自检：服务掉线自动重启 http.server；隧道断线/限流自动重开
- **最新地址始终在** `output/tunnel_url.txt`
- 手动查看：`cat output/tunnel_url.txt`
