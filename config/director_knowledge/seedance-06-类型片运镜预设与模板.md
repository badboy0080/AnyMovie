# 类型片 · 运镜预设与 Prompt 模板

> 适配情节：剧情、产品、竖屏、风光、商业、动漫、音乐视频  
> 来源：Seedance 2.0 genre-guides + seedance-camera v5.0

## 1. 产品 / 电商

**目标**：干净、聚焦、高细节产品展示。

| 模板 | 示例要点 |
|------|---------|
| 360° 环绕 | 产品在大理石台面， smooth orbit， studio key + rim， macro DOF |
| 开箱 POV | 第一人称双手打开表盒，表盘 catching light， top-down |
|  macro 材质 | macro 滑过皮革纹理， warm soft light |

- **运镜**：orbit、slow push-in、static  
- **避免**：handheld、whip pan、背景杂乱  
- **I2V**：有产品图时 **只写运动**，不重述产品外观  

## 2. 生活 / 社交（竖屏 UGC）

**目标**：真实、 candid、像手机拍的。

| 模板 | 示例要点 |
|------|---------|
| 晨间厨房 | 阳光厨房做咖啡， handheld  phone POV， slight sway |
|  café 朋友 | 镜头放桌上略仰， steam  from cups， candid laugh |
|  beach run |  sunset beach run + dog， low tracking from behind |

- **运镜**：handheld、static、slow pan  
- **避免**：crane、dolly zoom  
- **词**：UGC、candid、authentic、phone footage  

## 3. 剧情 / 叙事（AnyMovie 主场景）

**目标**： cinematic storytelling、角色一致、情绪重量。

| 模板 | 示例要点 |
|------|---------|
|  suspense corridor | @角色  cautious walk dark corridor， flashlight beam， handheld follow behind |
|  romance bench |  two on park bench night， single streetlight key， static wide， let moment breathe |
|  noir intro |  woman at bar stirring drink， glance door， expression hardens， slow push-in face |

- **运镜**：slow push-in、pull-out、tracking、static  
- **避免**：一镜塞太多 plot；每镜 **一个 beat**  
- **角色**：每镜用 @Image / `<role>` 保持一致  

## 4. 音乐视频

**目标**：视觉动态、卡点。

- **运镜**：whip pan、snap zoom、fast tracking、orbit  
- **技巧**：中文「卡点」常比英文 beat-sync 有效  
- **注意**：口型 sync 仍实验性，重情绪不重精确 lip-sync  

## 5. 风光 / 旅行

**目标**：环境为主角。

- **运镜**：slow aerial pullback、slow pan、static wide  
- **Specify**：golden hour、stormy、overcast  
- **避免**：多余主体、handheld  

## 6. 商业 / 品牌

- **运镜**：tracking、crane up、slow push-in  
- **避免**： real brand logo/name； shaky handheld  
- **写 feeling**：luxurious / rugged / innovative  

## 7. 动漫 / 艺术

- **运镜**：dynamic low-angle、fast push-in、whip pan  
- **避免**： overly subtle slow moves unless intentional  

---

## 与 AnyMovie cinematic_presets 映射提示

| Seedance 推荐 | 可映射 preset move_id 示例 |
|--------------|---------------------------|
| slow push-in | slow_push, dolly_push |
| pull-out | slow_pull, dolly_pull |
| tracking | tracking, follow, gimbal_track |
| handheld | handheld |
| orbit | orbit, orbit_full |
| static | locked |
| whip pan | whip |
| crane | crane |

规划时 **move_id 只能选一个**， angle 负责仰俯。
