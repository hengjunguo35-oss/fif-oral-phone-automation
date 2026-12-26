# FiF口语 · 手机自动朗读 Skill

一个给 AI Agent 用的可复用 Skill：用 USB ADB 操控安卓手机上的 **FiF口语（学生）** App，从当前 UI 读题 → 为每一条生成英文语音 → 电脑扬声器播放 → 手机麦克风录音 → 点波形结束录音 → 读 AI 评分并核对上传状态。

> 仅用于**你本人已授权**的账号与课程。不要绕过登录、验证码、付费或监考。合成语音是否符合作业规定，请按课程要求自行确认。

## 能做什么

- **整段朗读**：把多句拼成一条 WAV，一次录完整段
- **逐词 / 逐短语 / 逐句**：每一条单独合成、单独录音
- **情景词汇**：挑战页只显示中文释义时，用练习页的 `(英文, 释义)` 对照表映射
- **角色对话**：先读完一个角色的全部台词，再读另一个角色；绝不拼成一段
- **填空版情景实战**：`It was wonderful! I ____ ____(…)。` 这类挖空句也能匹配
- 核对 `tv_report_status`：只有「报告上传成功」且分数 ≥60 才算过关
- **两种 TTS 音色**：Windows 自带 Zira（默认），或你本机的 GPT-SoVITS 模型（`FIF_TTS_*` 环境变量配置，见 SKILL.md §4）

## 仓库内容

| 路径 | 说明 |
|---|---|
| [`fif-oral-phone-automation/`](./fif-oral-phone-automation/) | Skill 源码（复制到 Agent 的 skills 目录即可使用） |
| [`fif-oral-phone-automation-skill.zip`](./fif-oral-phone-automation-skill.zip) | 打包好的技能包（解压得到同名文件夹） |
| [`PRIVACY-CHECK.md`](./PRIVACY-CHECK.md) | 脱敏与隐私检查记录 |
| [`LICENSE`](./LICENSE) | MIT License |

## 环境要求

- 一台已授权 USB 调试的安卓手机，已安装并登录 FiF口语（学生）App（`com.fifedu.tsdx`）
- 电脑上 ADB server 已在 `127.0.0.1:5037` 运行（脚本自带最小 ADB wire 客户端，不依赖 PATH 上的 adb.exe）
- Windows 电脑 + Python 3.9+
- 英文 TTS：Windows 自带 `Microsoft Zira Desktop`（`zira_tts.ps1`）
- 可选：本地 GPT-SoVITS（`api_v2.py` 起在 `127.0.0.1:9880`；用 `FIF_TTS_*` 环境变量配置自己的模型/参考音频/参考文本；批量为 `scripts/gpt_sovits_tts.py`。完整步骤见 [`SKILL.md` §4「GPT-SoVITS（用户指定音色时）」](./fif-oral-phone-automation/SKILL.md)）

## 安装到 DeepSeek Harness

把 `fif-oral-phone-automation` 文件夹复制到工作区的 `.dsh/skills/` 下：

```powershell
Copy-Item -Recurse .\fif-oral-phone-automation "<你的工作区>\.dsh\skills\"
```

然后在本会话加载 `fif-oral-phone-automation` skill，或直接解压 zip。

## 快速开始

```powershell
$env:PYTHONIOENCODING = 'utf-8'
cd fif-oral-phone-automation\scripts

python adb_client.py devices                 # 看在线序列号
$env:FIF_SERIAL = "<在线设备的序列号>"        # 多台设备时必设
python -c "import fif_ui as ui; print(ui.visible_texts(ui.get_xml())[:30])"
python selftest_parsing.py                   # 离线自检
```

驱动都在 `scripts/`：`fif_runner.py`（整段）、`fif_sequential.py`（逐条）、`fif_roleplay.py`（对话/填空）。

## 关键提醒

- **先读当前界面**再决定题型与录音粒度：整段一次录；逐词/逐句一次一条；角色对话逐句、先一个角色再另一个角色。
- **不要点“点击跳过”**：等提示音自然结束、自动进入录音态。
- 结束录音要点真正可点的 `com.fifedu.tsdx:id/av_anim`，不是“点击波纹结束录音”的文字。
- 每次只看屏幕**可见**的 `tv_content`；长对话题顶部可能残留上一句。
- 等 `点击波纹结束录音` 文本与可点击 `av_anim` **同时**出现再播放 / 结束。
- 分数只是题面分：必须看 `tv_report_status`，再回课程列表确认分数是否入库。
- 上传出错（`音频文件上传失败`）是服务端问题，重试“提交/上传”无效。

## 版本

**v1.2.0（2026-12-26）**：补全 GPT-SoVITS 引擎用法 —— API 启动、`FIF_TTS_*` 参考音频/文本、`scripts/gpt_sovits_tts.py` 批量合成 CLI；补充上传失败的 TLS 证书证据（域名 NXDOMAIN → 旧 OSS IP 上的证书不匹配，换音色无用）。见 SKILL.md §4、references/workflow-and-traps.md §6。

**v1.1.0（2026-12-25）**：修复“换题就没声音”——填空版情景实战匹配、只看可见 `tv_content`、等 `av_anim` 就绪、换角色重置 `done`、不再写死角色顺序；新增离线自检 `scripts/selftest_parsing.py`。详见 [`references/workflow-and-traps.md` §9](./fif-oral-phone-automation/references/workflow-and-traps.md)。

## 许可

[MIT](./LICENSE)
