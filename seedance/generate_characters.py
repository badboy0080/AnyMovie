#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用火山方舟 Seedream 5.0 生成分镜素材参考图。

API: POST /api/v3/images/generations
文档: https://www.volcengine.com/docs/82379/ (图片生成 API)

示例:
  python seedance/generate_characters.py
  python seedance/generate_characters.py --storyboard docs/时间移民-第1集-分镜图生视频提示词.md --output-dir output/time-immigrant-ep1-assets --assets all
  python seedance/generate_characters.py --assets R2,L1,P1 --dry-run
  python seedance/generate_characters.py --storyboard chunwang_chihan_storyboard.md --style "3D合家欢动画电影质感，童话光影" --assets all
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from seedance import batch_i2v
DEFAULT_STORYBOARD = ROOT / "xyq_storyboard.md"
DEFAULT_OUTPUT_DIR = ROOT / "image"

ARK_BASE = os.environ.get("ARK_BASE_URL", "https://ark.cn-beijing.volces.com")
IMAGE_API = "/api/v3/images/generations"
MODEL = "doubao-seedream-5-0-260128"
SIZE_3x4_2K = "1728x2304"  # 2K · 3:4
SIZE_16x9_2K = "2560x1440"  # 16:9，满足 Seedream 5.0 最小像素要求
SIZE_9x16_2K = "1440x2560"  # 9:16 竖屏
SIZE_4x3_2K = "2304x1728"  # 4:3 横屏

ASPECT_IMAGE_SIZES: dict[str, dict[str, str]] = {
    "9:16": {"role": SIZE_9x16_2K, "scene": SIZE_9x16_2K},
    "16:9": {"role": SIZE_3x4_2K, "scene": SIZE_16x9_2K},
    "3:4": {"role": SIZE_3x4_2K, "scene": SIZE_3x4_2K},
    "4:3": {"role": SIZE_3x4_2K, "scene": SIZE_4x3_2K},
}


def load_ark_api_key() -> None:
    if os.environ.get("ARK_API_KEY"):
        return
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
                val, _ = winreg.QueryValueEx(key, "ARK_API_KEY")
                if val:
                    os.environ["ARK_API_KEY"] = val
                    return
        except OSError:
            pass
    for env_path in (ROOT / ".env", ROOT / "seedance" / ".env"):
        if not env_path.is_file():
            continue
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("ARK_API_KEY="):
                os.environ["ARK_API_KEY"] = line.split("=", 1)[1].strip().strip('"').strip("'")
                return


def parse_characters(storyboard: Path) -> dict[str, str]:
    text = storyboard.read_text(encoding="utf-8")
    block = re.search(r"### 角色\s*\n(.*?)(?=\n### |\n## |\Z)", text, re.DOTALL)
    if not block:
        raise ValueError("未在分镜表中找到「### 角色」段落")
    chars: dict[str, str] = {}
    current = ""
    for line in block.group(1).splitlines():
        line = line.strip()
        m = re.match(r"- \*\*(R\d+)\s+[^*]+\*\*：", line)
        if m:
            current = m.group(1)
            chars[current] = ""
            continue
        if current and line.startswith("- ") and current in chars:
            desc = line.lstrip("- ").strip()
            if desc.endswith("…"):
                desc = desc[:-1]
            chars[current] = desc
    return {k: v for k, v in chars.items() if v}


def clean_asset_description(raw: str) -> str:
    raw = raw.strip()
    if re.fullmatch(r"`[^`]+`", raw):
        return ""
    return raw.strip("`").strip()


def parse_storyboard_title(storyboard: Path) -> str:
    text = storyboard.read_text(encoding="utf-8")
    m = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    return m.group(1).strip() if m else storyboard.stem


DEFAULT_STYLE = "电影级质感，主体清晰，光源明确，8K画质，纯CG数字艺术，非摄影真人照片"


def parse_storyboard_style(storyboard: Path) -> str:
    text = storyboard.read_text(encoding="utf-8")
    m = re.search(r"^- \*\*风格\*\*：(.+)$", text, re.MULTILINE)
    if not m:
        return ""
    return m.group(1).strip()


def resolve_style(*, storyboard: Path, style: str = "", style_file: str = "") -> tuple[str, str]:
    """返回最终风格和来源，便于不同故事板复用同一脚本。"""
    if style.strip():
        return style.strip(), "command"
    if style_file.strip():
        path = Path(style_file)
        return path.read_text(encoding="utf-8").strip(), f"file:{path}"
    storyboard_style = parse_storyboard_style(storyboard)
    if storyboard_style:
        return storyboard_style, "storyboard"
    return DEFAULT_STYLE, "default"


def parse_reference_assets(storyboard: Path, *, include_r1: bool = False) -> dict[str, dict[str, str]]:
    text = storyboard.read_text(encoding="utf-8")
    assets: dict[str, dict[str, str]] = {}
    current_id = ""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("##"):
            current_id = ""
            continue
        m = re.match(r"- \*\*([RLP]\d+)\s+(.+?)\*\*：([^\n]*)", line)
        if m:
            asset_id, name, description = m.groups()
            current_id = ""
            if asset_id == "R1" and not include_r1:
                continue
            kind = {"R": "role", "L": "location", "P": "product"}[asset_id[0]]
            assets[asset_id] = {
                "asset_id": asset_id,
                "kind": kind,
                "name": name.strip(),
                "description": clean_asset_description(description),
            }
            current_id = asset_id
            continue
        if current_id and raw_line.startswith("  - "):
            desc = line.lstrip("- ").strip()
            if desc.endswith("…"):
                desc = desc[:-1]
            if desc:
                old = assets[current_id]["description"]
                assets[current_id]["description"] = f"{old}。{desc}" if old else desc
    return assets


def parse_asset_ids(raw: str, assets: dict[str, dict[str, str]]) -> list[str]:
    raw = raw.strip()
    if raw.lower() == "all":
        order = {"R": 0, "L": 1, "P": 2}
        return sorted(assets, key=lambda item: (order[item[0]], int(item[1:])))

    wanted: list[str] = []
    seen = set()
    for item in raw.split(","):
        item = item.strip().upper()
        if not item:
            continue
        if item in {"ROLES", "ROLE", "R"}:
            ids = [k for k in assets if k.startswith("R")]
        elif item in {"LOCATIONS", "LOCATION", "SCENES", "SCENE", "L"}:
            ids = [k for k in assets if k.startswith("L")]
        elif item in {"PRODUCTS", "PRODUCT", "PROPS", "PROP", "P"}:
            ids = [k for k in assets if k.startswith("P")]
        else:
            ids = [item]
        for asset_id in ids:
            if asset_id not in seen:
                seen.add(asset_id)
                wanted.append(asset_id)
    return wanted


def build_prompt(asset: dict[str, str], *, storyboard_title: str, storyboard_style: str) -> str:
    description = (asset.get("description") or "").strip()
    if description:
        return description
    return f"{asset.get('name', '素材')}，白色背景。"


def default_size_for(asset: dict[str, str], requested_size: str, aspect_ratio: str = "16:9") -> str:
    if requested_size:
        return requested_size
    sizes = ASPECT_IMAGE_SIZES.get(aspect_ratio, ASPECT_IMAGE_SIZES["16:9"])
    kind = "role" if asset.get("kind") == "role" else "scene"
    return sizes[kind]


def generate_image(prompt: str, *, size: str, output_format: str) -> dict:
    api_key = os.environ.get("ARK_API_KEY", "")
    if not api_key:
        print("错误：请设置 ARK_API_KEY", file=sys.stderr)
        sys.exit(1)

    body = {
        "model": MODEL,
        "prompt": prompt,
        "size": size,
        "output_format": output_format,
        "watermark": False,
        "response_format": "url",
    }
    url = f"{ARK_BASE.rstrip('/')}{IMAGE_API}"
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with batch_i2v.urlopen_with_retry(req, timeout=180, label="生图") as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {err}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"生图网络错误: {e.reason}。请检查网络后重试。") from e


def download_url(image_url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(image_url, headers={"User-Agent": "seedream-characters/1.0"})
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    with urllib.request.urlopen(req, timeout=120) as resp:
        tmp.write_bytes(resp.read())
    tmp.replace(dest)


def find_existing_asset(output_dir: Path, asset_id: str, output_format: str) -> Path | None:
    matches = sorted(output_dir.glob(f"{asset_id}_*.{output_format}"))
    return matches[0] if matches else None


def main():
    load_ark_api_key()
    parser = argparse.ArgumentParser(description="Seedream 生成角色、场景、道具参考图")
    parser.add_argument("--storyboard", default=str(DEFAULT_STORYBOARD))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--assets", default="", help="素材 ID，逗号分隔；可用 all / roles / scenes / props")
    parser.add_argument("--roles", default="", help="兼容旧参数：角色 ID，逗号分隔")
    parser.add_argument("--include-r1", action="store_true", help="包含旁白 R1；默认跳过，因为它不出镜")
    parser.add_argument("--size", default="", help="尺寸；默认角色 1728x2304，场景/道具 2560x1440")
    parser.add_argument("--format", default="png", choices=["png", "jpeg"])
    parser.add_argument("--style", default="", help="临时覆盖风格；优先级最高")
    parser.add_argument("--style-file", default="", help="从文本文件读取风格；优先级高于故事板内风格")
    parser.add_argument("--skip-existing", action="store_true", help="如果输出目录已有同 ID 图片，则跳过 API 调用并写入清单")
    parser.add_argument("--dry-run", action="store_true", help="只预览将要生成的素材和提示词，不调用 API")
    args = parser.parse_args()

    storyboard = Path(args.storyboard)
    assets = parse_reference_assets(storyboard, include_r1=args.include_r1)
    storyboard_title = parse_storyboard_title(storyboard)
    storyboard_style, style_source = resolve_style(storyboard=storyboard, style=args.style, style_file=args.style_file)
    output_dir = Path(args.output_dir)
    requested = args.assets or args.roles or "R2,R3"
    wanted = parse_asset_ids(requested, assets)
    manifest = []
    print(f"故事板: {storyboard_title}")
    print(f"风格来源: {style_source}")
    print(f"最终风格: {storyboard_style}")

    for asset_id in wanted:
        if asset_id not in assets:
            print(f"[SKIP] 未找到 {asset_id} 的描述", file=sys.stderr)
            continue
        asset = assets[asset_id]
        prompt = build_prompt(asset, storyboard_title=storyboard_title, storyboard_style=storyboard_style)
        size = default_size_for(asset, args.size)
        print(f"\n=== {asset_id} {asset['name']} ===")
        print(f"类型: {asset['kind']} | 尺寸: {size}")
        print(f"提示词: {prompt[:120]}…")
        if args.dry_run:
            manifest.append({**asset, "path": "", "prompt": prompt, "size": size, "style": storyboard_style, "style_source": style_source})
            continue
        if args.skip_existing:
            existing = find_existing_asset(output_dir, asset_id, args.format)
            if existing:
                print(f"[SKIP] 已存在: {existing}")
                manifest.append({**asset, "path": str(existing), "url": "", "prompt": prompt, "size": size, "style": storyboard_style, "style_source": style_source})
                continue

        resp = generate_image(prompt, size=size, output_format=args.format)
        data = resp.get("data") or []
        if not data:
            raise RuntimeError(f"{asset_id} 未返回图片: {json.dumps(resp, ensure_ascii=False)[:500]}")

        item = data[0]
        image_url = item.get("url")
        if not image_url:
            raise RuntimeError(f"{asset_id} 响应无 url 字段")

        ext = args.format
        dest = output_dir / f"{asset_id}_{asset['name']}.{ext}"
        download_url(image_url, dest)
        print(f"[OK] 已保存: {dest}")

        manifest.append({**asset, "path": str(dest), "url": image_url, "prompt": prompt, "size": size, "style": storyboard_style, "style_source": style_source})

    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "assets_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    action = "预览" if args.dry_run else "完成"
    print(f"\n{action} {len(manifest)} 个素材 | 清单: {manifest_path}")


if __name__ == "__main__":
    main()
