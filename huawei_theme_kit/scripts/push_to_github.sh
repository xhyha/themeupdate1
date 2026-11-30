#!/usr/bin/env bash
# 推送主题到 GitHub 仓库 xhyha/themeupdate
# 用法: GITHUB_TOKEN=<your_token> bash scripts/push_to_github.sh [commit_message]
set -euo pipefail

TOKEN=${GITHUB_TOKEN:?"请设置 GITHUB_TOKEN 环境变量"}
USER="xhyha"
REPO="themeupdate"
REMOTE="https://${TOKEN}@github.com/${USER}/${REPO}.git"
MSG=${1:-"主题更新"}

cd /root/huawei_theme_kit

# 创建远程仓库（如不存在）
echo ">>> 检查/创建仓库 ${USER}/${REPO}..."
curl -s -o /dev/null -w "%{http_code}" \
  "https://api.github.com/repos/${USER}/${REPO}" \
  -H "Authorization: token ${TOKEN}" | grep -q "200" || {
  echo ">>> 仓库不存在，创建中..."
  curl -s -X POST \
    "https://api.github.com/user/repos" \
    -H "Authorization: token ${TOKEN}" \
    -H "Content-Type: application/json" \
    -d '{"name":"themeupdate","description":"AI 生成华为主题素材","private":false}' | head -5
}

# 设置 remote
git remote remove origin 2>/dev/null || true
git remote add origin "$REMOTE"

# 提交并推送
git add -A
if git diff --cached --quiet; then
  echo ">>> 无新变更"
else
  git -c user.name="xhyha" -c user.email="xhyha@users.noreply.github.com" \
    commit -m "$MSG"
fi

echo ">>> 推送到 GitHub..."
git push -u origin main --force 2>&1
echo ">>> 完成: https://github.com/${USER}/${REPO}"
