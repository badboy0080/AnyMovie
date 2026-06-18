"""端到端验证脚本：测试块渲染、运镜库、build_enhanced_prompt 注入。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from seedance import cinematic

presets = cinematic.load_presets(ROOT)

print("=" * 60)
print("1. 6 类运镜库 ID 抽样")
print("=" * 60)
for cat in ("framing", "move_id", "speed", "angle", "emotion", "action"):
    items = cinematic.list_by_category(cat, presets)
    names = [i["name"] for i in items[:3]]
    print(f"  {cat}: {len(items)} 项 | 样例: {names}")

print()
print("=" * 60)
print("2. 单 capsule 渲染: 出场亮相 → 全景 Full Shot")
print("=" * 60)
meta = cinematic.get_camera_meta("framing", "full_shot", presets)
print(f"  name: {meta.get('name')}")
print(f"  prompt: {meta.get('prompt')}")

print()
print("=" * 60)
print("3. 块渲染 demo: 你的例子 - 出场亮相 + 行动准备")
print("=" * 60)
blocks = [
    {"type": "text", "text": "曹植站在殿中，"},
    {"type": "capsule", "category": "framing", "id": "full_shot"},
    {"type": "text", "text": " 表情庄重，"},
    {"type": "capsule", "category": "move_id", "id": "slow_push"},
    {"type": "text", "text": " 缓缓向前一步。"},
    {"type": "capsule", "category": "action", "id": "act_stand"},
]
print(cinematic.render_blocks_to_prompt(blocks, presets))

print()
print("=" * 60)
print("4. build_enhanced_prompt 完整注入效果（这段会真正被送到 Seedance）")
print("=" * 60)
data = {
    "cinematic_options": {
        "director_language_id": "epic_blocking",
        "default_camera_move_id": "slow_push",
        "default_story_bridge_id": "none",
        "default_technical_transition_id": "cut",
    }
}
shot = {
    "shot_id": "S1",
    "duration_sec": 10,
    "prompt": "原始 string 视觉化文本",
    "camera_contract": {
        "framing": "中景",
        "move_id": "slow_push",
        "speed": "缓慢",
        "angle": "平视",
        "emotion": "服务剧情情绪变化",
    },
}
final = cinematic.build_enhanced_prompt(
    shot["prompt"],
    data=data,
    shot=shot,
    presets=presets,
    prompt_blocks=blocks,
)
print(final)
print()
print(f"总字符数: {len(final)}")
