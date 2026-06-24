# 反空话 · 可测量描述

> 适配情节：提示词质检、导演 Agent reasoning、避免「电影感」堆词  
> 来源：Seedance 2.0 seedance-antislop v5.0

## 一句话测试

> **「摄像机、测光表或秒表能量出来吗？」**  
> 能 → 保留；不能 → 删掉或换成可观察描述。

| 词 | 可测量？ | 结论 |
|----|---------|------|
| cinematic 电影感 | 否 | ❌ 删除或分解 |
| 45° key light camera-left | 是 | ✅ 保留 |
| stunning 震撼 | 否 | ❌ 删除 |
| slow push-in over 6s | 是 | ✅ 保留 |
| epic 史诗 | 否 | ❌ 分解为景别+人数+运镜 |
| 8K ultra-real | 否 | ❌ 换成稳定曝光、干净边缘 |

## 黑名单（见到就删）

**空洞褒义词**： stunning, breathtaking, amazing, beautiful, epic, cinematic, immersive …

**质量断言**： masterpiece, award-winning, 8K, hyper-detailed …

**AI 废话**： certainly, here is, masterfully crafted …

**中文空话**： 美丽的、震撼的、史诗级的、超高质量的、电影感十足的、令人叹为观止的

## 替换模式

| ❌ 空话 | ✅ 可测量替换 |
|--------|-------------|
| cinematic lighting | 单硬主光 45° 左前，琥珀色，右侧深阴影无补光 |
| cinematic shot | 8 秒从中景 slow push 至特写，浅景深 |
| epic battle | 大远景， muddy plain 200 人 clash， handheld  low angle， impact 处 0.3× slow-mo |
| dramatic lighting | 硬主光 60° 顶左，光比 1:8，无 bounce |
| 美丽的 sunset | 日落后 5 分钟，金红地平线，3200K 逆光，树线剪影 |

## 导演三定律

1. **量变择优**：多生成几版选最好的，不要追求一条完美 prompt  
2. **一镜一动作**：竞争动词造成 chaos  
3. **信息前置**：前 20 个 token 不要形容词，放主体/场景/动作

## 正面约束（无 negative prompt）

Seedance **不支持** negative prompt。用正面约束代替：

❌ `--no watermark, blurry`  
✅ `clean background, no overlaid text, stable hand positions, crisp edges`

## AnyMovie 检查清单

生成/保存分镜前扫描：

- [ ] 无「电影感/震撼/史诗/8K」  
- [ ] 运镜只写一条主 move  
- [ ] 有具体速度、景别、情绪目的  
- [ ] I2V 未重复参考图已有外观  
- [ ] continuity 句可观察（「推近面板特写」而非「很酷地过渡」）
