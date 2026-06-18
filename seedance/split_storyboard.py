# -*- coding: utf-8 -*-
"""按 Seedance 限制拆分分镜：单镜≤15秒；时长=旁白字数÷2（约2字/秒）；超长镜按字数拆成2段（>30秒再拆多段）。"""
from __future__ import annotations

import re
from pathlib import Path

MAX_SHOT_SEC = 15
CHARS_PER_SEC = 2
PUNCT_BREAK = set("。！？，；、")

ROOT = Path(__file__).resolve().parent.parent
OUT_MD = ROOT / "xyq_storyboard.md"

# orig_dur：原 11 镜分镜表标注时长（秒）；超过 15 秒则按字数拆成 2 镜
ORIGINAL = [
    {
        "id": "O1",
        "orig_dur": 10,
        "camera": "航拍",
        "vo": "今天咱们来扒一扒中国古代最硬核的大逃杀——科举殿试，俗称金榜题名。",
        "visual": "3D写实风格，超广角强透视构图。<location>L1</location>，航拍镜头从高空极速俯冲而下，掠过紫禁城金色琉璃瓦顶，弥散金色粒子从天际飘落。镜头猛烈推近太和殿广场，强透视压迫感扑面而来，风声呼啸。8K画质，电影级构图，视觉冲击力强，光影交织梦幻感，宿命感拉满。",
    },
    {
        "id": "O2",
        "orig_dur": 12,
        "camera": "推轨、特写",
        "vo": "你以为这就跟现在考个985一样？天真。古代科举的淘汰率，那是真正意义上的千军万马过独木桥，准确地说，是百万大军走钢丝。",
        "visual": "3D写实风格，超广角强透视构图。<location>L2</location>，超广角镜头极速推轨穿过一排排密集号舍，强透视让两侧号舍向画面边缘极速扩张，模拟'千军万马'的窒息压迫感。光束中灰尘粒子飞舞，最终镜头猛地停在一个空荡号舍的超近特写上，昏暗光线中仅一束光照亮桌面上的<product>P2</product>。明暗对比强烈，阴影过渡自然，压抑沉闷，8K画质，动态感，视觉冲击。",
    },
    {
        "id": "O3",
        "orig_dur": 19,
        "camera": "俯拍、特写",
        "vo": "咱们直接上数据，感受一下什么叫绝望。以清朝为例，你想在那张金光闪闪的金榜上留下名字，得先闯五关。第一关童试，全国两百多万童生抢秀才名额，录取率大概10%，到这里九成人已经回家种地了。",
        "visual": "3D写实风格，超广角强透视构图。叠化转场至<location>L4</location>，超广角俯拍特写：<role>R2</role>的手握着<product>P3</product>中的毛笔，笔尖贴近镜头，张力十足，笔尖墨迹在<product>P2</product>上划出痕迹，墨色粒子从笔尖弥散飞溅。远景虚焦闪过<product>P1</product>金色卷轴光影。镜头缓慢拉远，展现<role>R2</role>伏案苦读的背影，周身环绕微弱金色弥散光粒，压抑中透着倔强。8K画质，高对比，大师级构图，宿命感拉满，动态感。",
    },
    {
        "id": "O4",
        "orig_dur": 13,
        "camera": "横摇",
        "vo": "第二关乡试，秀才考举人，这关最要命。江南乡试，两万多人考试，就录取一百来个，录取率不足1.5%，比现在某些头部VC投项目的成功率都低。",
        "visual": "3D写实风格，超广角强透视构图。<location>L2</location>，超广角镜头在拥挤号舍间缓慢横摇，强透视让无数考生背影向画面两侧无限延展，仿佛永无尽头。空气中弥漫的灰尘粒子在昏暗光线中飘浮，大量<product>P2</product>被收走堆叠，纸张翻飞。压抑凝重，明暗对比强烈，8K画质，大师级构图，宿命感，视觉冲击。",
    },
    {
        "id": "O5",
        "orig_dur": 21,
        "camera": "跟拍、特写",
        "vo": "等你熬成举人进京会试，全国七八千精英争那三百个左右的贡士名额。最后殿试，虽然皇帝不淘汰人了，只排名，但此时你已经是从百万大军里幸存的那两百多个天选之子之一。整体算下来，从普通人到金榜题名，概率是万分之一。",
        "visual": "3D写实风格，超广角强透视构图。<location>L5</location>，跟拍镜头跟随一名官员手捧<product>P1</product>在庄严考场中穿行，光柱从高窗倾泻而下，金色弥散粒子在光束中飘浮。镜头最终极速推向<product>P1</product>上被朱笔圈出的名字超近特写，金色光芒从名字上绽放，粒子爆发飞散。8K画质，光影交织梦幻感，视觉冲击力强，宿命感拉满，动态感。",
    },
    {
        "id": "O6",
        "orig_dur": 6,
        "camera": "上摇、特写、全景",
        "vo": "当官难？不，当上官之前，你已经卷赢了99.99%的人。",
        "visual": "3D写实风格，超广角强透视构图。镜头从<product>P1</product>特写极速上摇拉升至<location>L5</location>穹顶大全景，超广角强透视让殿宇空间剧烈扩张，光柱爆发式冲天，金色粒子如暴风雪般漫天飞舞，极致震撼一幕。8K画质，视觉冲击，动态感，电影级构图。",
    },
    {
        "id": "O7",
        "orig_dur": 18,
        "camera": "旋转",
        "vo": "这还没完，如果你不光要上榜，还想抢那个C位——连中三元，即乡试、会试、殿试全拿第一名。这个成就有多变态？从唐朝到清朝，一千三百多年科举史，总共只有14个人达成，比被雷劈中还稀罕。",
        "visual": "3D写实风格，超广角强透视构图。<location>L5</location>殿试大殿虚景叠化入黑暗虚空，三枚巨大的刻有'解元''会元''状元'字样的青铜令牌从三个方向旋转飞来，身上符文闪烁金光，弥散粒子拖尾，令牌轮廓与<product>P1</product>卷轴纹样呼应。三枚令牌在画面中央碰撞叠加，爆发出耀眼光芒和金色粒子风暴，'锵'的一声合为一体，发出金属回响，震动波纹扩散。8K画质，极致震撼一幕，视觉冲击力强，光影交织梦幻感，宿命感拉满，动态感。",
    },
    {
        "id": "O8",
        "orig_dur": 22,
        "camera": "特写",
        "vo": "明清两代加起来近六百年，能连中三元的仅仅3个人，其中一位就是今天的主角，清朝锦鲤——钱棨。这哥们的故事，堪称古代版废柴逆袭。他出身苏州书香门第，天资聪颖，但考运极其玄学。前几次参加乡试，屡战屡败，硬是熬成了大龄考生。",
        "visual": "3D写实风格，超广角强透视构图。叠化转场至<location>L4</location>，超广角强透视慢速摇镜头：<role>R2</role>几次考试失败后略显疲惫的面部特写，他对着烛光揉着眉心，眼神中压抑着不甘。桌上散落写废的<product>P2</product>，烛火摇曳投下跳动阴影，空气中弥漫的微粒在烛光中飘浮。弥散的光粒环绕他周身，仿佛命运在暗中窥视。压抑沉闷，明暗对比强烈，8K画质，宿命感拉满，故事感，高级感。",
    },
    {
        "id": "O9",
        "orig_dur": 29,
        "camera": "仰拍、特写",
        "vo": "但他就是头铁，跟考试死磕，终于在28岁那年迎来了史诗级爆发。乾隆四十四年，他再战江南乡试，从两万多人里杀出，高中第一，也就是解元。两年后进京会试，在七八千全国精英中再次拿下第一，会元。同年殿试，乾隆皇帝亲自阅卷，一看他的文章，义理和书法都堪称一绝，大笔一挥，又给了他第一，状元。",
        "visual": "3D写实风格，超广角强透视构图。<location>L2</location>，超广角强透视模拟<role>R2</role>主观视角，他坚定地走向自己的号舍，怀中揣着<product>P2</product>，两侧号舍在强透视下急剧压缩，步履沉稳有力。随后切至<location>L5</location>，超广角仰拍<role>R3</role>端坐龙椅，龙袍上金纹在光影中流动，帝王气场如金色光晕笼罩。他手持<product>P2</product>仔细阅览，微微点头。镜头极速推向<product>P2</product>上工整字迹的极致特写，墨迹上闪烁微光，金色粒子从字迹中绽放。8K画质，视觉冲击力强，光影交织梦幻感，宿命感拉满，动态感。",
    },
    {
        "id": "O10",
        "orig_dur": 20,
        "camera": "仰拍",
        "vo": "连中三元，成就达成。整个紫禁城都沸腾了，乾隆皇帝觉得自己这盛世文运昌隆，高兴得当场写诗发朋友圈庆贺。他老家苏州的知府更是给力，直接在城里建了一座巍峨的三元坊，作为这座城市的永久性成就徽章。",
        "visual": "3D写实风格，超广角强透视构图。<location>L3</location>，超广角仰拍镜头缓缓升起，'三元坊'牌坊在夕阳逆光中巍然耸立，光芒穿透牌坊洒下万道金光，金色弥散粒子如暴风般倾泻而下，极其震撼一幕。街上百姓仰望指点的剪影在金光中若隐若现。切至<location>L1</location>紫禁城一角，<role>R3</role>御前太监恭敬捧出<product>P1</product>诏书卷轴，金光璀璨。8K画质，视觉冲击力强，光影交织梦幻感，宿命感拉满，动态感，故事感。",
    },
    {
        "id": "O11",
        "orig_dur": 26,
        "camera": "航拍、全景",
        "vo": "所以，各位差友，下次再听到金榜题名这四个字，别只当个老掉牙的祝福。这背后，是古代无数读书人赌上命运、燃烧一生的残酷竞争，也是一个社会对知识和奋斗所能给出的最高礼赞。咱们今天虽然不考科举了，但这种在规则内做到极致、卷成传奇的精神，是不是也挺赛博朋克的？",
        "visual": "3D写实风格，超广角强透视构图。画面回到<location>L1</location>航拍大全景，华灯初上，紫禁城笼罩在温暖暮色与点点灯火中。超广角强透视让宫城向天际无限延展，弥散金色粒子如星河般从天际缓缓飘落。镜头缓缓拉向天际，视野变得开阔而苍茫，一个孤独的书生剪影站在广场中央仰望天空，宿命感拉满。8K画质，大师级构图，光影交织梦幻感，氛围感，意境，唯美。",
    },
]

CONTINUATION = {
    "O3": (
        "叠化延续<location>L4</location>，承接上一镜，镜头拉远展现童试考场全景，"
        "<role>R2</role>与无数童生伏案身影延展，<product>P3</product>朱笔圈点稀少，"
        "大量<product>P2</product>被收走如雪片飞散，强调录取率之低。"
    ),
    "O5": (
        "叠化延续<location>L5</location>，承接上一镜，跟拍穿过殿试考场纵深，"
        "官员手捧<product>P1</product>穿行，镜头推近<product>P1</product>朱笔圈名，"
        "金光迸发后拉远强调'天选之子'之稀少。"
    ),
    "O7": (
        "叠化延续<location>L5</location>殿试大殿虚景，承接上一镜，黑暗虚空中三枚'解元''会元''状元'青铜令牌加速汇聚碰撞，"
        "金色冲击波扩散，'连中三元'虚影闪现，最终化作<product>P1</product>上三道金光。"
    ),
    "O8": (
        "叠化延续<location>L4</location>，承接上一镜，烛光下<role>R2</role>眼神从不甘转向坚毅，"
        "桌上散落<product>P2</product>，切至<location>L2</location>乡试放榜远景叠化，"
        "弃卷堆积，强调屡败与大龄考生身份。"
    ),
    "O9": (
        "叠化转场至<location>L5</location>，承接上一镜，放榜金光笼罩'解元'字样，"
        "超广角仰拍<role>R3</role>端坐龙椅阅卷，镜头推至<product>P2</product>工整字迹特写，"
        "'状元'朱批落在<product>P1</product>卷轴上。"
    ),
    "O10": (
        "叠化延续<location>L3</location>与<location>L1</location>，承接上一镜，"
        "苏州街头'三元坊'牌坊在夕阳中拔地而起，百姓仰望，"
        "紫禁城庆贺灯火渐盛，<role>R3</role>御前太监捧出散发金光的<product>P1</product>诏书。"
    ),
    "O11": (
        "叠化延续<location>L1</location>，承接上一镜，航拍紫禁城暮色华灯，"
        "弥散金色粒子如星河飘落，镜头升向天际，画面渐隐于暖金余韵。"
    ),
}


def count_chars(s: str) -> int:
    """旁白有效字数（中文、数字、字母；标点不计）。"""
    return len(re.sub(r"[\s\W_]+", "", s, flags=re.UNICODE))


def vo_duration(text: str) -> int:
    """旁白朗读秒数：约 2 字/秒，向上取整。"""
    n = count_chars(text)
    return max(4, (n + CHARS_PER_SEC - 1) // CHARS_PER_SEC)


def first_chunk_target_sec(remaining_sec: int) -> int:
    """下一段目标时长：19s→10+9，22s→12+10，18s→9+9。"""
    if remaining_sec <= MAX_SHOT_SEC:
        return remaining_sec
    if remaining_sec % 2 == 1:
        return (remaining_sec + 1) // 2
    if remaining_sec <= 20:
        return remaining_sec // 2
    return remaining_sec // 2 + 1


def iter_split_indices(text: str):
    """在标点处尝试切分，强标点优先。"""
    for i in range(1, len(text)):
        if text[i - 1] in PUNCT_BREAK:
            yield i, 2 if text[i - 1] in "。！？" else 1
    for i in range(1, len(text)):
        if text[i - 1] not in PUNCT_BREAK:
            yield i, 0


def take_next_chunk(text: str, target_sec: int) -> tuple[str, str]:
    text = text.strip()
    if not text:
        return "", ""
    if vo_duration(text) <= MAX_SHOT_SEC:
        return text, ""

    best_idx = None
    best_score = None
    for idx, punct_w in iter_split_indices(text):
        head = text[:idx].strip()
        tail = text[idx:].strip()
        if not head or not tail:
            continue
        d_head = vo_duration(head)
        d_tail = vo_duration(tail)
        if d_head > MAX_SHOT_SEC or d_tail > MAX_SHOT_SEC:
            continue
        score = (
            abs(d_head - target_sec),
            abs((d_head + d_tail) - vo_duration(text)),
            -punct_w,
        )
        if best_score is None or score < best_score:
            best_score = score
            best_idx = idx

    if best_idx is None:
        # 无合适标点：按字数硬切
        need_chars = target_sec * CHARS_PER_SEC
        cut = min(len(text), need_chars)
        while cut > 1 and cut < len(text) and vo_duration(text[:cut]) > MAX_SHOT_SEC:
            cut -= 1
        while cut < len(text) and vo_duration(text[:cut]) < target_sec and cut < len(text) - 1:
            cut += 1
        head = text[:cut].strip()
        tail = text[cut:].strip()
        return head, tail

    return text[:best_idx].strip(), text[best_idx:].strip()


def split_at_char_count(text: str, target_chars: int) -> tuple[str, str]:
    """按目标字数在标点处切分（只在标点切，避免断词）。"""
    text = text.strip()
    if target_chars <= 0:
        return "", text
    if count_chars(text) <= target_chars:
        return text, ""

    best_idx = None
    best_score = None
    for idx, punct_w in iter_split_indices(text):
        if punct_w == 0:
            continue
        head = text[:idx].strip()
        if not head:
            continue
        c = count_chars(head)
        score = (abs(c - target_chars), -punct_w)
        if best_score is None or score < best_score:
            best_score = score
            best_idx = idx

    if best_idx is None:
        return text, ""

    return text[:best_idx].strip(), text[best_idx:].strip()


def split_voiceover(text: str, orig_dur: int) -> list[tuple[str, int]]:
    """
    原镜 >15 秒时拆成 2 镜。
    时长按原镜标注拆分（19s→10+9，22s→12+10）；
    旁白按字数比例切到两段（约 2 字/秒对应各段时长）。
    """
    if orig_dur <= MAX_SHOT_SEC:
        return [(text, orig_dur)]

    d1 = first_chunk_target_sec(orig_dur)
    d2 = orig_dur - d1
    total = count_chars(text)
    target_c1 = max(1, round(total * d1 / orig_dur))
    head, tail = split_at_char_count(text, target_c1)
    return [(head, d1), (tail, d2)]


def build_visual(base: str, oid: str, idx: int, total: int) -> str:
    if total == 1 or idx == 0:
        first = base
        if "随后切至" in first and idx == 0 and total > 1:
            first = first.split("随后切至")[0].rstrip("。") + "。"
        return first
    extra = CONTINUATION.get(oid, "承接上一镜，镜头持续推进，光影与粒子延续。")
    return (
        f"3D写实风格，超广角强透视构图。{extra}"
        "8K画质，电影级质感，暖黄古铜色调，宿命感拉满，动态感，视觉冲击。"
    )


def append_r1_dialogue(visual: str, vo: str) -> str:
    """画面描述末尾附上旁白角色台词（与原分镜表格式一致）。"""
    if "<role>R1</role>" in visual:
        return visual
    return f"{visual.rstrip()}<role>R1</role>说：'{vo}'"


def generate_shots() -> list[dict]:
    result = []
    for orig in ORIGINAL:
        parts = split_voiceover(orig["vo"], orig["orig_dur"])
        oid = orig["id"]
        for i, (vo, planned_dur) in enumerate(parts):
            visual = append_r1_dialogue(
                build_visual(orig["visual"], oid, i, len(parts)), vo
            )
            result.append(
                {
                    "vo": vo,
                    "dur": planned_dur,
                    "camera": orig["camera"],
                    "visual": visual,
                }
            )
    return result


def table_excerpt(vo: str, max_len: int = 56) -> str:
    text = vo.replace("|", "｜")
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def render_md(shots: list[dict]) -> str:
    total_sec = sum(s["dur"] for s in shots)
    lines = [
        "# 科举殿试科普视频 · 完整分镜表",
        "",
        "- **比例**：16:9 横屏",
        "- **风格**：3D写实风格，电影级质感，超广角强透视构图，弥散粒子特效，明暗对比强烈，阴影过渡自然，光影交织错杂的梦幻感，暖黄古铜色调，压抑沉闷与爆发并存，8K画质，超清极致…",
        f"- **总时长**：约 {total_sec} 秒（{total_sec // 60} 分 {total_sec % 60} 秒）",
        f"- **分镜数**：{len(shots)} 镜",
        "- **故事线**：本视频以历史纪录片的形式，科普中国古代科举殿试的残酷与辉煌。开篇以'大逃杀'比喻引入，通过震撼的淘汰率数据展现科举的艰难。随后聚焦于'连中三元'这一极致成就，并以清朝考生钱棨的逆袭故事为例，生动诠释了古代读书人如何在百万大军中脱颖而出。视频运用丰富的运镜与电影感画面，配合沉稳的旁白，最终升华主题，探讨这种'卷成传奇'的精神对现代的启示。",
        "",
        "## 分镜明细",
        "",
        "| 镜号 | 时长 | 运镜 | 旁白（节选） |",
        "|------|------|------|--------------|",
    ]
    for i, s in enumerate(shots, 1):
        sid = f"S{i}"
        lines.append(
            f"| {sid} | {s['dur']}s | {s['camera']} | {table_excerpt(s['vo'])} |"
        )

    lines.extend(["", "## 各镜详情", ""])
    for i, s in enumerate(shots, 1):
        sid = f"S{i}"
        lines.append(f"### {sid}（{s['dur']}秒）")
        lines.append("")
        lines.append(f"**旁白**：{s['vo']}")
        lines.append("")
        lines.append(f"**画面**：{s['visual']}")
        lines.append("")

    lines.extend(
        [
            "## 参考素材清单",
            "",
            "### 角色",
            "- **R2 钱棨（青年）**：`assets/keju_imperial_exam/R2_v2.jpg`",
            "  - 3D写实风格，男性，汉族，青年约28岁，面容清秀坚毅，眼神坚定如面对未知挑战，头戴清代生员方巾，身着蓝色长衫，服饰上隐约浮现精致的符文和经文暗纹，周身环绕微弱的弥散金色光粒，气质儒雅中透着宿命感…",
            "- **R3 乾隆皇帝**：`assets/keju_imperial_exam/R3_v2.jpg`",
            "  - 3D写实风格，男性，汉族，中年，身着清朝皇帝朝服，龙袍上金色龙纹在光影中若隐若现，头戴朝冠，面容威严，周身笼罩着帝王气场的金色光晕，明暗对比强烈，压迫感十足…",
            "",
            "### 场景",
            "- **L1 紫禁城太和殿广场（航拍视角）**：`assets/keju_imperial_exam/L1_v2.jpg`",
            "- **L2 江南贡院号舍（内部）**：`assets/keju_imperial_exam/L2_v2.jpg`",
            "- **L3 京城街道与三元坊**：`assets/keju_imperial_exam/L3_v2.jpg`",
            "- **L4 书房内景**：`assets/keju_imperial_exam/L4_v2.jpg`",
            "- **L5 殿试考场（太和殿内）**：`assets/keju_imperial_exam/L5_v2.jpg`",
            "",
            "### 道具",
            "- **P1 金榜**：`assets/keju_imperial_exam/P1_v2.jpg`",
            "- **P2 试卷**：`assets/keju_imperial_exam/P2_v2.jpg`",
            "- **P3 毛笔与砚台**：`assets/keju_imperial_exam/P3_v2.jpg`",
            "",
            "### BGM",
            "",
            "史诗管弦乐融合古琴与鼓，开篇低沉压抑，中段渐强如战场鼓点，高潮时铜管齐鸣震撼人心，结尾回归苍茫辽阔，弥散着宿命感",
            "",
            "## 小云雀任务页",
            "",
            "https://xyq.jianying.com/home?tab_name=integrated-agent&thread_id=skill_be7a4320-1031-44c3-a766-891d6c959f6f&agent_name=pippit_nest_agent",
            "",
            "> 参考图存储在平台沙箱内，API 未返回可下载 URL；请在任务页查看预览，或确认分镜后继续生成。",
            "> 本地 Seedance 生成使用 `image/` 目录参考图，命令：`python seedance/batch_i2v.py --shots all`",
            "",
        ]
    )
    return "\n".join(lines)


if __name__ == "__main__":
    shots = generate_shots()
    for s in shots:
        assert s["dur"] <= MAX_SHOT_SEC, s
    md = render_md(shots)
    OUT_MD.write_text(md, encoding="utf-8")
    print(f"Wrote {len(shots)} shots, {sum(s['dur'] for s in shots)}s -> {OUT_MD}")
