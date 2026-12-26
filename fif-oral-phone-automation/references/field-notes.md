# 实测记录（脱敏版）

打包 skill 时的现场笔记。**不包含具体账号、姓名、学校、成绩单、设备序列号或本机路径。**

## 设备

- 测试机 A：Android 16，物理屏 1264×2780。
- 测试机 B：Android 9，物理屏 1440×2560，`wm size` Override 1080×1920。
- App：`com.fifedu.tsdx`（FiF口语·学生）6.7.4；同一账号在两台机数据互通。
- 序列号用 `adb_client.py devices` 现查，并通过 `$env:FIF_SERIAL` 传入；文档不写序列号。

## 已验证的录音粒度

- 整段朗读：整段一次录音（实测有 180s 倒计时档），多句合成一条 WAV 后播放。
- 13 句角色对话（开学见面）：每句单独录音；先一名角色的 6 句（2,4,6,8,10,12），再另一角色的 7 句（1,3,5,7,9,11,13）。
- 情景词汇：一词一次；挑战页只显示中文释义，用 practice 页的 `(tv_content, tv_trans)` 对照表按中文找英文。
- 重点表达：一条短语一次；挑战页显示当前英文，下面灰色的是预览。
- 实用对答：一问一答成组；按屏幕当前英文内容匹配，换角色后按内容继续。
- 情景实战：与开学见面同题但为**填空版**（`____(中文提示)`），匹配见 workflow-and-traps §9。
- 其余主题课也是逐句/逐词/逐条；以当前屏幕文案为准。

## 踩坑记录

1. 录音权限：换新机首次挑战若弹系统录音权限或录音倒计时后空转，用 `pm grant com.fifedu.tsdx android.permission.RECORD_AUDIO`。
2. 结束录音要点可点的 `av_anim`（ImageView），不是“点击波纹结束录音”文字。始终用实时 XML bounds，不要抄旧像素坐标。
3. 不要点“点击跳过”：等提示音自然结束进入录音态；手点会落到新出现的波形上，把该轮提前结束。
4. 录音态不要连点；每次只点一次 `av_anim`。
5. 对话必须逐句（先一个角色全部，再另一个角色），绝不能拼成一个 WAV；整段题才拼一段。
6. TTS 单词被拒：中文口音模型对孤立单音节词不稳（`dorm`、`craft` 等被讯飞判“乱说”），换英文母语 Zira；`hands-on` 可写 `hands on`。
7. 上传失败：`tv_report_status=音频文件上传失败` 时即使页面显示高分也不算入库。返回列表确认有没有分数、任务总进度是否变化。重试“提交/上传”无效。
8. WiFi 不稳时挑战会空转退回；先看当前前台和网络。

## 上传故障证据

```
java.net.UnknownHostException: Unable to resolve host "oss-upload.kyxl.fifedu.com"
...
Caused by: android.system.GaiException: android_getaddrinfo failed: EAI_NODATA
```

- `oss-upload.kyxl.fifedu.com` 用 223.5.5.5 / 阿里 DoH 查询：Status=3 NXDOMAIN。
- chinaz 历史查询：旧服务器 IP 49.7.22.25（AliyunOSS，公共信息）。
- curl `--resolve oss-upload.kyxl.fifedu.com:443:49.7.22.25` → 曾记录 HTTP 404 NoSuchBucket；2026-12-25 复测同一 IP 返回 403 AccessDenied（`HostId: oss-upload.kyxl.fifedu.com`，`Anonymous access is forbidden`）→ 桶还在。
- 把域名指回该 IP 后 App 的报错变成 `javax.net.ssl.SSLPeerUnverifiedException: Hostname oss-upload.kyxl.fifedu.com not verified`；证书 DN `CN=cn-beijing.oss.aliyuncs.com`，SAN 为阿里云域名、不含 `oss-upload.kyxl.fifedu.com` → 自定义域名证书绑定失效。
- 换 DNS / 换网络不是万能解，这是应用上传桶下线。
- 不同时段/关卡也曾显示“报告上传成功”，说明上报链路可能不同；只认**页面状态与课程列表**。

## 2026-12-25 晚续（skill 1.1.0）

- 又完成了 20 次挑战，题面都显示「挑战成功!」，但每一份都“音频文件上传失败”，回到列表没有分数、任务总进度不变。上传域名仍 NXDOMAIN。
- 修掉“换题就没声音”的根因（workflow-and-traps §9）。
- 新增 `scripts/selftest_parsing.py` 离线自检。

## 2026-12-26 早续（skill 1.2.0）

- 重试「提交/上传」、重新朗读都仍然 `音频文件上传失败`，`oss-upload.kyxl.fifedu.com` 依旧 NXDOMAIN。
- 按用户要求改用 GPT-SoVITS v2ProPlus（中文音色）把同一关 13 句重新逐句朗读：51 分（发音 35 / 流利度 66 / 完整度 83），仍 `音频文件上传失败`。→ 换上非 Zira 的声音也失败，**“讯飞检测到机读所以不让上传”的猜想不成立**。
- 上传故障深入取证：DNS 指回旧 IP 49.7.22.25 后报 SSLPeerUnverifiedException（证书是 `cn-beijing.oss.aliyuncs.com`，SAN 不含 upload 域名）→ 自定义域名 + 证书一起失效。详见 workflow-and-traps §6。
- 文档补全 GPT-SoVITS 用法：SKILL.md §4 + 新增 `scripts/gpt_sovits_tts.py` 批量合成 CLI。

## 本地运行产物

截图、XML、日志、音频只留在工作区，不随 skill 发布；它们可能含个人屏幕，不要提交到 Git。
