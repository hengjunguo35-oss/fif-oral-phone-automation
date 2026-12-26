# FiF 口语手机自动化：页面、状态机与排错细节

## 1. 路线图

1. 首页 `MainActivity` 点“晨读（一）二阶段” → `TaskDetailActivity`。
2. 向下滑到“校园生活”7 门主题课，点 `开学见面` → `UnitLevelListAcitivty`。该课有 4 个关卡：`开学见面`（视频/讲解/练习/挑战）、`情景词汇`（讲解/练习/挑战）、`重点表达`（练习/挑战）、`情景实战`（练习/挑战）。
3. 点某一关的**行** → `LessonStudyActivity`。如果不在“练习”，用 `ui.tap_text(xml,"练习",exact=True)` 切换到练习。`请听原音`、`请听对话范例` 等文字只有在“练习”页才有。
4. 读完练习页（需要滚动时滚动收集）→ 点底部固定“挑战” → `LessonChallengeActivity` → 倒计时 → 真正录音态 → 完成后 `CommonReportActivity`。
5. 点返回可回 `UnitLevelListAcitivty`；读关卡分数与任务总进度。若报告上传失败，返回会弹“报告上传中，确定要退出？退出 / 上传”。
6. 任务详情顶部的总进度会在成绩入库后上升；以此判断是否入库。通过后课程行会显示分数。已 ≥60 的关无需重做。

任务内容 12 门（`课程数(12)`）

- 5 门“教师题库”：`11`、`12 Goodbye and good luck`、`13 The Greenwood Boys`、`14 Do you speak English?`、`15 Good news`。这些是段落跟读；题号标题可能就是 `11`。初始最高分看到 68 / 67 / 95 / 94 / 93（都属于 ≥60，未重做）。
- 7 门“校园生活”：`开学见面`、`克服社交焦虑`、`校园活动速成`、`沟通组织派对`、`派对社交技巧`、`辩论社团`、`闲聊专业`。本轮只推进了 `开学见面` 的 4 个子关中的前 2 个半（见 field notes）。

## 2. 从 UI 取题

### 读取

```python
import fif_ui as ui
xml = ui.get_xml()                 # uiautomator dump --compressed，失败自动重试
texts = ui.visible_texts(xml)       # [(bounds, label), ...] 当前屏幕可见
body = ui.content_texts(xml)        # 可见的 tv_content 文本（去重）
```

短列表/整段题：`ui.content_texts(xml)`。长列表要滚动：

```python
seen = []
while True:
    c = ui.content_texts(xml)
    new = [v for v in c if v not in seen]
    if not new and seen: break
    seen += new
    adb.swipe(adb.DEFAULT_SERIAL, 540, 1500, 540, 450, 500); time.sleep(.8)
    xml = ui.get_xml()
```

滑动手势必须按**当前屏幕尺寸**算：1080×1920 用 (540,1500)→(540,450)；1264×2780 用 (600,2250)→(600,650)。不存在通用固定 y。

### 练习页的 `ll_content`

在“情景词汇”练习页，一个 `com.fifedu.tsdx:id/ll_content` 容器里是：

- `com.fifedu.tsdx:id/tv_content` = 英文词
- `com.fifedu.tsdx:id/tv_trans` = 中文释义

必须把这两个成对解析出来。挑战页的同样 `tv_content` 里**只有中文释义**。因此：

```python
pairs = [...]
items = [p["word"] for p in pairs]
definitions = [p["meaning"] for p in pairs]
run_sequential(out, items=items, audio_paths=wavs, definitions=definitions)
```

“重点表达”练习页、挑战页都是英文短语本身。所以调用相同函数时**不要传 definitions**；函数会拿当前第一行英文去 `items.index(current)`。

### 当前/预告高亮

- 情景词汇挑战的屏幕：第一行深色大字 = 当前中文释义；第二行灰色小字 = 下一个词的释义。只看第一行。
- 重点表达挑战：第一行当前英文，第二行灰色是下一短语。只看第一行。
- 对话挑战：当前气泡（浅/蓝）和下一句灰色都可能在屏幕里。不要按颜色/坐标猜。用已核实的角色顺序 `[1,3,5,7,9,11,0,2,4,6,8,10,12]`。

### 不固定坐标的点击

```python
ui.tap_text(xml, "挑战")                 # 文本找到后找可点击祖先
ui.clickable_nodes(xml)                  # [(node, joined_texts), ...] 找具体行
ui.tap_wave_finish(xml)                  # 找 resource-id 以 :id/av_anim 结尾的控件中心
```

不要用 `ui.tap_label_center("点击波纹结束录音")` 来结束录音：该文字节点**不可点击**。旧测试机 A 我们碰巧用 (632,2670) 点中了波形；测试机 B 若点文字中心 (540,1872) 毫无反应，倒计时继续。

## 3. 三个录音状态的区别

| 屏幕文字 | 含义 | 动作 |
|---|---|---|
| `录音倒计时 N 秒` + 无 `点击波纹结束录音` | 倒计时3秒，还没录音 | 等 |
| `点击跳过` + 可能上方显示对话/原音 | 原音提示/过渡 | **不点**，等自动进入录音态 |
| `点击波纹结束录音` + `av_anim` clickable + 秒数约176+ | 麦克风在录 | 快照→播一条→等0.55s→点 `av_anim` 一次 |
| `AI评分` / `tv_aiScore` | 报告页 | 解析并检查 `tv_report_status` |

### 何时不算“正在录”

`录音倒计时` 字样也会在倒计时 3 秒时出现，且 `tv_countdown_num` 可能是空字符串。必须同时看到 `点击波纹结束录音`（最好还有 clickable `av_anim`）才算真正录音。

### 点完后的正确等待

`adb.tap` 只是发事件，不保证界面马上换。正确流程：

1. `ui.tap_wave_finish(xml)` 一次。
2. sleep 0.45s，再 `ui.get_xml()`。
3. 若还是旧录音画面（第一行仍是刚完成的项），继续等，不能再播/不能再点。
4. 等到第一行文本变成下一项 (definitions/items) 或 `点击波纹结束录音` 消失、出现新的录音提示，才执行下一轮。
5. 如果等太久（例如 10 秒还在旧画面），先检查是不是 `av_anim` 点击没生效；不要盲目连点（会截断新轮）。

## 4. 正确/错误操作对照（本轮真实遇到）

| 错误做法 | 后果 | 正确做法 |
|---|---|---|
| 把 13 句对白拼一个 WAV 整段播放 | 不符合挑战题意；用户指出“对话得分开播放” | 一次只播一个回答，一轮一次录音 |
| 在 `点击跳过` 出现时手点它 | 界面切换瞬间第二次点会落到新出现的 `av_anim`，该轮提前结束；漏第 10 句/第 1 句 | 完全不点，等提示音自然结束自动进录音 |
| 测试机 A 旧坐标 `(632,2670)` 用在测试机 B 1080×1920 | y 2670 超出屏幕 | 从当前 XML 找 `av_anim` 中心 `(540,1710)` |
| 点“点击波纹结束录音”文字中心结束 | 测试机 B 文字 `TextView` 不可点击，倒计时空转 | 点 `av_anim`（ImageView） |
| 中文释义题在 `tv_content` 里找英文 | 找不到、驱动永不播 | 维护 `definitions`，按中文找词 |
| 把第二行灰色预告当当前句 | 提前/重复播错词 | 只读第一行/当前活动项 |
| 只看 `挑战成功!` 就以为过了 | 上传失败时即使高分也不入库 | 读 `tv_report_status`，返回列表确认分数 |
| 没授 RECORD_AUDIO 就开始挑战 | 弹权限框，倒计时结束后回列表 | 提前 `pm grant com.fifedu.tsdx android.permission.RECORD_AUDIO` |
| 每次点击都相信，没看页面变化 | 网络/WiFi 弹窗时乱点 | 每次动作前 `ui.get_xml()`，确认当前页面再动 |

## 5. 合成词的问题与处理

GPT-SoVITS 中文音色在整段/多词句上表现不错，但单词题中：

- `dorm` 被拒（`is_rejected=true`、`except_info=28676`，讯飞“乱说”）
- `craft` 同样被拒
- `hands-on`、`definitely`、`polish` 得分偏低
- `bulletin board`80、`sculpture`约67

因此用 Windows `System.Speech` 的 `Microsoft Zira Desktop` 做英文词最稳；`zira_tts.ps1`可直接从 JSON 数组批量合成。一次性语音评测的 `read_word/read_sentence` 评分是 0–5，界面 `tv_aiScore` 约等于 `avg(total_score)*20`；总评 53 就是这么算出来的。结果 XML 在手机 `/sdcard/Android/data/com.fifedu.tsdx/files/download/result/0.xml...`，每个 `<rec_paper>` 下一个 `read_word` 或 `read_chapter`。要看 `is_rejected`、`except_info`、`total_score`。

2026-12-26：用 GPT-SoVITS v2ProPlus 中文音色重录一整关 13 句对话，总评 **51**（发音 35 / 流利度 66 / 完整度 83）未过；同题 Zira 79 分。该音色的英文发音分波动很大（此前也拿过对话 70、整段 91），不是“换音色就一定好”。GPT-SoVITS 的完整用法（启动 API、参考音频/文本、`gpt_sovits_tts.py`）见 SKILL.md §4。

## 6. 上传失败的确认与日志

结果页出现 `tv_report_status=音频文件上传失败` 时：

1. 即使 `tv_aiScore` 很高、`tv_info=挑战成功!`，也不要当通过。
2. 点右上 `tv_report_submit`（提交）一次；没有改变。
3. 按返回会弹 `报告上传中，确定要退出？`。点“上传”重试仍黑字 `音频文件上传失败`；点“退出”回 UnitLevelList，**该关没有分数**。
4. `adb logcat -d --pid $(pidof com.fifedu.tsdx)` 里看到：
   - `java.net.UnknownHostException: Unable to resolve host "oss-upload.kyxl.fifedu.com": No address associated with hostname`
5. 从电脑/阿里公共DNS（223.5.5.5）、1.1.1.1、114.114.114.114 查该域名都是 NXDOMAIN；`kyxl.fifedu.com` 本身正常（60.205.83.77）。手机上 `ping oss-upload.kyxl.fifedu.com` 也 unknown host。普通 `ping www.fifedu.com` 通不代表上传域可用。
6. **2026-12-25 深夜复测：TLS 层也坏了。** 把手机 Wi-Fi 临时改静态 IP、DNS1 指到电脑上的本地 DNS 代理，把这个域名答成历史 OSS IP `49.7.22.25`（该 IP 的 OSS 仍返回 403 `AccessDenied`，`HostId: oss-upload.kyxl.fifedu.com`，桶还在；早前 404 `NoSuchBucket` 的旧记录不适用了），并开关 Wi-Fi 清掉 DNS 负缓存后：App 不再报 UnknownHost，而是
   - `javax.net.ssl.SSLPeerUnverifiedException: Hostname oss-upload.kyxl.fifedu.com not verified`
   - 服务器证书 DN: `CN=cn-beijing.oss.aliyuncs.com`，SAN 是 `cn-beijing.oss.aliyuncs.com`、`*.cn-beijing.oss-console.aliyuncs.com` 等阿里云域名，**不含** `oss-upload.kyxl.fifedu.com`。
   → 除了 DNS 记录，**这个自定义域名的 HTTPS 证书绑定也没了/不匹配**。改 DNS 只能把错误推进到证书校验，仍然传不上去；这是 FiF 平台侧配置失效。**换语音引擎也没用**：2026-12-25/26 用 GPT-SoVITS 重新朗读，照样 `音频文件上传失败`。不要把它误判成“讯飞检测到机读”。
   - 这个静态 DNS 的改法只用于取证，**用完要恢复 DHCP**；不要当解法去折腾 DNS。
7. 先停止重试，向用户如实报告“应用服务端上传域失效，分数未入库”；不要伪称已过。其它不依赖该上传链路的关可继续，但也要逐次验证列表分数。

## 7. 设备与权限细节

- 测试机 A：Android 16，物理 1264×2780，曾正常登录。
- 测试机 B：Android 9，物理 1440×2560，`wm size` Override 1080×1920。换机后首次挑战缺 `RECORD_AUDIO`；`pm grant` 后正常。
- 需要打开/切换 FiF 时，**不要**用 `am start -n com.fifedu.tsdx/.ui.activity.MainActivity`：该 Activity 没有导出，shell 启动会 `SecurityException`。用桌面/“最近任务”手动切，或用其已导出的 `SplashActivity`（但可能到登录页，若锁定时不要尝试密码）。更安全的是让手机保持前台由 Agent 操作，不要 `am start` 乱重启。
- 白天/夜间屏幕超时/锁屏、支付宝/微信突然到前台：用户可能正在用手机。先看当前前台；不要操作支付/聊天。用户说继续后通过用户自己切回 FiF 或让其重新连接。
- 测试机 B 在切换 WiFi 时会弹“当前 WLAN 不可上网，是否继续使用此 WLAN?”/WLAN 列表，期间 Focus 会变；驱动没识别会干等。确认 Wi-Fi 稳定、`ping`可通后再重新进入。
- 进程可能长期运行，一次对话 13 轮约 4–5 分钟，词汇 7 条约1分钟。不要并行运行两个 driver；前一个中断先查 `job_list` 并停，否则两个脚本都会点屏。

## 8. 典型调用（Python）

在 `scripts/` 目录运行（或把目录加入 `sys.path`）：

```python
import json, time
from pathlib import Path
import adb_client as adb, fif_ui as ui, fif_sequential, fif_runner, fif_roleplay

# 逐词：中文释义 -> 英文（items 与 audio_paths 同序）
words = json.loads(Path("words.json").read_text(encoding="utf-8"))
meaning = json.loads(Path("meanings.json").read_text(encoding="utf-8"))
wavs = [Path("zira_words") / f"word_{i:02d}.wav" for i in range(1, 8)]
r = fif_sequential.run_sequential("work/vocab_run", items=words,
                                  audio_paths=wavs, definitions=meaning)
print(r["score"], r["status"], r["ok"])

# 对话 / 情景实战（含填空版）：每句单独录，按可见气泡内容匹配
# order_0_based 仅为兼容保留；translations 仅在 ____(喂？) 这类全挖空时可传
s = json.loads(Path("dialogue.json").read_text(encoding="utf-8"))
r = fif_roleplay.run_dialogue_all("work/dialogue_run", sentence_dir="work/zira_dialogue",
                                   all_sentences=s, translations=None)

# 整段朗读：out_dir 里会生成各句、full.wav、result.*
r = fif_runner.run_read_challenge("work/passage_run")
```

`run_*` 只在当前页面是 `LessonStudyActivity` 的练习/挑战入口时调用；不要把它们当“从首页全自动导航”函数。导航步骤要 Agent 按 UI 文字逐屏点击，因为课程列表位置与屏幕尺寸相关。

## 9. “换题就没声音”的五个已修根因（2026-12-25 实测）

用户看到的：每完成一关、新开另一关（或另一种题型）后电脑扬声器“没声音了”，屏幕一直停在录音倒计时直到超时。设备音量/`winsound` 都正常。**真因是新关卡第一题的屏幕文本没匹配上，驱动于是不播音；或者 `tap_wave_finish` 抛异常直接把脚本打死。** 已直接修到 canonical 脚本里：

1. **填空版情景实战**：`tv_content` 是 `It was wonderful! I ____ ____(跟我父母去度假了) . …`，不是整句原文。`fif_roleplay.bubble_match_score` 去掉括号中文与 `____` 后，检查英文骨架是原句的词子序列，并用「空位数 + 固定词数 ≈ 原句词数」打破 `Go ____ ____!` 的歧义（应选 `Go for it!`，不是含 go 的长句）。直/弯引号 `'`/`’` 已归一。
   - 完全挖空的句子（如 `____?(喂？)` → `Hello?`）没有英文骨架：给 `run_dialogue_all(..., translations=[practice 页同序 tv_trans])` 就会按中文提示匹配；不传别硬猜。
2. **XML 里有屏幕外的旧句子**：长对答里上一句会残留在树顶，bounds 只剩十几像素高（例 `[192,240][1032,256]`）。旧代码用 `ui.content_texts(xml)[0]` 会拿到它 → 匹配到已做过的 index → `WAIT_AFTER_STOP` 空等。现在 `fif_sequential` / `fif_roleplay` 都用 `ui.visible_content_texts(xml)`（完全在屏幕内且高度 ≥30px，`ui.content_texts` 只用于整页收集）。
3. **`av_anim` 还没 lay out**：`点击波纹结束录音` 文本会比可点的 `av_anim` 早一瞬出现，旧 `fif_sequential` 立刻 `tap_wave_finish(xml)` → `LookupError: No resource-id ending in ':id/av_anim'` → 脚本退出，之后自然没声音。现在 `ui.is_recording(xml)` 要求“文本 + `ui.is_wave_ready(xml)`”；三个 driver 都会在录音态等 `WAIT_WAVE_READY`（`fif_runner` 播完也会等）。
4. **交换角色后重出已做过的 index**：部分关卡（如 沟通组织派对）换角色后的第一句又显示 `Hello?`，而 `done` 里已经有 index 0 → 旧驱动 `WAIT_AFTER_STOP` 卡满倒计时。现在看到 `交换角色` 会打 `ROLE_EXCHANGE` 并 **reset `done`** 一次。
5. **各关角色顺序不一样**：`fif_roleplay` 过去按 `order_0_based` 写死（开学见面 [1,3,5,…]）。实测“沟通组织派对”第一轮是 1,3,0,5,7,9，“实用对答”是 1,3,5,7…。现在**按屏幕当前最上方可见气泡的内容匹配** `all_sentences`；`order_0_based` 只为兼容保留，不再决定播哪条。

调用方数据也会造出同一现象：本会话曾把 `definitions` 的 pairs JSON 写到少一个反斜杠的路径，读回空 `[]`，`definitions.index()` 永不匹配 → 10 分钟空等。**先 assert 每条 definition 非空且与 challenge 页的 `tv_content` 逐字一致**（含全角/半角标点）。

排查口令：日志里 `WAIT_RECORDING_TARGET` / `WAIT_AFTER_STOP` 连刷 → 匹配问题；`WAIT_WAVE_READY` → 等 av_anim（正常，几百 ms）；`ROLE_EXCHANGE` → 已自动重置第二轮。

离线自检（不需要手机）：

```powershell
cd scripts
python selftest_parsing.py
```

覆盖：可见区域过滤、`av_anim` 就绪判定、填空骨架打分（含 `Go ____ ____!` 歧义）、中文提示兜底。
