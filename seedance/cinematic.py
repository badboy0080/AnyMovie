#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""电影语言、镜头契约、分镜衔接、提示词块编辑器辅助逻辑。

主要职责：
1. 加载/合并 cinematic_presets.json（含 6 类共 87 个运镜/动作/景别/速度/角度/情绪）
2. 提供 build_enhanced_prompt 把"分镜 prompt + 镜头契约 + 剧情桥 + 导演语言"拼成最终 prompt
3. 提供 render_blocks_to_prompt 把"文本块 + 运镜胶囊块"渲染成可注入的提示词字符串
4. 提供 blocks_to_string / string_to_blocks 在旧 string 与新 blocks 间无损转换
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Any

MAX_SEGMENT_SECONDS = 15
MAX_LOGICAL_SHOT_SECONDS = 60


# 块结构类型（用于提示词块编辑器）
# 文本块: {"type": "text", "text": "..."}
# 运镜胶囊块: {"type": "capsule", "category": "framing|move_id|speed|angle|emotion|action", "id": "..."}
CAPSULE_CATEGORIES = ("framing", "move_id", "speed", "angle", "emotion", "action")


DEFAULT_PRESETS: dict[str, Any] = {
    "director_languages": [
        {
            "id": "warm_story",
            "name": "温情生活",
            "description": "克制、自然、贴近角色，适合亲情、成长和轻喜剧。",
            "prompt": "温情生活化镜头语言，节奏平稳，重视角色反应和细微情绪。",
        },
        {
            "id": "pressure_suspense",
            "name": "压迫悬疑",
            "description": "低角度、慢推近、阴影压迫，适合危机和反转。",
            "prompt": "压迫悬疑镜头语言，构图紧张，光影有压迫感，慢速推进制造不安。",
        },
        {
            "id": "epic_blocking",
            "name": "史诗调度",
            "description": "大场面、层次调度、空间关系清楚，适合历史和战争题材。",
            "prompt": "史诗调度镜头语言，空间层次清楚，人物站位有仪式感和规模感。",
        },
        {
            "id": "comic_timing",
            "name": "喜剧节奏",
            "description": "反应镜头、停顿、突然切换，适合短剧笑点。",
            "prompt": "喜剧节奏镜头语言，强调反应、停顿和意外转折，镜头节奏轻快。",
        },
        {
            "id": "poetic_empty",
            "name": "诗意留白",
            "description": "空镜、慢动作、情绪留白，适合抒情和寓意表达。",
            "prompt": "诗意留白镜头语言，留出环境和沉默，动作克制，情绪含蓄。",
        },
    ],
    "framings": [
        {"id": "close_up", "name": "特写 Close-up", "prompt": "浅景深、面部占画面 80%、眼神锐利、背景虚化、情绪聚焦", "category_hint": "人物情绪爆发、秘密揭晓前夕"},
        {"id": "extreme_close_up", "name": "大特写 Extreme Close-up", "prompt": "仅保留眼睛、嘴唇、手指等细节、微表情、强压感、高反差光影", "category_hint": "紧张对峙、关键线索出现"},
        {"id": "medium_close_up", "name": "中近景 Medium Close-up", "prompt": "胸部以上构图、人物与环境轻度关联、自然视线高度", "category_hint": "日常对白、关系升温时刻"},
        {"id": "medium", "name": "中景 Medium Shot", "prompt": "半身构图、动作与表情并重、叙事平衡、空间关系清楚", "category_hint": "双人交流、剧情推进段落"},
        {"id": "full_shot", "name": "全景 Full Shot", "prompt": "人物完整入镜、肢体语言明确、环境开始参与叙事", "category_hint": "出场亮相、行动准备阶段"},
        {"id": "long_shot", "name": "远景 Long Shot", "prompt": "人物在环境中占比较小、空间感明显、氛围主导、留白丰富", "category_hint": "孤独行走、命运转折前铺垫"},
        {"id": "extreme_long_shot", "name": "超远景 Extreme Long Shot", "prompt": "宏大场景、人物极小、建立世界观、电影感天线线", "category_hint": "开场立意、旅程开启、史诗氛围"},
        {"id": "over_shoulder", "name": "过肩镜头 Over-the-Shoulder", "prompt": "前景肩部虚化、对话对象清晰、关系张力、主观代入", "category_hint": "谈判、审问、情感对峙"},
        {"id": "pov", "name": "主观镜头 POV", "prompt": "第一人称视角、视线驱动、沉浸感强、轻微手持感", "category_hint": "追逐、发现线索、惊悚遭遇"},
        {"id": "low_angle", "name": "低角度镜头 Low Angle", "prompt": "机位仰拍、人物更具压迫感与权威感、透视夸张", "category_hint": "反派登场、胜利瞬间、英雄塑造"},
        {"id": "high_angle", "name": "高角度镜头 High Angle", "prompt": "俯拍、角色显得脆弱渺小、信息一览无余", "category_hint": "失败时刻、被围困、孤立无援"},
        {"id": "birds_eye", "name": "鸟瞰镜头 Bird's-eye View", "prompt": "垂直俯视、图形化构图、调度、关系清晰、强调设计感", "category_hint": "群像调度、案发现场、空间展示"},
    ],
    "camera_moves": [
        {"id": "locked", "name": "固定镜头", "prompt": "固定镜头，画面稳定，不移动", "category_hint": "静态画面、人物对话"},
        {"id": "slow_push", "name": "缓慢推近", "prompt": "缓慢推近，逐步靠近主体", "category_hint": "情绪递进、关系升温"},
        {"id": "slow_pull", "name": "缓慢拉远", "prompt": "缓慢拉远，逐步显露环境关系", "category_hint": "孤独收尾、关系疏远"},
        {"id": "pan", "name": "横摇", "prompt": "缓慢横摇，揭示画面侧方的新信息", "category_hint": "场景介绍、角色对峙"},
        {"id": "tracking", "name": "跟拍", "prompt": "跟拍主体，保持中景距离，移动平稳", "category_hint": "追逐、行动戏"},
        {"id": "high_angle_move", "name": "俯拍", "prompt": "俯拍视角，强调空间关系和弱势感", "category_hint": "失败时刻、被围困"},
        {"id": "low_angle_move", "name": "仰拍", "prompt": "仰拍视角，强调压迫感或威严感", "category_hint": "英雄出场、权力压制"},
        {"id": "orbit", "name": "环绕", "prompt": "缓慢环绕主体，距离保持稳定", "category_hint": "告白时刻、心理波动"},
        {"id": "dolly_push", "name": "推镜", "prompt": "镜头缓慢向前推进，聚焦主体，增强压迫与沉浸感", "category_hint": "人物觉醒、发现线索"},
        {"id": "dolly_pull", "name": "拉镜", "prompt": "镜头平稳后拉，逐渐揭示环境与关系", "category_hint": "结尾揭晓、孤独收尾"},
        {"id": "tilt", "name": "俯仰镜头", "prompt": "镜头垂直上仰或下俯，强化高低关系", "category_hint": "权力压制、情绪失落"},
        {"id": "pan_move", "name": "摇镜", "prompt": "镜头水平摇动，跟随视线或展示空间", "category_hint": "场景介绍、角色对峙"},
        {"id": "tracking_move", "name": "移镜", "prompt": "机位横向移动，保持主体并拓展空间", "category_hint": "人物出场、走位调度"},
        {"id": "follow", "name": "跟镜", "prompt": "镜头持续跟随主体运动，制造临场感", "category_hint": "奔跑追逐、行动戏"},
        {"id": "crane", "name": "升降镜头", "prompt": "机位上升或下降，形成空间层次变化", "category_hint": "气势建立、环境揭示"},
        {"id": "orbit_full", "name": "环绕镜头", "prompt": "镜头围绕主体旋转运动，突出情绪张力", "category_hint": "告白时刻、心理波动"},
        {"id": "zoom", "name": "变焦镜头", "prompt": "焦距连续变化，压缩或拉伸空间感", "category_hint": "惊讶反应、信息聚焦"},
        {"id": "handheld", "name": "手持镜头", "prompt": "轻微晃动的纪实感画面，增强真实与紧张", "category_hint": "冲突现场、危机时刻"},
        {"id": "aerial", "name": "航拍镜头", "prompt": "高空俯瞰大场景，建立宏大空间关系", "category_hint": "开场建景、转场过渡"},
        {"id": "whip", "name": "甩镜", "prompt": "快速摆动形成动势与切快感", "category_hint": "激烈打斗、情绪爆发"},
        {"id": "dolly_track", "name": "滑轨镜头", "prompt": "平滑直线位移，画面稳定细腻", "category_hint": "产品展示、空间介绍"},
        {"id": "gimbal_track", "name": "稳定器跟拍", "prompt": "低抖动跟随移动，兼顾流畅与速度", "category_hint": "穿行场景、长镜头调度"},
        {"id": "variable_speed", "name": "变速运镜", "prompt": "镜头运动速度由慢到快或由快到慢", "category_hint": "情绪递进、高潮铺垫"},
        {"id": "foreground_block", "name": "前景遮挡运镜", "prompt": "利用前景掠过制造层次与转场感", "category_hint": "人物愈愈、空间切换"},
        {"id": "fly_through", "name": "穿越运镜", "prompt": "镜头穿过门窗、人群或物体形成沉浸视角", "category_hint": "梦境进入、场景衔接"},
        {"id": "low_dolly", "name": "低机位推进", "prompt": "贴近地面向前推进，强化力量与压迫", "category_hint": "英雄出场、危险逼近"},
        {"id": "high_lookdown", "name": "高机位俯拍", "prompt": "从上向下观察人物，制造渺小与疏离感", "category_hint": "失败时刻、群像调度"},
        {"id": "pov_shot", "name": "主观镜头", "prompt": "以角色视角移动拍摄，强化代入感", "category_hint": "第一视角、惊悚探索"},
        {"id": "long_take", "name": "长镜头调度", "prompt": "长时间不停机配合复杂走位", "category_hint": "群戏表演、沉浸叙事"},
        {"id": "dutch_angle", "name": "倾斜镜头", "prompt": "画面带角度倾斜，制造失衡与不安", "category_hint": "精神崩溃、悬疑氛围"},
        {"id": "push_zoom", "name": "快速推进变焦", "prompt": "推进与变焦结合，形成强烈视觉冲击", "category_hint": "真相揭露、危机降临"},
        {"id": "pull_away", "name": "抽离镜头", "prompt": "镜头逐渐远离主体，留下余韵与空间感", "category_hint": "结局升华、情绪落幕"},
    ],
    "camera_speeds": [
        {"id": "very_slow", "name": "极慢", "prompt": "镜头运动极慢，时间被拉长，氛围凝重", "category_hint": "情绪蓄势、决定瞬间"},
        {"id": "slow", "name": "缓慢", "prompt": "镜头运动缓慢，节奏稳定，留出情绪空间", "category_hint": "抒情段、人物对话"},
        {"id": "medium_speed", "name": "中速", "prompt": "镜头运动节奏正常，叙事平稳", "category_hint": "剧情推进、常规叙事"},
        {"id": "fast", "name": "快速", "prompt": "镜头运动快速，制造紧迫感和动感", "category_hint": "追逐戏、动作场面"},
        {"id": "very_fast", "name": "极快", "prompt": "镜头运动极快，形成强烈冲击", "category_hint": "高潮爆点、瞬间爆发"},
    ],
    "camera_angles": [
        {"id": "eye_level", "name": "平视", "prompt": "镜头与人物平视，关系平等、自然", "category_hint": "日常对话、平等关系"},
        {"id": "slight_low", "name": "微仰", "prompt": "镜头微仰，略微突出人物地位", "category_hint": "尊重感、轻度权威"},
        {"id": "low", "name": "仰拍", "prompt": "镜头仰拍，人物显得高大威严", "category_hint": "英雄出场、权力压制"},
        {"id": "slight_high", "name": "微俯", "prompt": "镜头微俯，人物显得略为弱势", "category_hint": "审视、轻度弱势"},
        {"id": "high", "name": "俯拍", "prompt": "镜头俯拍，人物显得渺小无助", "category_hint": "失败时刻、被围困"},
        {"id": "dutch_tilt", "name": "倾斜", "prompt": "画面带角度倾斜，制造失衡与不安", "category_hint": "精神崩溃、悬疑氛围"},
    ],
    "camera_emotions": [
        {"id": "narrative_serve", "name": "服务剧情情绪变化", "prompt": "镜头为剧情情绪变化服务，配合场景节奏", "category_hint": "通用默认"},
        {"id": "oppression", "name": "制造压迫感", "prompt": "镜头制造压迫感，让观众感到紧张和威胁", "category_hint": "危机、对峙、审讯"},
        {"id": "lyrical", "name": "抒情诗意", "prompt": "镜头抒情诗意，强调美感和情绪", "category_hint": "情感高潮、告别、思念"},
        {"id": "tense", "name": "烘托紧张", "prompt": "镜头烘托紧张气氛，让观众屏息", "category_hint": "追逐、危机、揭秘前夕"},
        {"id": "romantic", "name": "营造浪漫", "prompt": "镜头营造浪漫氛围，强调情感连接", "category_hint": "爱情、亲密、承诺"},
        {"id": "lonely", "name": "表达孤独", "prompt": "镜头表达孤独感，凸显人物与环境的隔阂", "category_hint": "失恋、离别、沉思"},
        {"id": "mystery", "name": "制造神秘", "prompt": "镜头制造神秘感，隐藏关键信息", "category_hint": "秘密、悬念、伏笔"},
        {"id": "power", "name": "烘托力量", "prompt": "镜头烘托力量感，强调人物气场", "category_hint": "决战、宣言、英雄时刻"},
    ],
    "camera_actions": [
        {"id": "act_stand", "name": "站立", "category": "日常", "prompt": "自然站立，身体挺直，双手自然下垂或插兜，表情从容，眼神平视前方", "category_hint": "出场亮相、稳定画面"},
        {"id": "act_walk", "name": "行走", "category": "日常", "prompt": "自然行走，步伐轻松，身体微微前倾，手臂自然摆动，眼神看向前方", "category_hint": "移动、过渡、巡逻"},
        {"id": "act_look_back", "name": "回头", "category": "日常", "prompt": "身体微微转动，头部向后回头，眼神看向身后，表情自然略带情绪", "category_hint": "回望、留恋、警觉"},
        {"id": "act_sit", "name": "坐下", "category": "日常", "prompt": "自然坐下，身体放松，手臂自然放置，表情从容，眼神看向前方或侧方", "category_hint": "对话、休息、决策"},
        {"id": "act_run", "name": "奔跑", "category": "日常", "prompt": "快速奔跑，身体前倾，手臂大幅摆动，头发随风飘动，表情坚定", "category_hint": "追逐、危机、动感"},
        {"id": "act_wave", "name": "挥手", "category": "日常", "prompt": "自然挥手，手臂抬起，手掌朝前，表情温和微笑，眼神看向对方", "category_hint": "打招呼、告别、温暖"},
        {"id": "act_bow_head", "name": "低头", "category": "情绪", "prompt": "低头不语，眼神看向地面，头发自然垂落遮挡部分脸庞，表情落寞，肩膀微微下垂", "category_hint": "沮丧、认错、悲伤"},
        {"id": "act_hold_head", "name": "抱头", "category": "情绪", "prompt": "双手抱头，手指插入头发，表情痛苦扭曲，眉头紧锁，眼神绝望", "category_hint": "崩溃、绝望、混乱"},
        {"id": "act_clench_fist", "name": "握拳", "category": "情绪", "prompt": "单手或双手握拳，手臂用力收紧，眼神坚定或愤怒，嘴唇紧抿", "category_hint": "愤怒、坚定、蓄力"},
        {"id": "act_cover_face", "name": "捂脸", "category": "情绪", "prompt": "双手捂住脸庞，手指微微张开，肩膀耸起身体微微颤抖", "category_hint": "崩溃、悲伤、无助"},
        {"id": "act_step_back", "name": "后退", "category": "情绪", "prompt": "身体向后倾斜，双手向前伸出防御，眼神惊恐或警惕，嘴巴微张，步伐后退", "category_hint": "惊恐、防御、紧张"},
        {"id": "act_kneel", "name": "跪地", "category": "情绪", "prompt": "单膝或双膝跪地，身体前倾，头低垂，双手支撑地面或握拳", "category_hint": "绝望、屈服、痛苦"},
        {"id": "act_peek", "name": "偷看", "category": "恋爱", "prompt": "偷偷看向心仪的人，眼神温柔躲闪，不敢直视，嘴角微微上扬", "category_hint": "心动、青涩、单相思"},
        {"id": "act_chin_rest", "name": "托腮", "category": "恋爱", "prompt": "单手托腮，目光深情看向对方而带微笑，姿态放松懒散，充满宠溺感", "category_hint": "宠溺、浪漫、深情"},
        {"id": "act_hold_hand", "name": "牵手", "category": "恋爱", "prompt": "主手牵手，指尖相扣，画面温馨甜蜜，氛围浪漫心动", "category_hint": "心动、甜蜜、浪漫"},
        {"id": "act_lean_shoulder", "name": "靠肩", "category": "恋爱", "prompt": "女生轻轻靠在男生肩膀上，男生侧头看她，神情温柔宠溺", "category_hint": "依偎、温暖、亲密"},
        {"id": "act_hug", "name": "拥抱", "category": "恋爱", "prompt": "紧紧拥抱对方，对方依偎在怀里，氛围温暖安心，情感浓烈", "category_hint": "拥抱、安慰、温馨"},
        {"id": "act_pat_head", "name": "摸头", "category": "恋爱", "prompt": "温柔地摸对方的头，对方仰头看他微笑，氛围宠溺治愈", "category_hint": "宠溺、治愈、温馨"},
        {"id": "act_unsheathe", "name": "拔剑", "category": "战斗", "prompt": "拔剑出鞘，眼神凌厉坚定，动作干脆利落，衣袂飞扬，剑光寒冽，气势逼人", "category_hint": "开战、出鞘、霸气"},
        {"id": "act_swing_sword", "name": "挥剑", "category": "战斗", "prompt": "大幅挥剑，剑气破空，动作流畅有力，眼神锐利，身形舒展，气势磅礴", "category_hint": "战斗、力量、凌厉"},
        {"id": "act_charge", "name": "冲刺", "category": "战斗", "prompt": "全力冲刺，身体前倾，步伐迅猛，衣袂翻飞，眼神坚毅，背景动态模糊", "category_hint": "冲锋、爆发、动感"},
        {"id": "act_block", "name": "格挡", "category": "战斗", "prompt": "举剑格挡攻击，身形稳固，眼神专注，火花四溅，力道对抗感强", "category_hint": "防御、对抗、坚定"},
        {"id": "act_hand_seal", "name": "结印", "category": "战斗", "prompt": "双手结印，神情专注，气息凝聚，周围有能量流动，光影神秘，氛围静谧而强大", "category_hint": "法术、奇幻、神秘"},
        {"id": "act_aura_burst", "name": "爆气", "category": "战斗", "prompt": "爆发气势，全身气血沸腾，红色能量环绕，眼神狂怒，衣袂飞扬，气场强大", "category_hint": "爆发、震撼、愤怒"},
    ],
    "story_bridges": [
        {
            "id": "none",
            "name": "无剧情镜头桥",
            "out": "",
            "in": "",
        },
        {
            "id": "hand_cover",
            "name": "手遮镜头",
            "out": "本镜结尾让角色的手掌靠近并遮住镜头，画面自然变黑。",
            "in": "下一镜开头从遮住镜头的手掌背后拉远，重新露出人物和场景。",
        },
        {
            "id": "ground_tilt",
            "name": "地面承接",
            "out": "本镜结尾镜头缓慢下移到地面或脚边，画面停在地面细节上。",
            "in": "下一镜开头从地面或脚边细节缓慢上移，带出新的角色和空间。",
        },
        {
            "id": "prop_match",
            "name": "道具特写承接",
            "out": "本镜结尾推近关键道具特写，让道具占满画面。",
            "in": "下一镜开头从同类道具或同一物件特写拉远，揭示新情境。",
        },
        {
            "id": "eyeline",
            "name": "视线承接",
            "out": "本镜结尾角色看向画外，镜头停在他的视线方向。",
            "in": "下一镜开头展示角色视线所指向的人、物或场景。",
        },
        {
            "id": "action_match",
            "name": "动作接动作",
            "out": "本镜结尾保留一个正在进行的动作，动作方向清楚。",
            "in": "下一镜开头延续同一动作方向或相似动作节奏。",
        },
        {
            "id": "sound_lead",
            "name": "声音先行",
            "out": "本镜结尾让下一场的声音提前出现，引导观众注意力。",
            "in": "下一镜开头展示声音来源，画面承接上一镜的听觉线索。",
        },
    ],
    "technical_transitions": [
        {"id": "cut", "name": "直接切", "prompt": "直接切换"},
        {"id": "short_fade", "name": "极短淡入淡出", "prompt": "极短淡入淡出"},
        {"id": "cross_dissolve", "name": "交叉溶解", "prompt": "交叉溶解"},
        {"id": "tail_frame", "name": "首尾帧续接", "prompt": "使用上一段尾帧作为下一段首帧参考"},
    ],
}


def load_presets(root: Path) -> dict[str, Any]:
    """从 cinematic_presets.json 加载并合并默认预设。

    返回的字典一定包含 9 个 key：director_languages / framings / camera_moves /
    camera_speeds / camera_angles / camera_emotions / camera_actions /
    story_bridges / technical_transitions。
    """
    path = root / "config" / "cinematic_presets.json"
    merged = deepcopy(DEFAULT_PRESETS)
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            for key, value in data.items():
                if value:
                    merged[key] = value
        except Exception:
            # JSON 解析失败时回退到默认
            pass
    return merged


def default_cinematic_options() -> dict[str, str]:
    return {
        "director_language_id": "warm_story",
        "default_camera_move_id": "slow_push",
        "default_story_bridge_id": "none",
        "default_technical_transition_id": "cut",
    }


def normalize_options(raw: dict[str, Any] | None) -> dict[str, str]:
    result = default_cinematic_options()
    if raw:
        for key in result:
            value = raw.get(key)
            if isinstance(value, str) and value.strip():
                result[key] = value.strip()
    return result


def default_camera_contract(move_id: str = "slow_push") -> dict[str, str]:
    return {
        "framing": "中景",
        "move_id": move_id,
        "speed": "缓慢",
        "angle": "平视",
        "emotion": "服务剧情情绪变化",
    }


def transition_key(from_shot_id: str, to_shot_id: str) -> str:
    return f"{from_shot_id}->{to_shot_id}"


def segment_durations(total_seconds: int, max_segment_seconds: int = MAX_SEGMENT_SECONDS) -> list[int]:
    total = max(1, min(MAX_LOGICAL_SHOT_SECONDS, int(total_seconds)))
    if total <= max_segment_seconds:
        return [total]
    result = []
    remaining = total
    while remaining > 0:
        current = min(max_segment_seconds, remaining)
        result.append(current)
        remaining -= current
    return result


def find_by_id(items: list[dict[str, Any]], item_id: str) -> dict[str, Any]:
    return next((item for item in items if item.get("id") == item_id), {})


# ---- 新增：6 类运镜的查找辅助函数 ----

def get_category_key(category: str) -> str | None:
    """把短 category 名（framing/move_id/speed/angle/emotion/action）
    映射到 presets 里的字段名（framings/camera_moves/camera_speeds/...）。"""
    return {
        "framing": "framings",
        "move_id": "camera_moves",
        "speed": "camera_speeds",
        "angle": "camera_angles",
        "emotion": "camera_emotions",
        "action": "camera_actions",
    }.get(category)


def get_camera_meta(category: str, item_id: str, presets: dict[str, Any]) -> dict[str, Any]:
    """根据 category + id 找运镜条目，返回 {id, name, prompt, category_hint}。找不到返回空 dict。"""
    key = get_category_key(category)
    if not key:
        return {}
    return find_by_id(presets.get(key, []), item_id)


def list_by_category(category: str, presets: dict[str, Any]) -> list[dict[str, Any]]:
    """列出某 category 下的所有运镜。"""
    key = get_category_key(category)
    if not key:
        return []
    return list(presets.get(key, []))


# ---- 块编辑器辅助函数 ----

def is_capsule_block(block: dict[str, Any]) -> bool:
    return isinstance(block, dict) and block.get("type") == "capsule"


def is_text_block(block: dict[str, Any]) -> bool:
    return isinstance(block, dict) and block.get("type") == "text"


def normalize_blocks(blocks: Any) -> list[dict[str, Any]]:
    """规范化 blocks 列表：过滤非法、确保每个都是合法 text/capsule。"""
    if not isinstance(blocks, list):
        return []
    result = []
    for block in blocks:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            text = str(block.get("text", ""))
            if text:
                result.append({"type": "text", "text": text})
        elif block.get("type") == "capsule":
            cat = block.get("category", "")
            item_id = str(block.get("id", "")).strip()
            if cat in CAPSULE_CATEGORIES and item_id:
                result.append({"type": "capsule", "category": cat, "id": item_id})
    if not result:
        return [{"type": "text", "text": ""}]
    return result


def string_to_blocks(prompt: str) -> list[dict[str, Any]]:
    """把旧 string 视觉化提示词转成 blocks（单个 text 块）。"""
    return [{"type": "text", "text": str(prompt or "")}]


def blocks_to_string(blocks: Any) -> str:
    """把 blocks 转成纯文本（capsule 展开为"镜头名 + 提示词"形式），用于 Markdown/表格展示。"""
    normalized = normalize_blocks(blocks)
    parts = []
    for block in normalized:
        if is_text_block(block):
            text = block.get("text", "").strip()
            if text:
                parts.append(text)
        elif is_capsule_block(block):
            parts.append(f"[{block.get('category')}:{block.get('id')}]")
    return " ".join(parts).strip()


def render_blocks_to_prompt(blocks: Any, presets: dict[str, Any]) -> str:
    """把 blocks 渲染成"画面文本 + 镜头名 + 提示词"自然语言字符串。

    这是注入到图生视频 API 的最终字符串。
    """
    normalized = normalize_blocks(blocks)
    text_parts: list[str] = []
    for block in normalized:
        if is_text_block(block):
            text = str(block.get("text", "")).strip()
            if text:
                text_parts.append(text)
        elif is_capsule_block(block):
            meta = get_camera_meta(block.get("category", ""), block.get("id", ""), presets)
            if not meta:
                continue
            name = meta.get("name", block.get("id", ""))
            prompt_text = meta.get("prompt", "")
            if prompt_text:
                text_parts.append(f"{name}：{prompt_text}")
            else:
                text_parts.append(name)
    return "，".join(text_parts).strip()


def extract_text_from_blocks(blocks: Any) -> str:
    """只提取 blocks 里的纯文本部分（不含 capsule 展开），用于回退到旧 visual_prompt 字段。"""
    normalized = normalize_blocks(blocks)
    parts = []
    for block in normalized:
        if is_text_block(block):
            text = str(block.get("text", "")).strip()
            if text:
                parts.append(text)
    return " ".join(parts).strip()


# ---- 现有逻辑 ----

def shot_cinematic(data: dict[str, Any], shot: dict[str, Any], presets: dict[str, Any]) -> dict[str, Any]:
    options = normalize_options(data.get("cinematic_options"))
    raw_contract = shot.get("camera_contract") or {}
    contract = default_camera_contract(options["default_camera_move_id"])
    contract.update({k: str(v) for k, v in raw_contract.items() if v is not None and str(v).strip()})

    move = find_by_id(presets["camera_moves"], contract.get("move_id", ""))
    language = find_by_id(presets["director_languages"], options["director_language_id"])
    technical = find_by_id(presets["technical_transitions"], shot.get("technical_transition_id") or options["default_technical_transition_id"])

    return {
        "director_language": language,
        "camera_contract": contract,
        "camera_move": move,
        "technical_transition": technical,
        "continuity_in": shot.get("continuity_in", ""),
        "continuity_out": shot.get("continuity_out", ""),
        "long_shot": bool(shot.get("long_shot") or int(shot.get("duration_sec", 0)) > MAX_SEGMENT_SECONDS),
    }


def _normalize_bridge_text(text: str, position: str) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    if position == "in":
        replacements = {
            "下一镜开头": "本镜开头",
            "下一镜的开头": "本镜开头",
            "下一个镜头开头": "本镜开头",
            "下一镜": "本镜",
            "下一个镜头": "本镜",
        }
    else:
        replacements = {
            "上一镜结尾": "本镜结尾",
            "上一个镜头结尾": "本镜结尾",
        }
    for source, target in replacements.items():
        text = text.replace(source, target)
    return text


def _clean_sentence(text: str) -> str:
    """清理片段尾部标点，便于拼成更自然的镜头句。"""
    return str(text or "").strip().rstrip("。；;，, ")


def _join_sentences(sentences: list[str]) -> str:
    parts = [_clean_sentence(sentence) for sentence in sentences if _clean_sentence(sentence)]
    return "；".join(parts) + ("。" if parts else "")


def _move_implies_angle(move_id: str, move_prompt: str) -> bool:
    angle_move_ids = {
        "low_angle_move",
        "high_angle_move",
        "high_lookdown",
        "low_dolly",
        "tilt",
        "dutch_angle",
    }
    if move_id in angle_move_ids:
        return True
    keywords = ("仰拍", "俯拍", "低机位", "高机位", "俯视", "仰视", "低角度", "高角度")
    return any(keyword in (move_prompt or "") for keyword in keywords)


def _emotion_sentence(emotion_label: str, presets: dict[str, Any]) -> str:
    label = (emotion_label or "剧情情绪变化").strip()
    for item in presets.get("camera_emotions", []):
        if str(item.get("name", "")).strip() == label and item.get("prompt"):
            return str(item["prompt"]).strip()
    if label.startswith("服务"):
        return f"镜头{label}"
    return f"镜头服务于{label}"


def build_enhanced_prompt(
    visual_prompt: str,
    *,
    data: dict[str, Any],
    shot: dict[str, Any],
    presets: dict[str, Any],
    prompt_blocks: list[dict[str, Any]] | None = None,
) -> str:
    """拼接最终注入到图生视频 API 的 prompt。

    参数：
    - visual_prompt: 旧 string 形式的画面描述（兼容旧数据）
    - prompt_blocks: 新的块结构 [{type:text/capsule, ...}]，如果提供则优先使用
    """
    # 决定视觉化输入：优先 blocks，否则用 string
    if prompt_blocks:
        visual_text = render_blocks_to_prompt(prompt_blocks, presets) or visual_prompt.strip()
    else:
        visual_text = visual_prompt.strip()

    cinematic = shot_cinematic(data, shot, presets)
    language_prompt = cinematic["director_language"].get("prompt", "")
    move_prompt = cinematic["camera_move"].get("prompt", cinematic["camera_contract"].get("move_id", ""))
    contract = cinematic["camera_contract"]
    continuity_in = _normalize_bridge_text(cinematic["continuity_in"], "in")
    continuity_out = _normalize_bridge_text(cinematic["continuity_out"], "out")

    parts = []
    bridge_sentences = []
    if continuity_in or continuity_out:
        if continuity_in:
            bridge_sentences.append(f"开场从{_clean_sentence(continuity_in)}自然进入")
        bridge_sentences.append("主体段落只跟随原分镜的一个主要动作或一个情绪变化，镜头连续")
        if continuity_out:
            bridge_sentences.append(f"结尾用最后约2秒完成{_clean_sentence(continuity_out)}")
        parts.append(_join_sentences(bridge_sentences))

    parts.append(visual_text)

    camera_sentences = [
        f"采用{contract.get('framing', '中景')}构图",
        f"{move_prompt}",
        f"{contract.get('speed', '缓慢')}节奏",
    ]
    move_id = str(contract.get("move_id", ""))
    if not _move_implies_angle(move_id, move_prompt):
        camera_sentences.append(f"{contract.get('angle', '平视')}视角")
    camera_sentences.append(_emotion_sentence(contract.get("emotion", ""), presets))
    if language_prompt:
        camera_sentences.append(language_prompt)
    camera_sentences.append("全镜保持一个主运镜，聚焦动作、情绪、运镜和衔接，沿用参考图中的人物、服装、场景和道具")
    parts.append(_join_sentences(camera_sentences))

    technical = cinematic["technical_transition"].get("prompt", "")
    if technical:
        parts.append(f"镜头以{_clean_sentence(technical)}衔接。")
    return "\n".join(part for part in parts if part).strip()


def build_segment_prompt(base_prompt: str, *, segment_index: int, segment_count: int) -> str:
    if segment_count <= 1:
        return base_prompt
    prefix = f"长镜头内部片段 {segment_index}/{segment_count}。"
    if segment_index == 1:
        suffix = "这是长镜头第一段，动作从参考图起始姿态自然开始，结尾保留清楚的动作方向和构图，便于下一段续接。"
    else:
        suffix = "从上一段尾帧自然继续，延续上一段最后一帧的角色位置、动作方向、光线和构图；同时参考原角色和场景图保持身份与环境一致。"
    return f"{prefix}{base_prompt}\n{suffix}"
