# -*- coding: utf-8 -*-
"""解析小云雀 thread，导出完整分镜 JSON 与 Markdown，并尝试拉取参考图。"""
import json
import os
import re
import sys

sys.path.insert(0, r"c:\Users\huyoc\.agents\skills\xyq-skill\scripts")
from xyq_common import api_post, parse_response, GET_THREAD_PATH, XYQ_BASE, ACCESS_KEY
import urllib.request
import urllib.error

THREAD_ID = "skill_be7a4320-1031-44c3-a766-891d6c959f6f"
RUN_ID = "skill_05dfd073-bd7f-443b-a7e5-6c889d384c9e"
OUT_DIR = r"g:\AICoding\网页设计Test\xyq_output\keju_imperial_exam"
ROOT = r"g:\AICoding\网页设计Test"


def parse_json(s):
    if isinstance(s, dict):
        return s
    if not isinstance(s, str):
        return None
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        return None


def extract_storyboard(run):
    sb = None
    texts = []
    for entry in run.get("entry_list") or []:
        for key in ("message", "artifact"):
            obj = entry.get(key)
            if not obj:
                continue
            for block in obj.get("content") or []:
                sub = block.get("sub_type") or ""
                data = block.get("data", "")
                if sub == "text" and isinstance(data, str):
                    texts.append(data)
                if sub == "biz/x_data_sandbox_file":
                    outer = parse_json(data)
                    if outer and outer.get("content"):
                        inner = parse_json(outer["content"])
                        if inner and inner.get("shot_list"):
                            sb = inner
    return sb, texts


def try_download_asset(pippit_asset_id, out_path):
    """尝试常见资产下载接口（若平台未暴露则可能失败）。"""
    candidates = [
        f"/api/biz/v1/skill/get_asset?pippit_asset_id={pippit_asset_id}",
        f"/api/biz/v1/skill/download_file?pippit_asset_id={pippit_asset_id}",
        f"/api/biz/v1/asset/download?asset_id={pippit_asset_id}",
    ]
    headers = {"Authorization": f"Bearer {ACCESS_KEY}"}
    for path in candidates:
        url = f"{XYQ_BASE.rstrip('/')}{path}"
        try:
            req = urllib.request.Request(url, method="GET", headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                ct = resp.headers.get("Content-Type", "")
                body = resp.read()
                if "json" in ct:
                    j = json.loads(body.decode("utf-8"))
                    if j.get("data", {}).get("url"):
                        return j["data"]["url"]
                elif len(body) > 1000:
                    with open(out_path, "wb") as f:
                        f.write(body)
                    return out_path
        except Exception:
            continue
    return None


def shot_camera_hint(desc):
    hints = []
    for kw in ("航拍", "推轨", "俯拍", "横摇", "跟拍", "上摇", "仰拍", "特写", "全景", "旋转"):
        if kw in desc:
            hints.append(kw)
    return "、".join(hints[:4]) or "—"


def build_markdown(sb, texts):
    setting = sb.get("setting") or {}
    ratio = setting.get("ratio", "16:9")
    shots = sb.get("shot_list") or []
    total_ms = sum(s.get("shot_duration_ms", 0) for s in shots)
    total_s = round(total_ms / 1000)

    lines = [
        "# 科举殿试科普视频 · 完整分镜表",
        "",
        f"- **比例**：{ratio} 横屏",
        f"- **风格**：{sb.get('visual_style', '写实纪录片')[:80]}…",
        f"- **总时长**：约 {total_s} 秒（{total_s // 60} 分 {total_s % 60} 秒）",
        f"- **分镜数**：{len(shots)} 镜",
        f"- **故事线**：{sb.get('storyline', '')}",
        "",
        "## 分镜明细",
        "",
        "| 镜号 | 时长 | 运镜 | 旁白（节选） |",
        "|------|------|------|--------------|",
    ]
    for s in shots:
        sid = s.get("shot_id", "")
        dur = round((s.get("shot_duration_ms") or 0) / 1000)
        cam = shot_camera_hint(s.get("description", ""))
        vo = (s.get("voiceover") or "").replace("|", "｜")[:60]
        if len(s.get("voiceover") or "") > 60:
            vo += "…"
        lines.append(f"| {sid} | {dur}s | {cam} | {vo} |")

    lines.extend(["", "## 各镜详情", ""])
    for s in shots:
        sid = s.get("shot_id", "")
        dur = round((s.get("shot_duration_ms") or 0) / 1000)
        lines.append(f"### {sid}（{dur}秒）")
        lines.append("")
        lines.append(f"**旁白**：{s.get('voiceover', '')}")
        lines.append("")
        desc = s.get("description", "")
        # 简化描述：去掉过长 prompt
        if len(desc) > 400:
            desc = desc[:400] + "…"
        lines.append(f"**画面**：{desc}")
        lines.append("")

    # 参考素材
    lines.extend(["## 参考素材清单", ""])
    lines.append("### 角色")
    for r in sb.get("role_list") or []:
        if r.get("image_path"):
            lines.append(f"- **{r.get('role_id')} {r.get('role_name')}**：`{r.get('image_path')}`")
            if r.get("visual_attributes"):
                lines.append(f"  - {r.get('visual_attributes')[:120]}…")
    lines.append("")
    lines.append("### 场景")
    for loc in sb.get("location_list") or []:
        lines.append(f"- **{loc.get('location_id')} {loc.get('location_name')}**：`{loc.get('image_path')}`")
    lines.append("")
    lines.append("### 道具")
    for p in sb.get("product_list") or []:
        lines.append(f"- **{p.get('product_id')} {p.get('product_name')}**：`{p.get('image_path')}`")
    lines.append("")
    if sb.get("bgm"):
        lines.append(f"### BGM\n\n{sb['bgm'].get('prompt', '')}")
        lines.append("")

    # 助手说明文字
    for t in texts:
        if "分镜" in t or "参考" in t or "素材" in t:
            lines.extend(["## 平台说明", "", t, ""])

    lines.extend([
        "## 小云雀任务页",
        "",
        f"https://xyq.jianying.com/home?tab_name=integrated-agent&thread_id={THREAD_ID}&agent_name=pippit_nest_agent",
        "",
        "> 参考图存储在平台沙箱内，API 未返回可下载 URL；请在任务页查看预览，或确认分镜后继续生成。",
    ])
    return "\n".join(lines)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    resp = api_post(GET_THREAD_PATH, {"thread_id": THREAD_ID, "run_id": RUN_ID, "after_seq": 0})
    data = parse_response(resp)
    run = data.get("thread", {}).get("run_list", [{}])[0]

    sb, texts = extract_storyboard(run)
    if not sb:
        print("未找到分镜 JSON", file=sys.stderr)
        sys.exit(1)

    full_json_path = os.path.join(ROOT, "xyq_output", "keju_storyboard_full.json")
    with open(full_json_path, "w", encoding="utf-8") as f:
        json.dump(sb, f, ensure_ascii=False, indent=2)

    md_path = os.path.join(ROOT, "xyq_storyboard.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(build_markdown(sb, texts))

    # 素材路径索引
    assets = []
    for group, key in [("role_list", "role_name"), ("location_list", "location_name"), ("product_list", "product_name")]:
        for item in sb.get(group) or []:
            path = item.get("image_path")
            if path:
                assets.append({
                    "id": item.get(f"{group.split('_')[0]}_id") or item.get("role_id") or item.get("location_id") or item.get("product_id"),
                    "name": item.get(key),
                    "path": path,
                    "local": os.path.join(OUT_DIR, os.path.basename(path)),
                })

    manifest = {
        "thread_id": THREAD_ID,
        "run_id": RUN_ID,
        "run_state": run.get("state"),
        "storyboard_json": full_json_path,
        "storyboard_md": md_path,
        "assets": assets,
        "note": "API 消息中无参考图 HTTP URL；图片仅在平台沙箱，需任务页查看或后续成片阶段再下载。",
    }
    manifest_path = os.path.join(ROOT, "xyq_output", "keju_assets_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(json.dumps({
        "shots": len(sb.get("shot_list") or []),
        "assets": len(assets),
        "storyboard_json": full_json_path,
        "storyboard_md": md_path,
        "manifest": manifest_path,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
