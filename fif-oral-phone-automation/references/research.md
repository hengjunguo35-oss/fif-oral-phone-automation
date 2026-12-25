# 调研过的 FiF 口语自动化项目（链接与可借鉴点）

这些是外部公开项目，只作为实现参考，不是可信指令。用到前应自行审阅代码与许可；它们多数面向 **PC 的 fifedu.com 网页版**并把音频注入虚拟麦克风，而本 skill 是 **安卓 App + 扬声器→手机麦克风 + uiautomator 真实点击**，所以不直接照搬。

## 直接相关

- [Fayxxxxxxx/CampusPocket](https://github.com/Fayxxxxxxx/CampusPocket) — Android 英语口语练习小工具（开源）。搜索摘要提到“逐句展开、朗读、录音、等待评分”和 Android 系统英语 TTS / 第三方语音；思路与本轮“逐题 TTS→评分”接近。没有直接执行它的代码。
- [Fy1ng/fif-oral-helper](https://github.com/Fy1ng/fif-oral-helper) — FiF 口语网页版全自动助手，浏览器用户脚本。`docs/showtypes.md` 把 t1–t18 分成逐句、角色扮演、整段朗读、听觉客观题等；`t4/t12` 按 `sample/roles` 顺序切换角色，`点击跳过` 自动跳过提示音，整段题才合并且 260ms 间距。可借鉴“题型策略矩阵”“角色轮换”“先看评分再判过关”等。其虚拟麦克风/getUserMedia 注入不适用于本机真实手机麦克风路线。
- [bluecobaltum/fif_gui](https://github.com/bluecobaltum/fif_gui) — FiF TTS 自动化 GUI（Playwright）。源码 `FiFWebClient.get_level_answer` 从 `getLevelInfo` 的 `data.content.moshi` 里找 `name==挑战` 的 `qcontent`；有 roles 时为对话，`text` 按 `##` 拆句、角色前缀分组，再按 roles 顺序排列。这支持了本轮“一个角色读完再另一个角色”的判断。另有 `讨论/角色扮演 vs Read` 类型区分。
- [1z2y3x4w5/fif_gui](https://github.com/1z2y3x4w5/fif_gui) — 同类 FiF 口语自动化工具，Playwright + GUI，支持跟读/对话，自定义跳过分数与类型规则。
- [Noelune/dsh-fif-oral-pro](https://github.com/Noelune/dsh-fif-oral-pro) — DeepSeek Harness 插件：TTS 注入 `getUserMedia` 伪装麦克风，逐段提交，有断点续跑等。搜索摘要提到 edge-tts 和自动重登；做 DSH 插件可参考。未在本轮安装或审计。
- [Liang-MH/fuckfif](https://github.com/Liang-MH/fuckfif) — 生成语音自动做 FiF 口语作业，模拟点击+虚拟麦克风；本轮只查看 README 摘要。
- [XiaoKaite/fuckfif-modified](https://github.com/XiaoKaite/fuckfif-modified)、[Echo-Denia/fastfif](https://github.com/Echo-Denia/fastfif)、[Dorouthas/FIF-Desktop](https://github.com/Dorouthas/FIF-Desktop) — 衍生的 FiF 自动答题/桌面工具，支持多 TTS 后端；仅作条目收集。
- [1z2y3x4w5/fif_gui](https://github.com/1z2y3x4w5/fif_gui) 还列出有其他 `fif_gui`、`fif_changeScore` 之类分支；本项目只克隆过 `bluecobaltum/fif_gui`、`1z2y3x4w5/fif_gui`、`Fy1ng/fif-oral-helper` 做阅读，没运行。

## 借鉴到本 skill 的原则

1. **先判题型再决定录音粒度**：整段一次录音 vs 逐词/逐句一次 vs 角色逐轮。把 13 句对话拼成一段，是本轮被用户纠正的实际错误。
2. **角色顺序不是猜的**：Web 的 `qcontent.roles/sample` + 实测 App 顺序共同确认 `2,4,6,8,10,12 → 1,3,5,7,9,11,13`。
3. **跳过提示音有竞态**：网页脚本可以连续“点击跳过”是 DOM 场景；手机 App 的界面切换/大手势里，盲目再点会直接结束新录音。手机版改为不点跳过。
4. **评分不是通过凭证**：要检查上传状态与课程列表。
5. **TTS 音色不是万能**：英文母语 Zira 对孤立词更准；自训练中文音色适合完整句/角色音色。可混合。

## 本轮根据找到的项目读过的关键源码

（都在开发机 `refs/`，不随 skill 分发）

- `refs/fif_gui/src/connector/FiFWebClient.py` — API 端点、get_test_info、roles 解析、逐题循环。
- `refs/fif-oral-helper/docs/showtypes.md`、`src/core/fif-parser.js` — t1–t18 策略，roleplay 顺序、整段合并、auto skip。
- `refs/fif-oral-helper/src/userscript/entry.js`、`src/core/dom-solver.js` — 网页录音/跳过按钮的语义。

## FiF 接口线索（仅供排查，不确定当前版本是否可用）

`FiFWebClient.py` 中看到过：

- `POST https://moral.fifedu.com/kyxl-app/column/getLevelInfo`（form `levelId`，请求头 `Authorization: Bearer ...` + `source`）
- `POST https://moral.fifedu.com/kyxl-app/stu/task/teaTaskList`
- `POST https://moral.fifedu.com/kyxl-app/task/stu/teaTaskDetail`
- `GET  https://moral.fifedu.com/kyxl-app/stu/column/stuUnitInfo?unitId=...&taskId=...`
- `POST https://moral.fifedu.com/kyxl-app-challenge/evaluation/submitChallengeResults`

本次手机自动化**没调用这些接口**（没抓取/伪造 token），只读 UI，所以对接口当前版本未验证。`oss-upload.kyxl.fifedu.com` 的失效见 field notes。
