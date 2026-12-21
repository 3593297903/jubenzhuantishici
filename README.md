# 中文短剧三阶段工作流

## 5–30 秒 v0.4.1 与 4–15 秒 v0.1.0

此版本提供两个可独立安装的 Codex 技能。时长范围指每个生成段，含两端。单镜可短于段长下限，两版的单集上限均为 90 秒。

|生成段时长|调用名|状态文件|
|---|---|---|
|4–15 秒（默认）|`$short-drama-script-to-video`|`work/state.json`|
|5–30 秒|`$short-drama-script-to-video-5-30s`|`work/state-5-30s.json`|

原版只改显示名，已有批次仍用原调用名。新版允许连续表演超过 15 秒，无须凑满 30 秒。切换时长范围时另建批次。两版均止于六份文字文档。

将当次原始中文主剧本交给Codex，连续得到完整英文话音剧本、完整分镜剧本和完整视频生成提示词。每阶段实际读取上一步已经完成的完整成品，默认止于文字文档交付。

```text
$short-drama-script-to-video
（上传原始主剧本，或粘贴正文，或给出当前设备上的明确路径）
```

最终交付：

```text
01_完整英文话音剧本.docx / .txt
02_完整分镜剧本.docx / .txt
03_完整视频生成提示词.docx / .txt
```

第一阶段只换实际中文话音，保留人物标签、动作和原有结构。第二阶段保留定稿英语，结合三份参考设计连续表演与分镜，按所选段长分装。第三阶段继承英语、镜头、状态和时间，转换成逐段可用的完整提示词。

这是由当前Codex模型执行创作和审读的skill，Python只负责文件与确定性检查。无需额外模型API或密钥，不自动调用配音、视频生成、外发或发布服务。

## 新设备使用 5–30 秒版

本地发布文件为 [v0.4.1 独立安装包](releases/v0.4.1/short-drama-script-to-video-5-30s-v0.4.1.zip)，SHA-256 为 `dba1a2acad8f418d2c0159ffd7e881ebafee82a1ae3a47d6e97e821b3f73ab73`。

v0.4.1 按首排设计关键动作和声源，复核占用、同步、首次可见和再次露面。逐段检查正文与冻结数据，真实用图按完整编号、指纹和镜号绑定。新批次封存审查规则 2，旧批次按创建规则恢复。程序核对结构与引用，导演复读负责理解意图与上下文。

历史版本可直接[下载 v0.4.0 安装包](releases/v0.4.0/short-drama-script-to-video-5-30s-v0.4.0.zip)。ZIP 的 SHA-256 为 `cfd16e861fd1de6e309bd8f92874572c3d1b9b555a7c31f1fc4ef9028e7825e8`。

使用 **v0.4.1 独立 ZIP**，按[跨设备安装与调用](docs/5-30s-portable.md)安装。包内含三份操作指令、四份完整 Word 范本和逐场复核方法。装好后新开聊天，附原剧本，发送 `$short-drama-script-to-video-5-30s` 即可。新批次先独立封存逐场的原稿事实和触发，再沿原稿排整场戏，在剧情组下决定留镜、移焦或切镜。程序按组内手稿编镜。首排把组内重要词句与实际画面逐项对应，分别封存原稿观察和声画观感并逐项对读，二排按原文回修并逐镜转写成品。普通独立生成时整句可跨多镜，默认不被段界截断。关键动作从实际起点排演，按状态接续检查首帧、镜内正文和段尾。28–30 秒仅为可生成且不影响剧情时的偏好。旧批次可按原契约继续。

## 从 v0.1.0 标签复现旧版安装

需要Codex、Git、Python 3.10以上（推荐3.12）。克隆到任何可写目录：

```text
git clone -c core.longpaths=true --branch v0.1.0 https://github.com/3593297903/jubenzhuantishici.git
cd jubenzhuantishici
```

优先使用Codex的依赖加载工具找到已有Python文档运行时；已有python-docx和lxml时无需安装依赖。没有现成运行时，可按以下命令显式准备环境。

Windows PowerShell：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 setup_project.py --check
.\.venv\Scripts\python.exe -X utf8 verify_project.py
.\.venv\Scripts\python.exe -X utf8 setup_project.py --skills-dir "$env:USERPROFILE\.agents\skills"
.\.venv\Scripts\python.exe -X utf8 setup_project.py --variant 5-30s --skills-dir "$env:USERPROFILE\.agents\skills"
```

macOS或Linux：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -X utf8 setup_project.py --check
.venv/bin/python -X utf8 verify_project.py
.venv/bin/python -X utf8 setup_project.py --skills-dir "$HOME/.agents/skills"
.venv/bin/python -X utf8 setup_project.py --variant 5-30s --skills-dir "$HOME/.agents/skills"
```

示例将两版分别安装到当前用户的 `~/.agents/skills`。只需一版时，执行对应的安装命令即可。若设备使用其他发现目录，请修改 `--skills-dir`。省略该参数时，安装器沿用原有的 `CODEX_HOME/skills` 或 `~/.codex/skills`。遇到同名文件差异会停止。检查后可用 `--update` 先备份再更新所选包，保留未知用户文件。

安装后在Codex技能选择器查找并调用；当前聊天未显示时可新开聊天。安装和自检不会生成任何剧本。完整操作、恢复与权限说明见 [新设备指南](docs/new-device.md)。

## 项目完整内容

|位置|用途|
|---|---|
|[4–15 秒版](skills/short-drama-script-to-video/SKILL.md)、[5–30 秒版](skills/short-drama-script-to-video-5-30s/SKILL.md)|两个独立包，各含七份固定材料|
|[setup_project.py](setup_project.py)|跨平台运行时检查、安装、备份更新和hash核对|
|[install_skill.ps1](install_skill.ps1)|Windows便捷安装入口，调用同一个Python安装器|
|[requirements.txt](requirements.txt)|明确的文档依赖版本|
|[verify_project.py](verify_project.py)、[tests](tests)|可在新设备运行的自检、文件行为和迁移测试|
|[4–15 秒发布清单](release-manifest.json)、[5–30 秒发布清单](release-manifest-5-30s.json)|各版本完整文件清单、字节数和 SHA-256|
|[examples/test-run/deliverables](examples/test-run/deliverables)|真实走廊小样三阶段完整DOCX与TXT|
|[小样六份成品 ZIP](examples/三阶段真实小样_六份成品.zip)|同一小样的便捷打包|
|[audit/20261031_build](audit/20261031_build/validation-report.md)|原材料备份、接入差异、完整读取覆盖、建设验证和历史审计|
|[outputs](outputs)|现有批次的原稿副本、进度及累计内容；状态以各批次state为准|
|build_materials.py、adapt_materials.py、examples作者脚本|原建设过程历史，不是新设备安装或日常执行入口|

源码、材料、原始备份、小样和已有进度全部保留在仓库；只排除缓存、虚拟环境、临时验证目录和凭据类文件。技能安装只复制有效技能包，不把某部剧、成品或审计记录当默认原稿。文件可从任意克隆目录读取，不依赖原电脑的桌面源目录、E盘或其他旧skill。

## 七份固定材料

下表为 4–15 秒版的绑定。5–30 秒版原样保留翻译指令与四份 Word 参考，调整第二、三阶段的段长指令，并在[新版资源清单](skills/short-drama-script-to-video-5-30s/references/resources.json)中记录派生前后的哈希。新版的 30 秒上限由所选技能决定，与参考剧本 2 的其他制作参数无关。

|阶段与作用|文件|实际绑定版本|
|---|---|---|
|第一阶段指令|中文转英文提示词.txt|source-20261031，仅话音中译英v1.2正文；原字节不变|
|第二阶段指令|改剧本提示词.txt|source-20261031+integration-v1|
|第二阶段参考|参考剧本1.docx、参考剧本2.docx、参考剧本3.docx|source-20261031，三份原字节不变|
|第三阶段指令|改提示词提示词.txt|source-20261031+integration-v1|
|第三阶段参考|参考提示词1.docx|source-20261031，原字节不变|

实际角色、相对路径、源hash和工作包hash见 [资源清单](skills/short-drama-script-to-video/references/resources.json)。翻译指令没有自动升级或润色。其他两份仅作已授权接入：绑定上一阶段成品与指定参考，适配缺材料行为、原有英语与必要新增英语、4—15秒分段及有依据的回修；第三份删去首行旧剧名任务残留。逐处补丁及源字节在建设audit中。

参考1提供观看重点、跨镜话音与首尾承接；参考2实际是《最后一单》视频提示词范例，只借制作字段，过滤30秒/16:9/24fps/无旁白和同镜藏多切；参考3提供状态、空间、声音类别与动作接续；视频参考只提供栏目与表达方法。参考故事和参数不移植到新剧。

更换材料前明确技能与文件，备份并读取差异，更新对应资源与发布清单。从最早受影响阶段回修，保留旧版本。

## 输出与中断恢复

每次在当前任务可写工作区创建独立 `outputs/剧目_批次`，其中input保留原稿副本与来源、work保留累计正文/定位/state、deliverables保存完整成品、notes保存问题与验证。

```text
$short-drama-script-to-video
继续 当前设备上的项目路径/outputs/剧目_批次，从已保存状态恢复。
```

整个run目录随仓库或文件复制迁移；旧Windows反斜杠相对路径兼容新系统。历史绝对source仅作溯源，恢复读input副本。模型需重读state、累计实际文件和完整上游，核对版本后按准确起点续接，不能重复追加或拿摘要代替成品。

阶段完成要求完整正文、覆盖范围和模型审读记录同时存在。局部草稿或工具成功不算阶段完成。helper命令和JSON格式见 [工作契约](skills/short-drama-script-to-video/references/workflow-contract.md)。

## 已有验证与实际边界

两版均须逐段复核最终文档中的镜号、切点、时码、说话人和播放次数。程序会比较时间线并按顺序搜索话音。即使显示 `complete`，正文仍可能缺少镜头说明或多播台词。下述历史作品使用 4–15 秒版。

建设小样是《魔法学院》原稿p00244—p00287完整走廊交谈：44段、17条同期对白、7个生成段、18真实镜头/21跨段阶段，预估84秒。三阶段完整文件真实保存并按完整上游交接；V006/V009跨段、V007跨镜、M006/M009/M016连续镜头接续均核对。中途保存后恢复测试未重复或漏段。

文件测试覆盖跨run、表格与动作内话音、已有英文和非话音保护、中文/空格/括号路径、hash与覆盖拒绝、进度恢复、跨段拼接、时间/镜号身份、回修备份。迁移测试另核当前用户安装目录、未知文件保留、备份更新和移位后读取完整小样。新自检报告在 `_local/verification.json`，测试日志在 `_local/tests.log`；历史建设证据保持原样。

整剧运行、真实配音、拍摄与视频效果未由本次建设或上传验证。DOCX正文与结构已核；原环境缺少LibreOffice，未完成逐页视觉排版核对。新设备有适用渲染工具时再做视觉核对，不能把文本相等当排版通过。outputs内后续批次不因上传自动续跑或标完成。
