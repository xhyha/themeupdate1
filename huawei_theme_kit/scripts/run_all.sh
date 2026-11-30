#!/usr/bin/env bash
# ============================================================
# 糖果甜品屋主题 · 一键全流程
#   用法: bash scripts/run_all.sh [阶段...]
#   默认执行全部阶段；可只跑指定阶段，如:
#     bash scripts/run_all.sh icons walls qa eval
# 阶段:
#   elements  6 个 3D 元素 + 抠图
#   icons     30 个图标 + 后处理
#   walls     8 主题×2 壁纸 + 后处理
#   cards     10 款百变卡片 + 后处理
#   layered   分层壁纸合成
#   video     14B 动态壁纸 + 1080×2340 后处理
#   package   双格式主题包
#   previews  交互/离线预览页
#   official  官方标准格式 hwt
#   qa        四轮 QA 检查
#   eval      内容质量评估
#   ipcheck   VLM 版权/IP 风险审核
#   autofix   评估 fail 项闭环自动重生成
# ============================================================
set -uo pipefail
cd "$(dirname "$0")/.."

PY=python3
THEME_ID=${THEME_ID:-candy_town}
VIDEO_IMG=${VIDEO_IMG:-output/deliver/wallpapers/${THEME_ID}_mobile_1080x2340_00001_.jpg}
STAGES=${@:-elements icons walls cards layered video package official previews qa eval ipcheck autofix}

run() { echo; echo "========== [ $1 ] =========="; shift; "$@"; }

for st in $STAGES; do
  case $st in
    elements)
      run elements $PY scripts/batch_elements.py ${ELEMS_ONLY:+--only "$ELEMS_ONLY"} --force
      run elements-post $PY scripts/postprocess_elements.py ;;
    icons)
      run icons $PY scripts/batch_icons.py --force
      rm -f /root/ComfyUI/output/icons/master/icon_master_*.png
      run icons-post $PY scripts/postprocess_icons.py \
        --input /root/ComfyUI/output/icons/master --output output/deliver/icons ;;
    walls)
      run walls $PY scripts/batch_wallpapers.py --all --kind both --force
      run walls-post $PY scripts/postprocess_wallpapers.py \
        --input /root/ComfyUI/output/wallpapers --output output/deliver/wallpapers ;;
    cards)
      run cards $PY scripts/batch_cards.py --force
      run cards-post $PY scripts/postprocess_cards.py ;;
    layered)
      run layered $PY scripts/build_layered_wallpapers.py ;;
    video)
      [ -f "$VIDEO_IMG" ] || { echo "缺少首帧 $VIDEO_IMG，跳过 video"; continue; }
      run video $PY scripts/batch_video.py --image "$VIDEO_IMG" \
        --theme "$THEME_ID" --seed 42 --model "${VIDEO_MODEL:-5b}"
      RAW=$(ls -t /root/ComfyUI/output/video/*_00001_.mp4 | head -1)
      run video-post $PY scripts/postprocess_video.py --input "$RAW" \
        --output output/deliver/live_wallpaper --duration 18 --no-preview
      rm -f /root/ComfyUI/output/video/*.mp4 ;;
    package)
      run package $PY scripts/build_theme_package.py
      run previews $PY scripts/build_offline_preview.py
      run previews-light $PY scripts/build_offline_preview.py --light ;;
    official)
      run official $PY scripts/build_hwt_official.py ;;
    previews)
      run previews $PY scripts/build_offline_preview.py
      run previews-light $PY scripts/build_offline_preview.py --light ;;
    qa)
      run qa $PY scripts/qa_theme.py ;;
    eval)
      run eval $PY scripts/eval_report.py ;;
    ipcheck)
      run ipcheck $PY scripts/ip_check.py ;;
    autofix)
      run autofix $PY scripts/auto_fix.py ;;
    *) echo "未知阶段: $st"; exit 1 ;;
  esac
done

echo; echo "全流程完成 ✓  交付目录: output/deliver  主题包: output/theme_package"
