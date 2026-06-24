from __future__ import annotations

import re

TIMED_HEADER_RE = re.compile(r"^时长：(\d+)\s*秒", re.MULTILINE)
SEGMENT_HEADER_RE = re.compile(r"\[(\d+)-(\d+)\s*秒\]\s*(.+?)(?=\n|$)")
DIALOGUE_QUOTE_RE = re.compile(r"说[：:]\s*['\"]([^'\"]+)['\"]")
FAST_SPEECH_HINTS = ("快速", "急促", "连珠", "飞快", "抢白", "大声", "激动")


def _count_speech_chars(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", text))


def estimate_dialogue_seconds(text: str, *, fast: bool = False) -> float:
    chars = _count_speech_chars(text)
    if chars <= 0:
        return 0.0
    rate = 4 if fast else 2
    return chars / rate


def _segment_is_fast(segment_text: str) -> bool:
    return any(hint in segment_text for hint in FAST_SPEECH_HINTS)


def validate_timed_visual(visual_text: str, *, expected_duration: int, shot_id: str) -> list[str]:
    issues: list[str] = []
    text = (visual_text or "").strip()
    if not text:
        issues.append(f"{shot_id} 的画面描述为空")
        return issues

    header = TIMED_HEADER_RE.search(text)
    if not header:
        issues.append(f"{shot_id} 的画面必须以「时长：N 秒。」开头，并按 [00-05 秒] 分段")
        return issues
    declared = int(header.group(1))
    if declared != expected_duration:
        issues.append(f"{shot_id} 画面内时长为 {declared} 秒，与标题 {expected_duration} 秒不一致")

    segments = list(SEGMENT_HEADER_RE.finditer(text))
    if not segments:
        issues.append(f"{shot_id} 的画面缺少 [起始-结束 秒] 时间段分段")
        return issues

    covered_end = 0
    for index, match in enumerate(segments):
        start, end = int(match.group(1)), int(match.group(2))
        title = match.group(3).strip()
        if start >= end:
            issues.append(f"{shot_id} 分段 [{start}-{end} 秒] 起止时间不合法")
            continue
        if index == 0 and start != 0:
            issues.append(f"{shot_id} 第一个分段必须从 [00-… 秒] 或 [0-… 秒] 开始")
        if start != covered_end:
            issues.append(f"{shot_id} 分段时间不连续：期望从 {covered_end} 秒开始，实际 [{start}-{end} 秒]")
        covered_end = end
        if not title:
            issues.append(f"{shot_id} 分段 [{start}-{end} 秒] 缺少镜头标题")

        segment_body = text[match.end() : segments[index + 1].start() if index + 1 < len(segments) else len(text)]
        for dialogue in DIALOGUE_QUOTE_RE.findall(segment_body):
            needed = estimate_dialogue_seconds(dialogue, fast=_segment_is_fast(segment_body))
            available = end - start
            if needed > available + 0.5:
                issues.append(
                    f"{shot_id} [{start}-{end} 秒] 对白约需 {needed:.1f}s（"
                    f"{'快速' if _segment_is_fast(segment_body) else '正常'}语速），但该段仅 {available}s"
                )

    if covered_end != expected_duration:
        issues.append(f"{shot_id} 各分段结束于 {covered_end} 秒，应覆盖至 {expected_duration} 秒")

    return issues
