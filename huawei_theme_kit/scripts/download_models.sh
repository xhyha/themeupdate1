#!/usr/bin/env bash
# 下载华为主题 ComfyUI 所需模型
#
#   bash scripts/download_models.sh              # 下载必装（约 35GB）
#   DOWNLOAD_OPTIONAL=1 bash scripts/download_models.sh   # 额外下载 FLUX.3 / Wan 14B（约 +49GB）
#
# 默认使用 ModelScope（国内速度更稳），失败时回退 hf-mirror。
set -u
M=${COMFY_MODELS:-/root/ComfyUI/models}
ARIA="aria2c -x 16 -s 16 -k 1M --file-allocation=none --console-log-level=warn \
--summary-interval=30 --retry-wait=5 --max-tries=0 --timeout=60 --connect-timeout=20"
MS=https://modelscope.cn/models
HF=https://hf-mirror.com

dl () { # $1=url  $2=dest_dir  [$3=fallback_url]
  local url="$1" dir="$2" fb="${3:-}" name rc
  name=$(basename "${url%%\?*}")
  mkdir -p "$dir"
  # 只有「文件存在且没有 .aria2 控制文件」才算下载完成；
  # 中断留下的部分文件（可能是稀疏文件）必须续传而不是跳过
  if [ -s "$dir/$name" ] && [ ! -f "$dir/$name.aria2" ]; then echo "[skip] $name"; return 0; fi
  echo "[get ] $name"
  $ARIA -d "$dir" -o "$name" "$url"
  rc=$?
  if [ $rc -ne 0 ] && [ -n "$fb" ]; then
    echo "[retry fallback] $name"
    $ARIA -d "$dir" -o "$name" "$fb"
    rc=$?
  fi
  if [ $rc -ne 0 ]; then echo "[FAIL] $name (rc=$rc)"; return $rc; fi
  echo "[done] $name"
}

Q_MS=$MS/Comfy-Org/Qwen-Image-2.1/resolve/master
Q_HF=$HF/Comfy-Org/Qwen-Image-2.1/resolve/main
W_MS=$MS/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/master
W_HF=$HF/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main

echo "===== 1/4 Qwen-Image 2.1（图标 / 静态壁纸） ====="
dl "$Q_MS/diffusion_models/qwen_image_2.1_int8_convrot.safetensors" \
   "$M/diffusion_models" "$Q_HF/diffusion_models/qwen_image_2.1_int8_convrot.safetensors"
dl "$Q_MS/text_encoders/qwen3vl_8b_int8_convrot.safetensors" \
   "$M/text_encoders" "$Q_HF/text_encoders/qwen3vl_8b_int8_convrot.safetensors"
dl "$Q_MS/vae/qwen_image_2.1_vae_bf16.safetensors" \
   "$M/vae" "$Q_HF/vae/qwen_image_2.1_vae_bf16.safetensors"

echo "===== 2/4 Wan2.2 5B TI2V（动态壁纸，性价比首选） ====="
dl "$W_MS/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors" \
   "$M/diffusion_models" "$W_HF/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors"
dl "$W_MS/split_files/vae/wan2.2_vae.safetensors" \
   "$M/vae" "$W_HF/split_files/vae/wan2.2_vae.safetensors"
dl "$W_MS/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors" \
   "$M/text_encoders" "$W_HF/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"

echo "===== 3/4 超分模型 ====="
dl "$HF/lokCX/4x-Ultrasharp/resolve/main/4x-UltraSharp.pth" "$M/upscale_models"

if [ "${DOWNLOAD_OPTIONAL:-0}" = "1" ]; then
  echo "===== 4/4 可选：Qwen Turbo + Wan2.2 14B I2V + FLUX.3 Klein ====="
  dl "$Q_MS/diffusion_models/qwen_image_2.1_turbo_int8_convrot.safetensors" \
     "$M/diffusion_models" "$Q_HF/diffusion_models/qwen_image_2.1_turbo_int8_convrot.safetensors"
  dl "$W_MS/split_files/diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors" \
     "$M/diffusion_models" "$W_HF/split_files/diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors"
  dl "$W_MS/split_files/diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors" \
     "$M/diffusion_models" "$W_HF/split_files/diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors"
  dl "$W_MS/split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors" \
     "$M/loras" "$W_HF/split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors"
  dl "$W_MS/split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors" \
     "$M/loras" "$W_HF/split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors"
  dl "$W_MS/split_files/vae/wan_2.1_vae.safetensors" \
     "$M/vae" "$W_HF/split_files/vae/wan_2.1_vae.safetensors"

  F_MS=$MS/ml-resources/flux-3-image-klein-comfy/resolve/master
  dl "$F_MS/diffusion_models/flux3-image-klein-base-int8-convrot.safetensors" \
     "$M/diffusion_models"
  dl "$F_MS/text_encoders/qwen3vl_4b_int8_convrot.safetensors" "$M/text_encoders"
  dl "$F_MS/vae/flux2-vae.safetensors" "$M/vae"
fi

echo "ALL DONE $(date)"
