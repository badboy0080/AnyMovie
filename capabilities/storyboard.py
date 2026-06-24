from __future__ import annotations

import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from backend.paths import ROOT, STORYBOARD_SYSTEM_PROMPT, TEMPLATE_STORYBOARD
from capabilities.base import ProjectContext, VerifyResult
from capabilities.storyboard_constraints import validate_project_constraints
from capabilities.storyboard_timed_format import validate_timed_visual
from seedance import batch_i2v
from seedance import cinematic
from seedance import generate_characters


def load_ark_key() -> str:
    generate_characters.load_ark_api_key()
    return os.environ.get("ARK_API_KEY", "")


def load_storyboard_system_prompt() -> str:
    if not STORYBOARD_SYSTEM_PROMPT.is_file():
        raise RuntimeError(f"未找到故事版 systemPrompt 配置：{STORYBOARD_SYSTEM_PROMPT}")
    return STORYBOARD_SYSTEM_PROMPT.read_text(encoding="utf-8").strip()


def storyboard_max_product_assets() -> int:
    prompt = load_storyboard_system_prompt()
    match = re.search(r"max_product_assets\s*:\s*(\d+)", prompt)
    if not match:
        raise RuntimeError("storyboard_system_prompt.md 缺少配置项：max_product_assets")
    return int(match.group(1))


def parse_reference_assets_from_text(content: str) -> dict[str, dict[str, str]]:
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8", delete=False) as temp:
        temp.write(content)
        temp_path = Path(temp.name)
    try:
        return generate_characters.parse_reference_assets(temp_path)
    finally:
        temp_path.unlink(missing_ok=True)


def parse_shots_from_text(content: str) -> list[dict[str, Any]]:
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8", delete=False) as temp:
        temp.write(content)
        temp_path = Path(temp.name)
    try:
        shots = batch_i2v.parse_storyboard_md(temp_path)
        return [
            {
                "shot_id": shot.shot_id,
                "ref_ids": shot.ref_ids,
                "voice_ids": shot.voice_ids,
            }
            for shot in shots
        ]
    finally:
        temp_path.unlink(missing_ok=True)


def visual_has_spoken_line(visual_text: str) -> bool:
    if "对白提示" in visual_text and re.search(r"说[：:]", visual_text):
        return True
    if re.search(r"说[：:]", visual_text):
        return True
    if re.search(r"<role>[^<]+</role>\s*说", visual_text):
        return True
    return False


def validate_generated_storyboard(content: str, project_data: dict[str, Any] | None = None) -> list[str]:
    issues: list[str] = []
    required_sections = {
        "## 分镜明细": "缺少“## 分镜明细”",
        "## 各镜详情": "缺少“## 各镜详情”",
        "## 参考素材清单": "缺少“## 参考素材清单”",
        "### 角色": "参考素材清单缺少“### 角色”",
        "### 场景": "参考素材清单缺少“### 场景”",
        "### 道具": "参考素材清单缺少“### 道具”",
        "### BGM": "缺少“### BGM”",
    }
    for marker, message in required_sections.items():
        if marker not in content:
            issues.append(message)

    assets = parse_reference_assets_from_text(content)
    groups = {"role": [], "location": [], "product": []}
    for asset in assets.values():
        groups.setdefault(asset.get("kind", ""), []).append(asset)

    if not groups["role"]:
        issues.append("参考素材清单里没有可解析的角色 R 编号")
    if not groups["location"]:
        issues.append("参考素材清单里没有可解析的场景 L 编号")
    if not groups["product"]:
        issues.append("参考素材清单里没有可解析的道具 P 编号")
    max_products = storyboard_max_product_assets()
    if len(groups["product"]) > max_products:
        issues.append(f"参考素材清单里的道具超过 {max_products} 个")

    for label, items in (("角色", groups["role"]), ("场景", groups["location"]), ("道具", groups["product"])):
        missing = [item["asset_id"] for item in items if not item.get("description", "").strip()]
        if missing:
            issues.append(f"{label} {', '.join(missing)} 缺少可直接生图的描述词")

    asset_ids = set(assets)
    shots = parse_shots_from_text(content)
    missing_refs = sorted(
        {
            ref_id
            for shot in shots
            for ref_id in shot.get("ref_ids", [])
            if ref_id != "R1" and ref_id not in asset_ids
        },
        key=lambda item: (item[0], int(item[1:]) if item[1:].isdigit() else 9999),
    )
    if missing_refs:
        issues.append(f"分镜画面引用了参考素材清单中不存在的编号：{', '.join(missing_refs)}")

    shot_blocks = re.finditer(r"###\s+(S\d+).*?（(\d+)秒）.*?(?=\n###\s+S\d+|\n##\s+参考素材清单|\Z)", content, re.DOTALL)
    for match in shot_blocks:
        shot_id = match.group(1)
        duration_sec = int(match.group(2))
        block = match.group(0)
        narration = re.search(r"\*\*旁白\*\*：(.+?)(?=\n\n|\n\*\*画面\*\*：|\Z)", block, re.DOTALL)
        visual = re.search(r"\*\*画面\*\*：(.+?)(?=\n\n|\n###|\Z)", block, re.DOTALL)
        if visual:
            visual_text = visual.group(1).strip()
            issues.extend(validate_timed_visual(visual_text, expected_duration=duration_sec, shot_id=shot_id))
        if narration and narration.group(1).strip() and visual:
            visual_text = visual.group(1)
            if not visual_has_spoken_line(visual_text):
                issues.append(f"{shot_id} 的画面描述缺少「对白提示」或 <role>…说：'…'")

    if project_data:
        issues.extend(validate_project_constraints(content, project_data))

    return issues


def should_repair_storyboard_tail(issues: list[str]) -> bool:
    markers = ("参考素材清单", "### BGM", "不存在的编号")
    return any(any(marker in issue for marker in markers) for issue in issues)


def referenced_asset_ids(content: str) -> dict[str, list[str]]:
    patterns = {
        "role": r"<role>(R\d+)</role>",
        "location": r"<location>(L\d+)</location>",
        "product": r"<product>(P\d+)</product>",
    }
    result: dict[str, list[str]] = {}
    for kind, pattern in patterns.items():
        seen = []
        for asset_id in re.findall(pattern, content):
            if asset_id == "R1" or asset_id in seen:
                continue
            seen.append(asset_id)
        result[kind] = seen
    return result


def repair_storyboard_tail_with_ark(content: str, title: str, model: str, api_key: str) -> str:
    refs = referenced_asset_ids(content)
    required = {
        "角色": refs.get("role", []),
        "场景": refs.get("location", []),
        "道具": refs.get("product", []),
    }
    body = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是故事版格式修复助手。只补齐 Markdown 文末缺失的素材清单和 BGM，"
                    "不要改写已有分镜，不要解释，不要写代码块。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"标题：{title}\n\n"
                    f"已有故事版草稿：\n{content[-14000:]}\n\n"
                    "请只输出下面这些章节，并严格使用这个顺序：\n"
                    "## 参考素材清单\n### 角色\n### 场景\n### 道具\n### BGM\n## 使用说明\n\n"
                    f"必须覆盖这些已在分镜画面里引用的编号：{json.dumps(required, ensure_ascii=False)}。\n"
                    "条目格式必须是：\n"
                    "- **R2 角色名**：`assets/project/R2.jpg`\n  - 可直接生图的完整描述词。\n"
                    "- **L1 场景名**：`assets/project/L1.jpg`\n  - 可直接生图的完整描述词。\n"
                    "- **P1 道具名**：`assets/project/P1.jpg`\n  - 可直接生图的完整描述词。\n"
                    "R1 是旁白员，不要放入角色资产。"
                ),
            },
        ],
        "temperature": 0.25,
    }
    req = urllib.request.Request(
        "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with batch_i2v.urlopen_with_retry(req, timeout=180, label="故事版补全") as resp:
        data = json.loads(resp.read().decode("utf-8"))
    tail = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
    if not tail:
        return content
    cleaned = re.sub(r"\n##\s+参考素材清单[\s\S]*$", "", content).rstrip()
    return f"{cleaned}\n\n{tail}\n"


def describe_cinematic_options(options: dict[str, Any], *, rag_summary: str = "") -> str:
    presets = cinematic.load_presets(ROOT)
    normalized = cinematic.normalize_options(options)
    language = cinematic.find_by_id(presets["director_languages"], normalized["director_language_id"])
    lines = [
        "电影语言设置：",
        f"- 导演语言卡：{language.get('name', '温情生活')}，{language.get('prompt', '')}",
        "分镜生成时必须遵守：每镜只允许一个主运镜；每镜只安排一个主要动作或一个主要情绪变化；"
        "具体运镜/景别/速度/角度/情绪由导演 Agent 在故事版生成后自动规划写入 project.json。",
    ]
    if rag_summary.strip():
        lines.append(f"- 导演知识库摘要：{rag_summary.strip()}")
    return "\n".join(lines)


def _call_ark_storyboard(
    *,
    system: str,
    user: str,
    model: str,
    api_key: str,
) -> str:
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.45,
    }
    req = urllib.request.Request(
        "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    try:
        with batch_i2v.urlopen_with_retry(req, timeout=240, label="故事版") as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"故事版生成失败 HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"故事版生成网络错误: {exc.reason}。请检查网络后重试。") from exc
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
    if not content:
        raise RuntimeError(f"故事版生成未返回内容: {json.dumps(data, ensure_ascii=False)[:500]}")
    return content


def generate_storyboard_with_ark(
    script: str,
    title: str,
    *,
    cinematic_options: dict[str, Any] | None = None,
    project_constraints: str = "",
    project_data: dict[str, Any] | None = None,
    draft_path: Path | None = None,
    loop_memory_path: Path | None = None,
) -> str:
    """生成故事版；内部使用 LoopEngine 做 VERIFY + ITERATE。"""
    from loop.engine import LoopEngine

    api_key = load_ark_key()
    if not api_key:
        raise RuntimeError("未找到 ARK_API_KEY")
    model = os.environ.get("ARK_LLM_MODEL", "doubao-seed-1-6-250615")
    template = TEMPLATE_STORYBOARD.read_text(encoding="utf-8") if TEMPLATE_STORYBOARD.is_file() else ""
    system = load_storyboard_system_prompt()
    constraint_block = f"{project_constraints}\n\n" if project_constraints.strip() else ""
    rag_summary = ""
    try:
        from loop.knowledge.retriever import DirectorKnowledgeRetriever

        retriever = DirectorKnowledgeRetriever()
        plot_keywords = [word for word in ("危机", "追逐", "英雄", "紧张", "爆发", "抒情") if word in script]
        hits = retriever.retrieve(script[:2000], plot_keywords=plot_keywords, top_k=5)
        rag_summary = "；".join(str(hit.get("title", "")) for hit in hits if hit.get("title"))
    except Exception:
        rag_summary = ""
    base_user = (
        f"标题：{title}\n\n"
        f"{constraint_block}"
        f"参考模板 xyq_storyboard.md：\n{template[:16000]}\n\n"
        f"{describe_cinematic_options(cinematic_options or {}, rag_summary=rag_summary)}\n\n"
        "请按 systemPrompt 和参考模板结构生成新故事版。\n\n"
        f"新剧本：\n{script}"
    )
    max_attempts = int(os.environ.get("ARK_STORYBOARD_ATTEMPTS", "3"))
    last_issues: list[str] = []

    def execute_once(retry_hint: str | None) -> str:
        user = base_user
        if retry_hint:
            user += f"\n\n{retry_hint}"
        content = _call_ark_storyboard(system=system, user=user, model=model, api_key=api_key)
        issues = validate_generated_storyboard(content, project_data)
        if should_repair_storyboard_tail(issues):
            repaired = repair_storyboard_tail_with_ark(content, title, model, api_key)
            repaired_issues = validate_generated_storyboard(repaired, project_data)
            if not repaired_issues:
                return repaired
            return repaired
        return content

    def verify_output(content: str) -> VerifyResult:
        issues = validate_generated_storyboard(content, project_data)
        if not issues:
            return VerifyResult.ok()
        return VerifyResult.fail(issues)

    engine = LoopEngine(
        capability_id="storyboard.generate",
        max_iterations=max_attempts,
        memory_path=loop_memory_path,
    )
    result = engine.run_until_pass(execute_once, verify_output)
    if not result.passed:
        if draft_path and result.last_output:
            draft_path.write_text(result.last_output, encoding="utf-8")
        raise RuntimeError("故事版生成结果不符合模板要求：" + "；".join(result.last_issues))
    return result.output


def verify_storyboard_content(content: str, project_data: dict[str, Any] | None = None) -> VerifyResult:
    issues = validate_generated_storyboard(content, project_data)
    if not issues:
        return VerifyResult.ok()
    return VerifyResult.fail(issues)


def looks_like_storyboard(content: str) -> bool:
    """判断视频理解输出是否已是标准故事版结构。"""
    required = ("## 分镜明细", "## 各镜详情", "## 参考素材清单", "### 角色", "### 场景", "### 道具", "### BGM")
    return all(marker in content for marker in required)


class StoryboardFromVideoAnalysisCapability:
    """将视频理解结果采纳为故事版；格式不对或校验失败时回退文本 LLM 生成。"""

    id = "storyboard.from_video_analysis"

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> str:
        from backend.project_store import loop_runs_dir, read_project
        from capabilities.storyboard_constraints import describe_project_constraints
        from seedance import video_sources

        data = read_project(ctx.project_path)
        analysis = kwargs.get("analysis") or ""
        if not analysis.strip():
            analysis_path = ctx.project_path / "source" / "analysis.md"
            if analysis_path.is_file():
                analysis = analysis_path.read_text(encoding="utf-8")

        platform = data.get("source_platform") or video_sources.PLATFORM_UNKNOWN
        source_url = data.get("source_video_url") or ""
        memory = loop_runs_dir(ctx.project_path) / f"{kwargs.get('run_id', 'v2s-storyboard')}.md"

        if looks_like_storyboard(analysis):
            content = analysis.strip()
            verify = verify_storyboard_content(content, data)
            if verify.passed:
                (ctx.project_path / "storyboard.md").write_text(content, encoding="utf-8")
                script_path = ctx.project_path / "script.txt"
                if not script_path.is_file():
                    script_path.write_text(
                        video_sources.build_script_from_analysis(
                            analysis,
                            title=data.get("title", "未命名项目"),
                            platform=platform,
                            source_url=source_url,
                        ),
                        encoding="utf-8",
                    )
                return content

        script = video_sources.build_script_from_analysis(
            analysis,
            title=data.get("title", "未命名项目"),
            platform=platform,
            source_url=source_url,
        )
        (ctx.project_path / "script.txt").write_text(script, encoding="utf-8")
        content = generate_storyboard_with_ark(
            script,
            data.get("title", "未命名项目"),
            cinematic_options=data.get("cinematic_options"),
            project_constraints=describe_project_constraints(data),
            project_data=data,
            draft_path=ctx.project_path / "storyboard.md",
            loop_memory_path=memory,
        )
        (ctx.project_path / "storyboard.md").write_text(content, encoding="utf-8")
        return content

    def verify(self, ctx: ProjectContext, output: str) -> VerifyResult:
        from backend.project_store import read_project

        data = read_project(ctx.project_path)
        return verify_storyboard_content(output, data)


class StoryboardGenerateCapability:
    id = "storyboard.generate"

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> str:
        script = kwargs.get("script") or (ctx.project_path / "script.txt").read_text(encoding="utf-8")
        data = ctx.data or {}
        from capabilities.storyboard_constraints import describe_project_constraints
        from backend.project_store import loop_runs_dir

        memory = loop_runs_dir(ctx.project_path) / f"{kwargs.get('run_id', 'storyboard')}.md"
        content = generate_storyboard_with_ark(
            script,
            data.get("title", "未命名项目"),
            cinematic_options=data.get("cinematic_options"),
            project_constraints=describe_project_constraints(data),
            project_data=data,
            draft_path=ctx.project_path / "storyboard.md",
            loop_memory_path=memory,
        )
        (ctx.project_path / "storyboard.md").write_text(content, encoding="utf-8")
        return content

    def verify(self, ctx: ProjectContext, output: str) -> VerifyResult:
        data = ctx.data or {}
        return verify_storyboard_content(output, data)


class StoryboardVerifyCapability:
    id = "storyboard.verify"

    def execute(self, ctx: ProjectContext, **kwargs: Any) -> str:
        path = ctx.project_path / "storyboard.md"
        return path.read_text(encoding="utf-8")

    def verify(self, ctx: ProjectContext, output: str) -> VerifyResult:
        return verify_storyboard_content(output, ctx.data)
