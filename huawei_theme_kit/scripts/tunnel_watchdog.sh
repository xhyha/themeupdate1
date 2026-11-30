#!/usr/bin/env bash
# 隧道看门狗：每 5 分钟自检 trycloudflare 隧道；断线自动重启并更新地址文件。
# 启动: setsid bash scripts/tunnel_watchdog.sh &
# 最新地址始终写入: /root/huawei_theme_kit/output/tunnel_url.txt
URLFILE=/root/huawei_theme_kit/output/tunnel_url.txt
PORT=8900

get_url() { grep -oE "https://[a-z]+(-[a-z]+){2,4}\.trycloudflare\.com" /tmp/opencode/tunnel_wd.log 2>/dev/null | head -1; }

ensure_server() {
  curl -s -o /dev/null -m 5 "http://127.0.0.1:$PORT/" || {
    cd /root/huawei_theme_kit/output/theme_package
    setsid python3 -m http.server $PORT --bind 0.0.0.0 > /tmp/opencode/http.log 2>&1 &
    sleep 2
  }
}

restart_comfy() {
  echo "[watchdog] 重启 ComfyUI（生成耗时劣化或进程异常）$(date '+%H:%M')"
  for pid in $(pgrep -f "venv/bin/python main.py"); do kill $pid 2>/dev/null; done
  sleep 5
  for pid in $(pgrep -f "venv/bin/python main.py"); do kill -9 $pid 2>/dev/null; done
  sleep 2
  cd /root/ComfyUI
  setsid /root/venv/bin/python main.py --listen --enable-cors-header --port 8800 \
    --use-sage-attention > /tmp/opencode/comfyui_wd.log 2>&1 &
  sleep 3
  for i in $(seq 1 40); do
    code=$(curl -s -o /dev/null -m 3 -w "%{http_code}" http://127.0.0.1:8800/system_stats 2>/dev/null)
    [ "$code" = "200" ] && break
    sleep 3
  done
}

while true; do
  ensure_server
  # 生成健康检查：若 ComfyUI 每秒日志狂刷 sage 回退错误（病态劣化），自动重启
  if [ -f /tmp/opencode/comfyui.log ]; then
    ADD=$(wc -c < /tmp/opencode/comfyui.log 2>/dev/null)
    sleep 6
    NOW=$(wc -c < /tmp/opencode/comfyui.log 2>/dev/null)
    GROW=$((NOW - ADD))
    ERRN=$(grep -c "must be on CUDA" /tmp/opencode/comfyui.log 2>/dev/null)
    if [ "$GROW" -gt 200000 ] && [ "$ERRN" -gt 100 ]; then
      restart_comfy
    fi
  fi
  if ! pgrep -x cloudflared > /dev/null; then
    setsid cloudflared tunnel --url "http://127.0.0.1:$PORT" \
      --no-autoupdate --protocol http2 > /tmp/opencode/tunnel_wd.log 2>&1 &
    sleep 16
  fi
  URL=$(get_url)
  if [ -n "$URL" ]; then
    CODE=$(curl -s -o /dev/null -m 25 -w "%{http_code}" --range 0-200 \
      "$URL/preview_light.html" 2>/dev/null)
    if [ "$CODE" = "200" ]; then
      echo "$URL" > "$URLFILE"
    else
      # 隧道注册了但链路坏掉：换一条
      for pid in $(pgrep -x cloudflared); do kill $pid; done
      sleep 3
      setsid cloudflared tunnel --url "http://127.0.0.1:$PORT" \
        --no-autoupdate --protocol http2 > /tmp/opencode/tunnel_wd.log 2>&1 &
      sleep 16
      NEW=$(get_url); [ -n "$NEW" ] && echo "$NEW" > "$URLFILE"
    fi
  else
    # 没拿到 URL：重启隧道
    for pid in $(pgrep -x cloudflared); do kill $pid; done
    sleep 3
    setsid cloudflared tunnel --url "http://127.0.0.1:$PORT" \
      --no-autoupdate --protocol http2 > /tmp/opencode/tunnel_wd.log 2>&1 &
    sleep 16
    NEW=$(get_url); [ -n "$NEW" ] && echo "$NEW" > "$URLFILE"
  fi
  sleep 300
done
