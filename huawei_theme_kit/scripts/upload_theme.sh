#!/usr/bin/env bash
# 生成新主题后一键上传到 GitHub
# 用法: GITHUB_TOKEN=<token> bash scripts/upload_theme.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -z "${GITHUB_TOKEN:-}" ]; then
  echo "错误：请设置 GITHUB_TOKEN 环境变量"
  echo "用法: GITHUB_TOKEN=<token> bash scripts/upload_theme.sh"
  exit 1
fi

MSG=${1:-"主题素材更新 $(date '+%Y-%m-%d %H:%M')"}
bash scripts/push_to_github.sh "$MSG"
