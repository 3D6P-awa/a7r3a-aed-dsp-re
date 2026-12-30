# A7R3A 免代码可调参数候选清单（属性写入，非二进制补丁）

> 2026-11-21 · 来源：n15 固件 PARAMID_/BKID_ 字符串实证
> 机制：Jiritsu 属性读写（writeBackup / adjust control 0x603），A7C2 工具已验证此机制可行
> ⚠️ 重要：以下是**候选**，每个都需"先读当前值→确认可写→小范围测试效果"，不是已确认的解锁项

---

## 🔊 声音类（电子快门声音的新希望）

| 参数 | 含义 | 潜力 |
|---|---|---|
| **PARAMID_SYSTEMSOUND_FORCED_ON** | **强制系统声音开启** | ⭐ 可能绕过静音快门的声音抑制——若可写，电子快门声音或仅需属性翻转，无需代码注入 |
| PARAMID_SYSTEMSOUND_ON | 系统声音开关 | 声音总开关 |
| PARAMID_SOUNDID | 声音 ID 选择 | 选择播放哪个声音 |
| PARAMID_CUSTOM_BEEP_LIST | 自定义 beep 列表 | 自定义声音映射 |
| PARAMID_EXT_FLASH_BEEP* | 闪光 beep | 闪光提示音 |

> 注：PARAMID_SYSTEMSOUND_FORCED_ON 的存在说明固件有"强制发声"逻辑。需验证：它是否影响电子快门、是否可写、写入后是否真发声。**这是电子快门声音最现实的免代码路径，但必须实测确认，不能想当然。**

## 🎯 AF / 追踪 / 识别类（用户核心诉求）

| 参数 | 含义 | 潜力 |
|---|---|---|
| **PARAMID_STILL_AF_SENSIBILITY** (_SET) | 照片 AF 灵敏度 | 追踪灵敏度，可能超菜单范围 |
| PARAMID_STILL_AE_TRACKING_SENSIBILITY (_SET) | AE 追踪灵敏度 | 测光追踪 |
| PARAMID_DATA_MOVIE_AF_SENSIBILITY | 视频 AF 灵敏度 | 视频追踪 |
| PARAMID_DATA_OBJECT_TRACKING_MODE | 对象追踪模式 | 追踪行为 |
| PARAMID_DATA_FACE_PRIORITY_TRACKING_MODE | 人脸优先追踪 | 人脸追踪优先级 |
| PARAMID_DATA_AF_AREA_DEFINITION_TRACKING_MODE | 追踪区域定义 | 追踪区域 |
| **PARAMID_EXC_FACE_RECOGNITION_RESTRICTION** | **人脸识别限制** | ⭐ 可能解除识别限制 |
| **PARAMID_FACE_DETECTION_REGARDLESS_OF_MENU_MODE** | **无视菜单模式的人脸检测** | ⭐ 强制人脸检测 |
| PARAMID_RECOGNITION_FACTOR_IN_4K | 4K 识别因子 | 4K 下识别行为 |
| PARAMID_DATA_ANIMAL_EYE_FRAME_MODE | 动物眼框模式 | 动物眼 AF |
| PARAMID_DATA_AF_DRIVE_SPEED | AF 驱动速度 | 对焦马达速度 |
| PARAMID_DATA_AF_RANGE_LIMIT_MODE | AF 范围限制 | 对焦范围 |
| PARAMID_DATA_AF_ADJUST_VALUE_* | AF 微调值（广角/长焦×中心/四角） | ⚠️ 校准级，慎碰 |

> 注：这些调的是 AF"行为参数"，不是底层识别算法精度。可能改善追踪体验，但不会带来代际识别能力提升。

## 📷 快门类

| 参数 | 含义 |
|---|---|
| PARAMID_DATA_SILENT_SHUTTER_MODE / PARAMID_SILENT_SHUTTER_MODE (_SET) | 静音快门模式 |
| PARAMID_EXC_CONF_SILENT_SHUTTER_BURST | 静音快门连拍配置 |
| PARAMID_DATA_FRONT_E_SHUTTER_MODE | 前帘电子快门模式 |
| PARAMID_EXC_CONF_ELEC_SHUTTER_STROBE_RESTRICTION | 电子快门闪光限制 |
| PARAMID_DATA_SHUTTER_TYPE / PARAMID_SHUTTER_TYPE | 快门类型 |

## 🎚️ ISO / 录制限制类

| 参数 | 含义 | 潜力 |
|---|---|---|
| **PARAMID_DATA_ISO_MENU_STD_RANGE_MAX / MIN** | ISO 菜单标准范围上下限 | ⭐ 可能扩展 ISO 范围 |
| PARAMID_EXC_ISO_SPEED_RATE_MENU_STD_RANGE_MAX | ISO 速率菜单上限 | ISO 扩展 |
| PARAMID_EXC_CONF_MOVIE_MAX_ISO / MIN_ISO | 视频最大/最小 ISO | 视频 ISO 范围 |
| PARAMID_EXC_CONF_MOVIE_MAX_AVAILABLE | 视频最大可用 | 视频限制 |
| PARAMID_EXC_CONF_PP_MIN_ISO_*（各 gamma） | 各 PictureProfile 最低 ISO | S-Log/HLG 最低 ISO |
| PARAMID_DATA_SHUTTER_SPEED_LOW_LIMIT / PARAMID_SHUT_LOW_LIMIT | 快门速度下限 | 快门范围 |
| PARAMID_SHSMOVIE_BUFF_MAX_SEC / MSEC | S&Q 缓冲最大时长 | 慢动作缓冲 |

---

## 机制与验证流程

**机制**（A7C2 已验证）：
- 读：`readBackup(id)` / adjust control 0x603 code 1
- 写：`writeBackup(id, data)` / adjust control 0x603 code 2
- 保存：`saveBackup` / 0x603 code 3
- 参数名→数字 ID 映射在固件二进制中（需 Ghidra 或运行时探测获取）

**每个候选的验证步骤**（务必遵守）：
1. 找到参数的数字 ID（NAME→ID 映射）
2. **只读**当前值（readBackup）
3. 确认可写性（_SET 后缀通常可写，_ACT/_STATUS 通常只读）
4. 备份当前设置（n2 已有完整备份）
5. 小范围改一个值 → 观察效果 → 冷启动验证
6. 无效或异常 → 立即写回原值

## 诚实边界

- ✅ 机制可行（属性写入，A7C2 先例，无需二进制补丁）
- ✅ 参数存在（固件字符串实证）
- ⚠️ **每个参数的实际效果未验证**——尤其 SYSTEMSOUND_FORCED_ON 是否真能让电子快门发声，必须实测
- ⚠️ 参数名→数字 ID 映射尚未获取（下一步工作）
- ❌ 不保证任何参数一定产生预期效果；之前电子快门声音的过度声明已纠正，这次以实测为准

## 优先级建议

1. **PARAMID_SYSTEMSOUND_FORCED_ON**（电子快门声音免代码路径，最值得一试）
2. **PARAMID_STILL_AF_SENSIBILITY** + 追踪灵敏度组（AF 体验调优）
3. **PARAMID_EXC_FACE_RECOGNITION_RESTRICTION** / FACE_DETECTION_REGARDLESS_OF_MENU_MODE（识别限制）
4. **PARAMID_DATA_ISO_MENU_STD_RANGE_MAX/MIN**（ISO 扩展）
