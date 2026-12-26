# 脱敏与隐私检查记录

检查日期：2026-12-25（2026-12-26 随 v1.2.0 复检）

检查对象：本仓库工作树（不含 `.git`）与 `fif-oral-phone-automation-skill.zip`。

## 包信息

- ZIP 文件数：14（只有 `fif-oral-phone-automation/` 技能目录；v1.2.0 新增 `scripts/gpt_sovits_tts.py`）
- ZIP 大小：50,600 字节
- ZIP SHA-256：`bbf699d7e8f49812b59a19c38e1c5c7c6067eee66ef4b8d986c5f8a9ba961dac`
- ZIP 根目录：`fif-oral-phone-automation/`
- 仓库内容：`README.md`、`LICENSE`、`PRIVACY-CHECK.md`、`fif-oral-phone-automation/`、`fif-oral-phone-automation-skill.zip`

## 已做的脱敏

| 原来的内容 | 脱敏后 |
|---|---|
| 两台测试手机的品牌、型号、型号代号、ADB 序列号 | 统一为“测试机 A / 测试机 B”；只保留 Android 版本与屏幕分辨率（跨分辨率适配需要） |
| Windows 用户名、本机绝对路径（如 `E:\Users\...`） | 删除；脚本默认路径改为 `Path.home()` / 环境变量 `FIF_TTS_*`，文档不写本机路径 |
| 家庭/个人 WiFi SSID 名 | 删除，只写“多个 SSID 间切换” |
| 具体账号成绩、分数、总进度百分比、答题分数 | 删除数字，只保留“实测通过”“上传失败未入库”等定性结论 |
| 个人 GPT-SoVITS 模型目录、参考音频文件名、参考文字 | 删除；改由用户自己的 `FIF_TTS_ROOT` / `FIF_TTS_REF_AUDIO` / `FIF_TTS_REF_TEXT` 环境变量提供 |
| 本机运行产物（截图、UI XML、日志、WAV） | 不在仓库与 ZIP 中 |
| 提交身份 | 使用通用占位身份 `Skill Publisher`，不使用个人邮箱 |

## 检查方法与结果

1. 通读全部 Markdown / Python / PowerShell 文件；
2. 对仓库与 ZIP 的每个条目做全文扫描，查找：设备序列号、机型代号、WiFi 名、Windows 用户名与盘符路径、手机号/邮箱、账号 token、姓名；
3. 扫描结果为 **0 命中**；
4. 确认仓库与 ZIP 中没有任何截图、UI dump、运行日志或录音。

## 仍属公开信息的数字

- App 包名 `com.fifedu.tsdx`、界面按钮文案（如“点击波纹结束录音”“挑战”）：公开的 App 界面字符串。
- `oss-upload.kyxl.fifedu.com`、`49.7.22.25`：公共 DNS / 历史解析信息，用于故障说明，不属于个人隐私。
- 课程名（开学见面、情景词汇等）：FiF 的通用课程名称，不含个人身份信息。
- 录音时长、倒计时秒数（如 180s）、屏幕分辨率：用于复现的通用参数。

## 运行时提醒

本检查只针对仓库里的交付文件。Agent 运行时生成的截图、UI dump、日志仍可能含姓名、学校、学号、成绩或设备信息——默认放在工作区 `work/`（已在 `.gitignore` 中忽略），不要提交到 Git，也不要在聊天/issue 里贴原图。
