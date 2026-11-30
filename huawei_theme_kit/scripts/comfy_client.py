#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""极简 ComfyUI HTTP 客户端：提交 API 格式工作流、等待完成、取回输出路径。"""
import json
import os
import time
import urllib.error
import urllib.request

COMFY = os.environ.get("COMFY_URL", "http://127.0.0.1:8800").rstrip("/")
OUTPUT_DIR = os.environ.get("COMFY_OUTPUT", "/root/ComfyUI/output")


def _req(path, data=None, method=None):
    url = COMFY + path
    body = None
    headers = {}
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


def submit(prompt, client_id="huawei-theme-kit"):
    r = _req("/prompt", {"prompt": prompt, "client_id": client_id})
    if "prompt_id" not in r:
        raise RuntimeError(f"提交失败: {r}")
    return r["prompt_id"]


def wait(prompt_id, timeout=3600, interval=2.0, verbose=True):
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        h = _req(f"/history/{prompt_id}")
        if prompt_id in h:
            item = h[prompt_id]
            status = item.get("status", {})
            if status.get("completed") or status.get("status_str") in ("success", "error"):
                if status.get("status_str") == "error":
                    msgs = status.get("messages", [])
                    raise RuntimeError(f"执行失败: {json.dumps(msgs, ensure_ascii=False)[:2000]}")
                return item
        if verbose:
            # 顺手打印队列/进度，便于长任务观察
            try:
                q = _req("/queue")
                running = len(q.get("queue_running", []))
                pending = len(q.get("queue_pending", []))
                tag = f"running={running} pending={pending}"
            except Exception:
                tag = ""
            if tag != last:
                print(f"  [{int(time.time()-t0):4d}s] {tag}", flush=True)
                last = tag
        time.sleep(interval)
    raise TimeoutError(f"等待超时: {prompt_id}")


def outputs(item):
    """返回 [(abs_path, kind)]，kind 为 image/video/other。"""
    out = []
    for node_id, node_out in (item.get("outputs") or {}).items():
        for key, vals in node_out.items():
            if not isinstance(vals, list):
                continue
            for v in vals:
                if not isinstance(v, dict) or "filename" not in v:
                    continue
                sub = v.get("subfolder") or ""
                p = os.path.join(OUTPUT_DIR, sub, v["filename"])
                ext = os.path.splitext(v["filename"])[1].lower()
                kind = "video" if ext in (".mp4", ".webm", ".mov", ".mkv") else "image"
                out.append((p, kind))
    return out


def run_file(api_json_path, timeout=3600):
    with open(api_json_path, encoding="utf-8") as f:
        prompt = json.load(f)
    pid = submit(prompt)
    print(f"  提交 {os.path.basename(api_json_path)} -> {pid}")
    item = wait(pid, timeout=timeout)
    return item, outputs(item)
