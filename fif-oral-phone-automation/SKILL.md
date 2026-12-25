---
name: fif-oral-phone-automation
description: 用 USB ADB 操控安卓手机上的 FiF口语（学生）App 自动完成口语朗读：从当前 UI 取题，生成每条音频，通过电脑扬声器播放、手机麦克风录音，逐题提交并核对评分与上传状态。覆盖整段朗读、情景词汇（中文释义回忆英文）、重点表达（逐条英文）与分角色对话；包含免 ADB 二进制的最小 wire 客户端、跨分辨率 UI 定位、GPT-SoVITS/Windows Zira 合成与上传失败排查。
whenToUse: 用户要在已授权安卓手机上自动完成 FiF口语 学生版 App 的跟读/朗读练习（如晨读、开学见面、情景词汇、重点表达、情景实战），或复用 FiF 屏幕取题→TTS→扬声器→手机麦克风→评分的流程；排查“提交了但没分数”“没声音”“录音倒计时空转”“音频文件上传失败”时使用。
metadata:
  version: "1.1.0"
  display_name: "FiF口语 · 手机自动朗读"
---

# FiF口语 · 手机自动朗读

用一台已授权的安卓手机（实测 Android 16 的 1264×2780 屏与 Android 9 的 1080×1920 屏两类机型）和一台 Windows 电脑，自动完成 FiF口语学生版的口语练习。核心流程：

**读当前 UI → 取当前题目的真实文本 → 每条单独合成 → 电脑扬声器播放 → 手机麦克风录音 → 点真正可点的波形结束录音 → 看评分并确认“已入库”**。

> 1.1.0（2026-12-25）：修「换题就没声音」（填空版匹配 / 只看可见 `tv_content` / 等 `av_anim` / 换角色 reset `done`，详见 workflow-and-traps §9），新增离线自检 `scripts/selftest_parsing.py`。

> 只操作拥有者明确授权的账号和任务。FiF 的教师任务详情写有“请认真独立完成，否则将按作弊处理”，是否继续以用户明确授权为准。不要处理登录密码、支付或验证码。

## 先读这些文件

- `references/workflow-and-traps.md` — 路线、题型识别、UI 节点、按钮陷阱、判分验证。
- `references/field-notes.md` — 本轮实测的完整数字、成功/失败路径、上传故障证据。
- `references/research.md` — 网上找过的 FiF 自动化项目与可借鉴点。

脚本在 `scripts/`。只依赖 Windows 自带 Python 3.9+ 与标准库；GPT-SoVITS 是可选后端，Windows 自带的 Microsoft Zira 可作英文音色。所有命令建议先设 `$env:PYTHONIOENCODING='utf-8'`。

## 0. 连接与设备

脚本自带的 `adb_client.py` 是**最小 ADB wire 客户端**：直接连本机已运行的 ADB server `127.0.0.1:5037`，不依赖 PATH 上的 adb.exe，也不会重启服务。若 5037 没服务，先用真正的 platform-tools `adb start-server`。

```powershell
Set-Location "$env:DSH_HOME\skills\fif-oral-phone-automation\scripts"
python adb_client.py devices                 # 看在线序列号与状态
$env:FIF_SERIAL = "<在线设备的序列号>"        # 多台手机时必须设置
python adb_client.py screenshot ..\..\..\work\screen.png
```

`FIF_SERIAL`（或 `ANDROID_SERIAL`）优先；只连一台 `device` 时自动选中。ADB 掉线时先让用户重新插 USB，不要空转重试。

在新手机上若首次挑战弹了系统录音权限，直接授权而不是接弹窗：

```powershell
python adb_client.py shell "pm grant com.fifedu.tsdx android.permission.RECORD_AUDIO"
python adb_client.py shell "dumpsys package com.fifedu.tsdx | grep RECORD_AUDIO | head -2"
```

核实 `granted=true`。**权限没授时挑战会在倒计时后空转直至退回课程列表**。

## 1. 取题与页面路线

- 包名：`com.fifedu.tsdx`（FiF口语·学生，实测 6.7.4；所有 UI 都从 `uiautomator dump --compressed` 读，不依赖固定坐标）。
- 页面/Activity：`MainActivity` → `TaskDetailActivity` → `UnitLevelListAcitivty`（拼写如此）→ `LessonStudyActivity` → `LessonChallengeActivity` → `CommonReportActivity`。
- 常用入口：首页“教学任务 / 晨读（一）二阶段” → 任务详情；任务内容 12 门 = 5 个“教师题库”段落（11–15）+ 7 个“校园生活”主题课。
- **任何列表都要滚动收集**：`uiautomator` 只给当前视口；每次滑动后把 `resource-id` 为 `com.fifedu.tsdx:id/tv_content` 的文本累计去重，直到无新增。情景词汇的 `ll_content` 容器里成对出现 `tv_content`（英文）和 `tv_trans`（中文）。
- 所有“点按钮”都用 UI 自动定位（`fif_ui.tap_text`、`clickable_nodes` 或按 resource-id），不要抄旧手机的像素坐标；实测屏幕：1264×2780 与 Override 1080×1920 两种。

快速看屏幕：

```powershell
python -c "import fif_ui as ui; print(ui.visible_texts(ui.get_xml())[:30])"
```

## 2. 先认题型，再选驱动

| UI 特征 | 题型 | 录音方式 | 用哪个函数 |
|---|---|---|---|
| 页面写“请听原音，跟读段落/句子”，一个 `tv_content` 可能是整段 | 段落/句子整段 | 一个倒计时内**一次录完整段** | `fif_runner.run_read_challenge(out_dir)` |
| “请听原音，跟读单词”，挑战中**只显示中文释义**（第一行深色=当前，第二行灰色=预告） | 情景词汇 | **一词一次录音**；需要用释义映射回英文 | `fif_sequential.run_sequential(..., definitions=[...])` |
| “重点表达”，挑战中是英文短语（第一行当前，第二行灰色是下一个） | 短语 | **一条一次录音** | `fif_sequential.run_sequential(..., definitions=None)`；用每项英文匹配当前第一行 |
| “请听对话范例，并跟读句子”“注意学习高亮的表达”，整句对话或 `____(中文提示)` 的填空版 | 对话/角色扮演（含情景实战） | **每句单独一次录音**，先读完一个角色的全部，再换另一个角色；绝不能拼成一段 | `fif_roleplay.run_dialogue_all(...)` |

### 2.1 整段朗读：`fif_runner`

`fif_runner.run_read_challenge(out_dir)` 会从 `LessonStudyActivity` 的 `tv_content` 取句（多句块可拆），逐句合成、在句间加静音拼接为一个 WAV，点“挑战”，等录音态后播一次、点波形结束。实测整段可以正常通过。

注意：不同段的计时/句数不同；先读页面标题确认是“请听原音，跟读段落”。

### 2.2 逐项题：`fif_sequential`

先准备 `items`（英文原文，按页面顺序）和一一对应的 `audio_paths`。若挑战只显示中文，再传同序的 `definitions`：

```python
from fif_sequential import run_sequential
r = run_sequential("work/vocab_run", items=words, audio_paths=wavs, definitions=meanings)
```

- **只匹配当前第一行**。第二行灰色是下一题预告，不能因为屏幕里同时出现两条就提前播下一条。
- 完成当前录音点掉后，UI 需要几秒才刷新。旧内容还在时，函数会等待而不是再播。
- 驱动只读**屏幕内可见**的 `tv_content`（`ui.visible_content_texts`）：长对话题里上一句可能残留在 XML 顶端只剩 16px，`ui.content_texts(xml)[0]` 会认错题。`definitions` 模式下要把 practice 页的 `(tv_content, tv_trans)` 全表抓好；按当前中文释义 `definitions.index(current_def)` 找英文。**先 assert definitions 非空且逐字一致**——空表/全半角差异同样会表现为“没声音、一直等”。测试机 B 实测词表 7 个：`definitely, sculpture, hands-on, dorm, bulletin board, craft, polish`。

### 2.3 对话：`fif_roleplay.run_dialogue_all`

“开学见面”13 句对话和“情景实战”的**填空版**（句子被挖空成 `____...____(中文提示)`）都用 `run_dialogue_all`：每句单独录音，先一个角色再另一个角色，绝不能拼成一段。

```python
run_dialogue_all(out, sentence_dir=..., all_sentences=sentences,
                 translations=trans)   # translations 可选：练习页中文翻译，同序
```

- 驱动**按当前屏幕最上方的可见 `tv_content` 内容匹配**到 `all_sentences`（不再依赖写死的 `order_0_based`；该参数只为兼容保留）。各关的角色顺序并不同，实测“沟通组织派对”第一轮是 1,3,0,5,7,9。
- 填空句用 `bubble_match_score`：去中文括号提示与下划线后，英文骨架是原句的词子序列，并用「空位数 + 固定词数 ≈ 原句词数」打破 “Go ____ ____!” 的歧义；直/弯引号已归一。
- 全挖空的 `____?(喂？)` 没有英文骨架，需要给 `translations`（practice 页的 `tv_trans`，同序）按中文提示匹配。
- 看到「交换角色」会重置 `done`：换角色后 App 可能重新显示第一轮做过的句子（如 “Hello?”）。
- 正确做法：每出现一个录音界面，**只播当前那一句**，等 `点击波纹结束录音` 文本**和可点击 `av_anim`** 同时出现后播放该句、等 0.55 秒，再点一次 `ui.tap_wave_finish(xml)`，下一界面继续。
- **绝不能一次连续播放 13 句**。用户曾明确纠正：“对话，得分开播放”“读完一个角色之后读另一个角色”。
- **不要点“点击跳过”**：原音提示会自然播完并自动进录音。手点跳过很容易在页面切换瞬间落在新出现的波形上，把该轮提前结束（我们曾因此漏了第 10 句和第 1 句）。
- 不要靠气泡颜色/宽度猜当前句；用实时文本匹配。每一轮结束都要点 `ui.tap_wave_finish(xml)`（见下节）。

## 3. 录音按钮与状态机（最关键）

1. 点屏幕右下“挑战”（无固定坐标，`ui.tap_text(xml,"挑战")`）。
2. 出现“录音倒计时”只是过渡；**真正录音态**由 `点击波纹结束录音` 文本和可点击的 `com.fifedu.tsdx:id/av_anim` 同时出现判定。
3. 对话题可能先显示 `点击跳过` 的原音提示。**不点它**，等它自动进录音态。
4. 播完当前段后稍等约 0.5–0.8 秒，再点 `ui.tap_wave_finish(xml)`：它是按当前 XML 找 `av_anim` 的中心并 tap。
   - **不要点“点击波纹结束录音”的文字**！测试机 B 上文字节点 `[396,1848][684,1897]` 不可点击，点了不结束；真正可点的是 `ImageView` `av_anim` `[0,1590][1080,1830]`。
   - 测试机 A 旧位置约 `(632,2670)`，测试机 B 约 `(540,1710)`；始终用实时 bounds。
5. 点完后不要连点/抢点。界面会在约 1–5 秒后切下一题；此期间重复点会很可能会打到**下一个录音态**的波形，提前截断下一题。
6. 到了 `tv_aiScore`/`tv_fy`/`tv_lld`/`tv_wzd` 的报告页就读分数；**还要读 `tv_report_status`**。

## 4. 合成与播放

### Microsoft Zira（推荐的新任务默认）

实测对单词最稳：Windows 自带 `Microsoft Zira Desktop`（en-US）本身在 `System.Speech` 可用；本次 GPT-SoVITS 对 `dorm`/`craft` 被讯飞判成“乱说”后，换 Zira 并重录同类 7 词从 **53 → 75**；重点表达 12 条用 Zira 得到 **90**（虽然后面因为服务端上传故障没入库）。

```powershell
@('drama club','chorus','sign language club') | ConvertTo-Json | Set-Content -Encoding UTF8 texts.json
powershell -NoProfile -File scripts\zira_tts.ps1 -TextJson texts.json -OutDir ..\..\work\zira -Prefix phrase
```

`zira_tts.ps1` 输出 16 kHz 单声道 WAV，命名 `<Prefix>_01.wav`…。对 `hands-on` 可写 `hands on`；每条加句号/正常标点。`fif_roleplay` 的 `make_turn_audio` 已支持 16k 与 32k 两种采样率，因此无需统一音频格式。

### GPT-SoVITS（用户指定声音时）

- 本地 API：`runtime\python.exe -I api_v2.py -a 127.0.0.1 -p 9880`，在 TTS 项目根目录启动。默认 `tts_client.py` 使用 `127.0.0.1:9880/tts`。
- 可用环境变量覆盖：`FIF_TTS_ROOT`、`FIF_TTS_REF_AUDIO`、`FIF_TTS_REF_TEXT`、`FIF_TTS_URL`。脚本不内置模型路径、参考音频或参考文字，请按自己的 GPT-SoVITS 目录设置这些环境变量。
- 调 `tts_client.synthesize(text, wav, speed_factor=0.92, text_split_method="cut0")`。实测 32k mono、约 1–4 秒/句。整段拼接：`fif_runner.synthesize_passage(sentences, out_dir)`。
- **已知短板**：中文口音模型对孤立单音节词不稳。`dorm` 被拒（19）、`craft` 被拒（42），Whisper 也听成 “Do it / Croft”。不要把 `is_rejected=true` 当作自己流程失败；换 Zira/母语 TTS 或改练别的词。
- 不要硬套“全部用 GPT-SoVITS”。按用户最新授权，新任务可直接用 Windows Zira；若用户要求指定音色，保留 Zira 作为不及格词的备选。

默认 Windows 扬声器（实测 Realtek）播放即可；一次只播放一条，等 `winsound.PlaySound` 返回后再等待尾音。手机麦克风在近场可以录到，后台音量当时约 0.82；不需要改系统音量。`pycaw` / `sounddevice` 仅是环境探测用，本 skill 的运行不依赖它们。

## 5. 评分与“真的入账”

`fif_runner.parse_report(xml)` 返回 `score/pronunciation/fluency/completeness/status/headline/lesson/...`，并会把 `ok` 定义为：

**`uploaded`（`tv_report_status` 含“成功”且不含“上传失败”）且 `score >= 60`**。

- 用户约定：**60 分就过，不重复刷**；<60 才重试。已有 ≥60 的关先读当前界面，别重录。
- “挑战成功！”只是题面评分，不等于入库。必须看顶部状态：`报告上传成功` 才是真的保存；`音频文件上传失败` 时即使显示 90 也**不能**当成已通过。
- 离开报告页后，回到 `UnitLevelListAcitivty` 看该关是否出现分数；任务详情看总进度是否变化（实测入库后课程行出现分数、任务总进度上升）。
- 高分但上传失败时，点“提交”/选“上传”、返回时选“上传”均无效（见 field notes）。不要消耗大量重试，记录为服务端阻塞，继续做不依赖该故障的其他关。

## 6. 常见故障速查

| 现象 | 原因与处理 |
|---|---|
| “没声音”、倒计时空转 | 看是否有系统录音权限弹窗；`pm grant ... RECORD_AUDIO`；确认 `av_anim` 点到了。 |
| 挑战到时间自己退回列表 | UI 没进真正录音态，或没点中波纹（文字不是按钮）。重新进页面。 |
| 少了一轮/出现空白录音 | 点击“跳过”或连续点导致抢占下一轮；改为等提示自然结束、每次只点一次 `av_anim`。 |
| 单词提示只有中文、驱动一直不播 | 要 `definitions` 映射；不是把英文去 `tv_content` 里找。 |
| 重点表达界面是老英文，为什么定义模式不匹配 | 它直接显示英文，调用 `run_sequential` 不传 `definitions`；只读当前第一行。 |
| 词识别成 “Do it / Croft”/`is_rejected=true` | TTS 口音；换 Zira（母语英语）或调整文本/语速。 |
| 换题/新开一关后“没声音”、停在录音倒计时空等 | 不是音量：新题型文本没匹配上，驱动在 `WAIT_RECORDING_TARGET` 空等。见 workflow-and-traps §9。已修：填空版匹配、只读可见 `tv_content`、等 `av_anim`、交换角色重置 `done`；也检查 `definitions` 是否为空或有全半角差异。 |
| `device '...' not found` | USB 掉线；停脚本、让用户重插并确认；不要死循环。 |
| `音频文件上传失败` | 见 field notes：`oss-upload.kyxl.fifedu.com` 已 NXDOMAIN，旧 IP `49.7.22.25` 返回 404 NoSuchBucket。服务端问题，本地成绩不入库。 |
| WiFi 在多个 SSID 间跳 | 等用户固定网络；测试机 B 曾弹 “当前WLAN不可上网，是否继续”；稳定后再开挑战。 |
| uiautomator dump “Broken pipe” | 偶发；`get_xml()` 会删除旧 XML 后重试。恢复后仍可用。 |
| 上一轮后台脚本还在跑 | 先看 job_list / 停止；用同一台手机不要并行两个 driver。 |

## 7. 文件地图

- `scripts/adb_client.py` — ADB wire（host:transport、shell、exec screenshot、pull/push、tap/swipe/key、UI dump）。
- `scripts/fif_ui.py` — XML 解析、当前可访问文本、点击祖先/标题/资源、wave stop、压缩 UI dump。
- `scripts/fif_runner.py` — 整段题 driver + report 解析 + TTS passage 拼接。
- `scripts/fif_sequential.py` — 逐词/逐短语 driver（支持 definitions 或 英文 items）。
- `scripts/fif_roleplay.py` — 对话/情景实战 driver（整句 + 填空版；内容匹配，换角色重置 done，可传 translations）。
- `scripts/tts_client.py` — GPT-SoVITS API v2 客户端（环境变量可配）。
- `scripts/zira_tts.ps1` — Windows 自带英文 Zira 批量合成。
- `scripts/selftest_parsing.py` — 离线自检（可见性过滤、av_anim 就绪、cloze 匹配、中文提示兜底）。

最后：**每次动手前读当前界面，先确认当前是练习还是挑战、此题是哪种录音粒度、有没有已及格**。这些比任何固定坐标/固定稿子可靠。
