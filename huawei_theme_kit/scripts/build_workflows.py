#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成华为主题套件所需的 ComfyUI 工作流。

同时输出两种格式：
  - workflows/*.json      UI 格式，可直接拖进 ComfyUI 界面
  - workflows/api/*.json  API 格式，供 scripts/*.py 自动跑批使用

所有工作流均为「平铺」结构（不使用 subgraph），方便在 UI 中直接改参数。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF_DIR = os.path.join(ROOT, "workflows")
API_DIR = os.path.join(WF_DIR, "api")

# ---------------------------------------------------------------- node schema
WIDGETS = {
    "UNETLoader": ["unet_name", "weight_dtype"],
    "CLIPLoader": ["clip_name", "type", "device"],
    "VAELoader": ["vae_name"],
    "CLIPTextEncode": ["text"],
    "TextEncodeQwenImage21": ["prompt", "negative_prompt", "resolution"],
    "EmptyLatentImage": ["width", "height", "batch_size"],
    "EmptyFlux2LatentImage": ["width", "height", "batch_size"],
    "KSampler": ["seed", "steps", "cfg", "sampler_name", "scheduler", "denoise"],
    "KSamplerAdvanced": [
        "add_noise", "noise_seed", "steps", "cfg", "sampler_name", "scheduler",
        "start_at_step", "end_at_step", "return_with_leftover_noise",
    ],
    "VAEDecode": [],
    "SaveImage": ["filename_prefix"],
    "LoadImage": ["image"],
    "WanImageToVideo": ["width", "height", "length", "batch_size"],
    "WanFirstLastFrameToVideo": ["width", "height", "length", "batch_size"],
    "ModelSamplingSD3": ["shift"],
    "LoraLoaderModelOnly": ["lora_name", "strength_model"],
    "CreateVideo": ["fps"],
    "SaveVideo": ["filename_prefix", "format", "codec"],
    "UpscaleModelLoader": ["model_name"],
    "ImageUpscaleWithModel": [],
    "ImageScale": ["upscale_method", "width", "height", "crop"],
    "QwenImage21Cache": ["device", "dtype"],
    "Wan22ImageToVideoLatent": ["width", "height", "length", "batch_size"],
}

INPUTS = {
    "UNETLoader": [],
    "CLIPLoader": [],
    "VAELoader": [],
    "CLIPTextEncode": ["clip"],
    "TextEncodeQwenImage21": ["clip"],
    "EmptyLatentImage": [],
    "EmptyFlux2LatentImage": [],
    "KSampler": ["model", "positive", "negative", "latent_image"],
    "KSamplerAdvanced": ["model", "positive", "negative", "latent_image"],
    "VAEDecode": ["samples", "vae"],
    "SaveImage": ["images"],
    "LoadImage": [],
    "WanImageToVideo": ["positive", "negative", "vae", "start_image"],
    "WanFirstLastFrameToVideo": ["positive", "negative", "vae", "start_image", "end_image"],
    "ModelSamplingSD3": ["model"],
    "LoraLoaderModelOnly": ["model"],
    "CreateVideo": ["images"],
    "SaveVideo": ["video"],
    "UpscaleModelLoader": [],
    "ImageUpscaleWithModel": ["upscale_model", "image"],
    "ImageScale": ["image"],
    "QwenImage21Cache": ["model"],
    "Wan22ImageToVideoLatent": ["vae", "start_image"],
}

OUTPUTS = {
    "UNETLoader": ["MODEL"],
    "CLIPLoader": ["CLIP"],
    "VAELoader": ["VAE"],
    "CLIPTextEncode": ["CONDITIONING"],
    "TextEncodeQwenImage21": ["CONDITIONING", "CONDITIONING", "LATENT"],
    "EmptyLatentImage": ["LATENT"],
    "EmptyFlux2LatentImage": ["LATENT"],
    "KSampler": ["LATENT"],
    "KSamplerAdvanced": ["LATENT"],
    "VAEDecode": ["IMAGE"],
    "SaveImage": ["IMAGE"],
    "LoadImage": ["IMAGE", "MASK"],
    "WanImageToVideo": ["CONDITIONING", "CONDITIONING", "LATENT"],
    "WanFirstLastFrameToVideo": ["CONDITIONING", "CONDITIONING", "LATENT"],
    "ModelSamplingSD3": ["MODEL"],
    "LoraLoaderModelOnly": ["MODEL"],
    "CreateVideo": ["VIDEO"],
    "SaveVideo": ["VIDEO"],
    "UpscaleModelLoader": ["UPSCALE_MODEL"],
    "ImageUpscaleWithModel": ["IMAGE"],
    "ImageScale": ["IMAGE"],
    "QwenImage21Cache": ["MODEL"],
    "Wan22ImageToVideoLatent": ["LATENT"],
}

OPTIONAL_INPUTS = {
    "TextEncodeQwenImage21": {"vae", "images.image_1"},
    "WanImageToVideo": {"clip_vision_output", "start_image", "ref_pad_image"},
    "WanFirstLastFrameToVideo": {
        "clip_vision_start_image", "clip_vision_end_image", "start_image", "end_image",
    },
    "CreateVideo": {"audio", "bit_depth", "color_space", "chroma_subsampling", "codec"},
    "Wan22ImageToVideoLatent": {"start_image"},
}

OUTPUT_ALIASES = {
    "TextEncodeQwenImage21": {"positive": 0, "negative": 1, "latent": 2},
    "WanImageToVideo": {"positive": 0, "negative": 1, "latent": 2},
    "WanFirstLastFrameToVideo": {"positive": 0, "negative": 1, "latent": 2},
}

INPUT_TYPES = {
    "clip": "CLIP", "model": "MODEL", "positive": "CONDITIONING",
    "negative": "CONDITIONING", "latent_image": "LATENT", "vae": "VAE",
    "samples": "LATENT", "images": "IMAGE", "image": "IMAGE",
    "start_image": "IMAGE", "end_image": "IMAGE", "video": "VIDEO",
    "upscale_model": "UPSCALE_MODEL",
}

# 中文界面里常用节点的标题（可选）
TITLES = {}


class Node:
    def __init__(self, wf, ntype, pos, size, widgets=None, title=None, mode=0):
        self.wf = wf
        self.id = wf.next_node_id()
        self.type = ntype
        self.pos = list(pos)
        self.size = list(size)
        self.widgets = dict(widgets or {})
        self.title = title
        self.mode = mode
        self.links_in = {}   # input name -> link id
        self.links_out = {}  # output slot -> [link ids]
        self.order = wf.next_order()
        wf.nodes.append(self)

    def out(self, name):
        aliases = OUTPUT_ALIASES.get(self.type, {})
        if name in aliases:
            return aliases[name]
        return OUTPUTS[self.type].index(name)

    def inp(self, name):
        return INPUTS[self.type].index(name)


class Workflow:
    def __init__(self, name, filename, api_filename=None):
        self.name = name
        self.filename = filename
        self.api_filename = api_filename
        self.nodes = []
        self.links = []
        self._node_id = 0
        self._link_id = 0
        self._order = 0

    def next_node_id(self):
        self._node_id += 1
        return self._node_id

    def next_link_id(self):
        self._link_id += 1
        return self._link_id

    def next_order(self):
        self._order += 1
        return self._order

    def add(self, ntype, pos, size=(320, 120), widgets=None, title=None, mode=0):
        return Node(self, ntype, pos, size, widgets, title, mode)

    def link(self, src, src_out, dst, dst_in):
        sid = src.id
        sslot = src.out(src_out)
        dslot = dst.inp(dst_in)
        ltype = OUTPUTS[src.type][sslot]
        lid = self.next_link_id()
        self.links.append([lid, sid, sslot, dst.id, dslot, ltype])
        dst.links_in[dst_in] = lid
        src.links_out.setdefault(sslot, []).append(lid)
        return lid

    # ---------------------------------------------------------------- emit UI
    def ui_json(self):
        nodes = []
        for n in self.nodes:
            inputs = []
            for name in INPUTS[n.type]:
                entry = {"name": name, "type": INPUT_TYPES.get(name, "COMBO")}
                if name in OPTIONAL_INPUTS.get(n.type, set()):
                    entry["shape"] = 7
                entry["link"] = n.links_in.get(name)
                inputs.append(entry)
            outs = []
            for slot, otype in enumerate(OUTPUTS[n.type]):
                outs.append({
                    "name": otype, "type": otype,
                    "links": n.links_out.get(slot, []),
                    "slot_index": slot,
                })
            wv, wvn = self._widget_values(n)
            node = {
                "id": n.id,
                "type": n.type,
                "pos": n.pos,
                "size": n.size,
                "flags": {},
                "order": n.order,
                "mode": n.mode,
                "inputs": inputs,
                "outputs": outs,
                "properties": {"Node name for S&R": n.type},
                "widgets_values": wv,
                "widgets_values_named": wvn,
            }
            if n.title:
                node["title"] = n.title
            nodes.append(node)
        return {
            "id": "hw-theme-" + self.filename.replace(".json", ""),
            "revision": 0,
            "last_node_id": self._node_id,
            "last_link_id": self._link_id,
            "nodes": nodes,
            "links": self.links,
            "groups": [],
            "config": {},
            "extra": {"ds": {"scale": 0.85, "offset": [40, 40]}},
            "version": 0.4,
        }

    def _widget_values(self, n):
        names = WIDGETS[n.type]
        wv = []
        wvn = {}
        for name in names:
            val = n.widgets[name]
            # 种子后面在 UI 里要跟一个 control_after_generate
            if name in ("seed", "noise_seed"):
                wv.append(val)
                wv.append(n.widgets.get("control_after_generate", "randomize"))
                wvn[name] = val
                wvn["control_after_generate"] = n.widgets.get("control_after_generate", "randomize")
            else:
                wv.append(val)
                wvn[name] = val
        return wv, wvn

    # ---------------------------------------------------------------- emit API
    def api_json(self):
        prompt = {}
        for n in self.nodes:
            if n.mode == 4:  # bypassed
                continue
            inputs = {}
            for name, val in n.widgets.items():
                if name == "control_after_generate":
                    continue
                inputs[name] = val
            for name, lid in n.links_in.items():
                link = next(x for x in self.links if x[0] == lid)
                src = next(x for x in self.nodes if x.id == link[1])
                inputs[name] = [str(src.id), link[2]]
            prompt[str(n.id)] = {"class_type": n.type, "inputs": inputs}
        return prompt


# ---------------------------------------------------------------- common bits
Q_NEG = ("低分辨率，低画质，模糊，噪点，过曝，色彩浑浊，构图混乱，文字，字母，数字，"
         "水印，签名，多余装饰，变形，AI 感，塑料感，脏边，裁切")

ICON_PROMPT = (
    "可爱狗狗毛绒主题应用图标，{app}。{motif}。\n"
    "统一设计语言：圆角方形 squircle 底座，{palette}，软萌 3D 渲染质感，"
    "奶油质感圆润倒角，Q 版比例，柔和均匀光照，治愈系马卡龙配色，超精细细节。\n"
    "纯色背景，图标居中，无文字，无字母，无数字，无 logo，无水印。"
)
ICON_PALETTE = "薄荷绿与奶白，奶油黄点缀"

WALL_PROMPT = (
    "可爱狗狗毛绒主题手机壁纸，满版全出血构图，画面完全铺满整个画布直到四边，没有边框，没有画框。\n"
    "主题：{theme}。{detail}\n"
    "构图：{layout}。色彩：{palette}。"
    "治愈系毛绒植绒玩偶质感，Q 版狗狗圆滚滚，柔和奶油色调与柔和光影，电影级质感，超精细，8K。\n"
    "无文字，无字母，无水印，无边框，无画框，无四角圆角，无边缘留白。"
)

MOTION_PROMPT = (
    "可爱狗狗毛绒风格动态壁纸循环动画。画面中的{subject}轻微动起来，{motion}，"
    "整体氛围软萌治愈，光线柔和呼吸，镜头固定，节奏舒缓，无缝循环，"
    "画面稳定，无闪烁，无跳变，无文字，无水印。"
)


def qwen_icon(wf, prompt, seed=0, steps=25, turbo=False, prefix="icons/master/icon_master"):
    unet = wf.add("UNETLoader", (0, 0), (420, 90), {
        "unet_name": ("qwen_image_2.1_turbo_int8_convrot.safetensors" if turbo
                      else "qwen_image_2.1_int8_convrot.safetensors"),
        "weight_dtype": "default",
    }, title="Qwen-Image 2.1 主模型")
    clip = wf.add("CLIPLoader", (0, 150), (420, 120), {
        "clip_name": "qwen3vl_8b_int8_convrot.safetensors",
        "type": "qwen_image", "device": "default",
    }, title="Qwen3-VL 文本编码器")
    vae = wf.add("VAELoader", (0, 320), (420, 70), {
        "vae_name": "qwen_image_2.1_vae_bf16.safetensors",
    }, title="Qwen VAE")
    cache = wf.add("QwenImage21Cache", (470, 0), (300, 90), {
        "device": "auto", "dtype": "default",
    }, title="Qwen 2.1 加速缓存")
    enc = wf.add("TextEncodeQwenImage21", (470, 150), (560, 420), {
        "prompt": prompt, "negative_prompt": Q_NEG, "resolution": 1024,
    }, title="图标提示词")
    lat = wf.add("EmptyLatentImage", (470, 620), (300, 120), {
        "width": 1024, "height": 1024, "batch_size": 1,
    }, title="1024×1024 画布")
    ks = wf.add("KSampler", (1080, 150), (300, 300), {
        "seed": seed, "control_after_generate": "randomize",
        "steps": (8 if turbo else steps), "cfg": 1.0,
        "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0,
    }, title="采样")
    dec = wf.add("VAEDecode", (1430, 150), (240, 60), {}, title="解码")
    save = wf.add("SaveImage", (1430, 260), (480, 520), {
        "filename_prefix": prefix,
    }, title="保存图标母版 1024")
    wf.link(unet, "MODEL", cache, "model")
    wf.link(cache, "MODEL", ks, "model")
    wf.link(clip, "CLIP", enc, "clip")
    wf.link(enc, "positive", ks, "positive")
    wf.link(enc, "negative", ks, "negative")
    wf.link(lat, "LATENT", ks, "latent_image")
    wf.link(ks, "LATENT", dec, "samples")
    wf.link(vae, "VAE", dec, "vae")
    wf.link(dec, "IMAGE", save, "images")
    return wf


def qwen_wallpaper(wf, prompt, width, height, prefix, upscale_to=None, use_upscaler=True):
    unet = wf.add("UNETLoader", (0, 0), (420, 90), {
        "unet_name": "qwen_image_2.1_int8_convrot.safetensors", "weight_dtype": "default",
    }, title="Qwen-Image 2.1 主模型")
    clip = wf.add("CLIPLoader", (0, 150), (420, 120), {
        "clip_name": "qwen3vl_8b_int8_convrot.safetensors",
        "type": "qwen_image", "device": "default",
    }, title="Qwen3-VL 文本编码器")
    vae = wf.add("VAELoader", (0, 320), (420, 70), {
        "vae_name": "qwen_image_2.1_vae_bf16.safetensors",
    }, title="Qwen VAE")
    cache = wf.add("QwenImage21Cache", (470, 0), (300, 90), {
        "device": "auto", "dtype": "default",
    }, title="Qwen 2.1 加速缓存")
    enc = wf.add("TextEncodeQwenImage21", (470, 150), (560, 420), {
        "prompt": prompt, "negative_prompt": Q_NEG, "resolution": 1024,
    }, title="壁纸提示词")
    lat = wf.add("EmptyLatentImage", (470, 620), (300, 120), {
        "width": width, "height": height, "batch_size": 1,
    }, title=f"{width}×{height} 画布")
    ks = wf.add("KSampler", (1080, 150), (300, 300), {
        "seed": 0, "control_after_generate": "randomize", "steps": 25, "cfg": 1.0,
        "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0,
    }, title="采样")
    dec = wf.add("VAEDecode", (1430, 150), (240, 60), {}, title="解码")
    save = wf.add("SaveImage", (1430, 260), (480, 420), {
        "filename_prefix": prefix + "_native",
    }, title="保存原生尺寸")
    wf.link(unet, "MODEL", cache, "model")
    wf.link(cache, "MODEL", ks, "model")
    wf.link(clip, "CLIP", enc, "clip")
    wf.link(enc, "positive", ks, "positive")
    wf.link(enc, "negative", ks, "negative")
    wf.link(lat, "LATENT", ks, "latent_image")
    wf.link(ks, "LATENT", dec, "samples")
    wf.link(vae, "VAE", dec, "vae")
    wf.link(dec, "IMAGE", save, "images")

    if upscale_to:
        src_img = dec
        if use_upscaler:
            um = wf.add("UpscaleModelLoader", (1430, 740), (420, 90), {
                "model_name": "4x-UltraSharp.pth",
            }, title="4x 超分模型")
            up = wf.add("ImageUpscaleWithModel", (1900, 150), (260, 60), {}, title="4x 超分")
            wf.link(dec, "IMAGE", up, "image")
            wf.link(um, "UPSCALE_MODEL", up, "upscale_model")
            src_img = up
        sc = wf.add("ImageScale", (1900, 260), (300, 160), {
            "upscale_method": "lanczos",
            "width": upscale_to[0], "height": upscale_to[1], "crop": "disabled",
        }, title=f"缩放到 {upscale_to[0]}×{upscale_to[1]}")
        save2 = wf.add("SaveImage", (2250, 150), (480, 520), {
            "filename_prefix": prefix,
        }, title="保存交付尺寸")
        wf.link(src_img, "IMAGE", sc, "image")
        wf.link(sc, "IMAGE", save2, "images")
    return wf


def wan_i2v(wf, positive, prefix="video/live_wallpaper_raw"):
    hi = wf.add("UNETLoader", (0, 0), (460, 90), {
        "unet_name": "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors",
        "weight_dtype": "default",
    }, title="Wan2.2 高噪模型")
    hi_lora = wf.add("LoraLoaderModelOnly", (0, 130), (460, 110), {
        "lora_name": "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors",
        "strength_model": 1.0,
    }, title="高噪 4-step LoRA")
    hi_s = wf.add("ModelSamplingSD3", (0, 280), (300, 80), {"shift": 5.0}, title="shift 5")
    lo = wf.add("UNETLoader", (0, 400), (460, 90), {
        "unet_name": "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors",
        "weight_dtype": "default",
    }, title="Wan2.2 低噪模型")
    lo_lora = wf.add("LoraLoaderModelOnly", (0, 530), (460, 110), {
        "lora_name": "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors",
        "strength_model": 1.0,
    }, title="低噪 4-step LoRA")
    lo_s = wf.add("ModelSamplingSD3", (0, 680), (300, 80), {"shift": 5.0}, title="shift 5")

    clip = wf.add("CLIPLoader", (0, 800), (460, 120), {
        "clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        "type": "wan", "device": "default",
    }, title="UMT5 文本编码器")
    pos = wf.add("CLIPTextEncode", (520, 800), (520, 260), {"text": positive}, title="运动提示词")
    neg = wf.add("CLIPTextEncode", (520, 1100), (520, 220), {
        "text": ("色调艳丽，过曝，静态，细节模糊不清，字幕，水印，风格化过度，画面发灰，"
                 "最差质量，低质量，JPEG 压缩残留，畸形，扭曲，闪烁，跳帧，静止不动"),
    }, title="负向提示词")
    vae = wf.add("VAELoader", (0, 960), (460, 70), {
        "vae_name": "wan_2.1_vae.safetensors",
    }, title="Wan VAE")
    img = wf.add("LoadImage", (520, 0), (420, 420), {"image": "theme_source.png"},
                 title="首帧：先放一张 Qwen 生成的壁纸")
    i2v = wf.add("WanImageToVideo", (1090, 0), (320, 160), {
        "width": 704, "height": 1520, "length": 81, "batch_size": 1,
    }, title="Wan I2V 704×1520 / 81 帧")
    ks1 = wf.add("KSamplerAdvanced", (1470, 0), (340, 360), {
        "add_noise": "enable", "noise_seed": 0, "control_after_generate": "randomize",
        "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
        "start_at_step": 0, "end_at_step": 2, "return_with_leftover_noise": "disable",
    }, title="高噪采样 0→2")
    ks2 = wf.add("KSamplerAdvanced", (1850, 0), (340, 360), {
        "add_noise": "disable", "noise_seed": 0, "control_after_generate": "fixed",
        "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
        "start_at_step": 2, "end_at_step": 10000, "return_with_leftover_noise": "disable",
    }, title="低噪采样 2→结束")
    dec = wf.add("VAEDecode", (2230, 0), (240, 60), {}, title="解码")
    vid = wf.add("CreateVideo", (2230, 120), (300, 120), {"fps": 16}, title="16fps 组装")
    save = wf.add("SaveVideo", (2580, 120), (420, 300), {
        "filename_prefix": prefix, "format": "auto", "codec": "auto",
    }, title="保存 MP4")

    wf.link(hi, "MODEL", hi_lora, "model")
    wf.link(hi_lora, "MODEL", hi_s, "model")
    wf.link(lo, "MODEL", lo_lora, "model")
    wf.link(lo_lora, "MODEL", lo_s, "model")
    wf.link(clip, "CLIP", pos, "clip")
    wf.link(clip, "CLIP", neg, "clip")
    wf.link(pos, "CONDITIONING", i2v, "positive")
    wf.link(neg, "CONDITIONING", i2v, "negative")
    wf.link(vae, "VAE", i2v, "vae")
    wf.link(img, "IMAGE", i2v, "start_image")
    wf.link(hi_s, "MODEL", ks1, "model")
    # 采样器必须使用 I2V 节点输出的条件（已注入首帧嵌入）
    wf.link(i2v, "positive", ks1, "positive")
    wf.link(i2v, "negative", ks1, "negative")
    wf.link(i2v, "LATENT", ks1, "latent_image")
    wf.link(lo_s, "MODEL", ks2, "model")
    wf.link(i2v, "positive", ks2, "positive")
    wf.link(i2v, "negative", ks2, "negative")
    wf.link(ks1, "LATENT", ks2, "latent_image")
    wf.link(ks2, "LATENT", dec, "samples")
    wf.link(vae, "VAE", dec, "vae")
    wf.link(dec, "IMAGE", vid, "images")
    wf.link(vid, "VIDEO", save, "video")
    return wf


def wan_flf2v(wf, positive, prefix="video/live_wallpaper_loop_raw"):
    hi = wf.add("UNETLoader", (0, 0), (460, 90), {
        "unet_name": "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors",
        "weight_dtype": "default",
    }, title="Wan2.2 高噪模型")
    hi_lora = wf.add("LoraLoaderModelOnly", (0, 130), (460, 110), {
        "lora_name": "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors",
        "strength_model": 1.0,
    }, title="高噪 4-step LoRA")
    hi_s = wf.add("ModelSamplingSD3", (0, 280), (300, 80), {"shift": 5.0}, title="shift 5")
    lo = wf.add("UNETLoader", (0, 400), (460, 90), {
        "unet_name": "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors",
        "weight_dtype": "default",
    }, title="Wan2.2 低噪模型")
    lo_lora = wf.add("LoraLoaderModelOnly", (0, 530), (460, 110), {
        "lora_name": "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors",
        "strength_model": 1.0,
    }, title="低噪 4-step LoRA")
    lo_s = wf.add("ModelSamplingSD3", (0, 680), (300, 80), {"shift": 5.0}, title="shift 5")
    clip = wf.add("CLIPLoader", (0, 800), (460, 120), {
        "clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        "type": "wan", "device": "default",
    }, title="UMT5 文本编码器")
    pos = wf.add("CLIPTextEncode", (520, 800), (520, 260), {"text": positive}, title="运动提示词")
    neg = wf.add("CLIPTextEncode", (520, 1100), (520, 220), {
        "text": ("色调艳丽，过曝，静态，细节模糊不清，字幕，水印，风格化过度，画面发灰，"
                 "最差质量，低质量，JPEG 压缩残留，畸形，扭曲，闪烁，跳帧，静止不动"),
    }, title="负向提示词")
    vae = wf.add("VAELoader", (0, 960), (460, 70), {
        "vae_name": "wan_2.1_vae.safetensors",
    }, title="Wan VAE")
    img1 = wf.add("LoadImage", (520, 0), (420, 420), {"image": "theme_loop_start.png"},
                  title="首帧")
    img2 = wf.add("LoadImage", (980, 0), (420, 420), {"image": "theme_loop_end.png"},
                  title="尾帧（与首帧同图=无缝循环）")
    flf = wf.add("WanFirstLastFrameToVideo", (1470, 0), (330, 180), {
        "width": 704, "height": 1520, "length": 81, "batch_size": 1,
    }, title="Wan 首尾帧 704×1520 / 81 帧")
    ks1 = wf.add("KSamplerAdvanced", (1840, 0), (340, 360), {
        "add_noise": "enable", "noise_seed": 0, "control_after_generate": "randomize",
        "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
        "start_at_step": 0, "end_at_step": 2, "return_with_leftover_noise": "disable",
    }, title="高噪采样 0→2")
    ks2 = wf.add("KSamplerAdvanced", (2220, 0), (340, 360), {
        "add_noise": "disable", "noise_seed": 0, "control_after_generate": "fixed",
        "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
        "start_at_step": 2, "end_at_step": 10000, "return_with_leftover_noise": "disable",
    }, title="低噪采样 2→结束")
    dec = wf.add("VAEDecode", (2600, 0), (240, 60), {}, title="解码")
    vid = wf.add("CreateVideo", (2600, 120), (300, 120), {"fps": 16}, title="16fps 组装")
    save = wf.add("SaveVideo", (2950, 120), (420, 300), {
        "filename_prefix": prefix, "format": "auto", "codec": "auto",
    }, title="保存 MP4")

    wf.link(hi, "MODEL", hi_lora, "model")
    wf.link(hi_lora, "MODEL", hi_s, "model")
    wf.link(lo, "MODEL", lo_lora, "model")
    wf.link(lo_lora, "MODEL", lo_s, "model")
    wf.link(clip, "CLIP", pos, "clip")
    wf.link(clip, "CLIP", neg, "clip")
    wf.link(pos, "CONDITIONING", flf, "positive")
    wf.link(neg, "CONDITIONING", flf, "negative")
    wf.link(vae, "VAE", flf, "vae")
    wf.link(img1, "IMAGE", flf, "start_image")
    wf.link(img2, "IMAGE", flf, "end_image")
    wf.link(hi_s, "MODEL", ks1, "model")
    # 采样器必须使用 FLF2V 节点输出的条件（已注入首尾帧嵌入）
    wf.link(flf, "positive", ks1, "positive")
    wf.link(flf, "negative", ks1, "negative")
    wf.link(flf, "LATENT", ks1, "latent_image")
    wf.link(lo_s, "MODEL", ks2, "model")
    wf.link(flf, "positive", ks2, "positive")
    wf.link(flf, "negative", ks2, "negative")
    wf.link(ks1, "LATENT", ks2, "latent_image")
    wf.link(ks2, "LATENT", dec, "samples")
    wf.link(vae, "VAE", dec, "vae")
    wf.link(dec, "IMAGE", vid, "images")
    wf.link(vid, "VIDEO", save, "video")
    return wf


def wan_5b_ti2v(wf, positive, prefix="video/live_wallpaper_5b_raw"):
    """Wan2.2 5B TI2V：单模型、20 步，显存友好，适合快速产出动态壁纸。"""
    unet = wf.add("UNETLoader", (0, 0), (460, 90), {
        "unet_name": "wan2.2_ti2v_5B_fp16.safetensors",
        "weight_dtype": "default",
    }, title="Wan2.2 5B TI2V")
    ms = wf.add("ModelSamplingSD3", (0, 120), (300, 80), {"shift": 8.0}, title="shift 8")
    clip = wf.add("CLIPLoader", (0, 240), (460, 120), {
        "clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        "type": "wan", "device": "default",
    }, title="UMT5 文本编码器")
    pos = wf.add("CLIPTextEncode", (520, 0), (540, 280), {"text": positive}, title="运动提示词")
    neg = wf.add("CLIPTextEncode", (520, 310), (540, 220), {
        "text": ("色调艳丽，过曝，静态，细节模糊不清，字幕，水印，风格化过度，画面发灰，"
                 "最差质量，低质量，JPEG 压缩残留，畸形，扭曲，闪烁，跳帧，静止不动"),
    }, title="负向提示词")
    vae = wf.add("VAELoader", (0, 400), (460, 70), {
        "vae_name": "wan2.2_vae.safetensors",
    }, title="Wan2.2 VAE")
    img = wf.add("LoadImage", (520, 570), (420, 420), {"image": "theme_source.png"},
                 title="首帧：Qwen 生成的壁纸")
    lat = wf.add("Wan22ImageToVideoLatent", (1100, 0), (350, 180), {
        "width": 704, "height": 1280, "length": 121, "batch_size": 1,
    }, title="704×1280 / 121 帧 @24fps")
    ks = wf.add("KSampler", (1500, 0), (300, 300), {
        "seed": 0, "control_after_generate": "randomize", "steps": 20, "cfg": 5.0,
        "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0,
    }, title="采样 20 步")
    dec = wf.add("VAEDecode", (1850, 0), (240, 60), {}, title="解码")
    vid = wf.add("CreateVideo", (1850, 120), (300, 120), {"fps": 24}, title="24fps 组装")
    save = wf.add("SaveVideo", (2200, 120), (420, 300), {
        "filename_prefix": prefix, "format": "auto", "codec": "auto",
    }, title="保存 MP4")

    wf.link(unet, "MODEL", ms, "model")
    wf.link(clip, "CLIP", pos, "clip")
    wf.link(clip, "CLIP", neg, "clip")
    wf.link(vae, "VAE", lat, "vae")
    wf.link(img, "IMAGE", lat, "start_image")
    wf.link(ms, "MODEL", ks, "model")
    wf.link(pos, "CONDITIONING", ks, "positive")
    wf.link(neg, "CONDITIONING", ks, "negative")
    wf.link(lat, "LATENT", ks, "latent_image")
    wf.link(ks, "LATENT", dec, "samples")
    wf.link(vae, "VAE", dec, "vae")
    wf.link(dec, "IMAGE", vid, "images")
    wf.link(vid, "VIDEO", save, "video")
    return wf


def flux3_t2i(wf, prompt, prefix="flux3/flux3_klein"):
    unet = wf.add("UNETLoader", (0, 0), (480, 90), {
        "unet_name": "flux3-image-klein-base-int8-convrot.safetensors",
        "weight_dtype": "default",
    }, title="FLUX.3 Klein 主模型")
    clip = wf.add("CLIPLoader", (0, 150), (480, 120), {
        "clip_name": "qwen3vl_4b_int8_convrot.safetensors",
        "type": "flux3", "device": "default",
    }, title="Qwen3-VL 4B 文本编码器")
    vae = wf.add("VAELoader", (0, 320), (480, 70), {
        "vae_name": "flux2-vae.safetensors",
    }, title="Flux2 VAE")
    enc = wf.add("CLIPTextEncode", (530, 0), (560, 420), {"text": prompt}, title="提示词")
    neg = wf.add("CLIPTextEncode", (530, 450), (560, 200), {"text": ""}, title="负向（留空）")
    lat = wf.add("EmptyFlux2LatentImage", (530, 690), (320, 120), {
        "width": 1024, "height": 1024, "batch_size": 1,
    }, title="1024×1024 画布")
    ks = wf.add("KSampler", (1140, 0), (300, 300), {
        "seed": 0, "control_after_generate": "randomize", "steps": 15, "cfg": 1.0,
        "sampler_name": "er_sde", "scheduler": "simple", "denoise": 1.0,
    }, title="采样 15 步")
    dec = wf.add("VAEDecode", (1490, 0), (240, 60), {}, title="解码")
    save = wf.add("SaveImage", (1490, 110), (480, 520), {"filename_prefix": prefix},
                  title="保存")
    wf.link(unet, "MODEL", ks, "model")
    wf.link(clip, "CLIP", enc, "clip")
    wf.link(clip, "CLIP", neg, "clip")
    wf.link(enc, "CONDITIONING", ks, "positive")
    wf.link(neg, "CONDITIONING", ks, "negative")
    wf.link(lat, "LATENT", ks, "latent_image")
    wf.link(ks, "LATENT", dec, "samples")
    wf.link(vae, "VAE", dec, "vae")
    wf.link(dec, "IMAGE", save, "images")
    return wf


# ---------------------------------------------------------------- workflows
ICON_DEMO = ICON_PROMPT.format(
    app="微信 WeChat 图标概念：狗狗对话",
    motif="两枚圆滚滚的对话气泡上下叠合，气泡上立着两只垂下的狗狗耳朵",
    palette=ICON_PALETTE,)

WALL_DESKTOP_DEMO = WALL_PROMPT.format(
    theme="云朵汪梦",
    detail="一只圆滚滚的金毛小狗睡在巨大云朵上，金色阳光洒满云海。",
    layout="正方形构图，主体猫咪位于画面中心偏下，上方留出大面积天空",
    palette="奶油黄、奶白、淡金、浅橘",)

WALL_MOBILE_DEMO = WALL_PROMPT.format(
    theme="月夜守汪",
    detail="一只毛绒小狗坐在窗台仰望圆月，夜空星光点点。",
    layout="竖屏构图，主体猫咪位于画面下三分之一，上方大面积留白",
    palette="深蓝紫、月白、暖黄灯火",)

MOTION_DEMO = MOTION_PROMPT.format(
    subject="云雾与山间流光",
    motion="云海如潮水般缓缓涌动，晨光在云层间明暗呼吸，松枝随风轻摆",
)


def main():
    os.makedirs(WF_DIR, exist_ok=True)
    os.makedirs(API_DIR, exist_ok=True)

    # 01 图标母版
    wf = Workflow("图标母版 · Qwen-Image 2.1", "01_icon_master_qwen.json",
                  "icon_master.json")
    qwen_icon(wf, ICON_DEMO)
    _save(wf)

    # 02 图标母版（Turbo 快速版）
    wf = Workflow("图标母版 · Qwen-Image 2.1 Turbo", "02_icon_master_qwen_turbo.json",
                  "icon_master_turbo.json")
    qwen_icon(wf, ICON_DEMO, turbo=True, prefix="icons/master/icon_master_turbo")
    _save(wf)

    # 03 桌面壁纸 3120
    wf = Workflow("静态桌面壁纸 · 3120×3120", "03_wallpaper_desktop_3120.json",
                  "wallpaper_desktop.json")
    qwen_wallpaper(wf, WALL_DESKTOP_DEMO, 1536, 1536,
                   "wallpapers/desktop_3120", upscale_to=(3120, 3120))
    _save(wf)

    # 04 手机壁纸 1080×2340
    wf = Workflow("静态手机壁纸 · 1080×2340", "04_wallpaper_mobile_1080x2340.json",
                  "wallpaper_mobile.json")
    qwen_wallpaper(wf, WALL_MOBILE_DEMO, 1088, 2336,
                   "wallpapers/mobile_1080x2340", upscale_to=(1080, 2340),
                   use_upscaler=False)
    _save(wf)

    # 05 动态壁纸 5B（推荐，显存友好）
    wf = Workflow("动态壁纸 · Wan2.2 5B TI2V（推荐）", "05_live_wallpaper_wan22_5b.json",
                  "live_wallpaper_5b.json")
    wan_5b_ti2v(wf, MOTION_DEMO)
    _save(wf)

    # 06 动态壁纸 14B I2V（可选，质量更高）
    wf = Workflow("动态壁纸 · Wan2.2 14B I2V（可选）", "06_live_wallpaper_wan22_i2v.json",
                  "live_wallpaper_i2v.json")
    wan_i2v(wf, MOTION_DEMO)
    _save(wf)

    # 07 动态壁纸 14B 首尾帧（可选，原生循环）
    wf = Workflow("动态壁纸 · Wan2.2 14B 首尾帧循环（可选）", "07_live_wallpaper_wan22_flf2v.json",
                  "live_wallpaper_flf2v.json")
    wan_flf2v(wf, MOTION_DEMO)
    _save(wf)

    # 08 FLUX.3 Klein 备选
    wf = Workflow("备选写实 · FLUX.3 Klein", "08_flux3_klein_t2i.json", "flux3_t2i.json")
    flux3_t2i(wf, "东方美学静物：青玉香炉与一枝白梅，宣纸背景，柔和侧光，极简高级感，超精细。")
    _save(wf)

    print("工作流已生成 ->", WF_DIR)


def _save(wf):
    ui = wf.ui_json()
    with open(os.path.join(WF_DIR, wf.filename), "w", encoding="utf-8") as f:
        json.dump(ui, f, ensure_ascii=False, indent=2)
    if wf.api_filename:
        with open(os.path.join(API_DIR, wf.api_filename), "w", encoding="utf-8") as f:
            json.dump(wf.api_json(), f, ensure_ascii=False, indent=2)
    print("  -", wf.filename)


if __name__ == "__main__":
    main()
