# 新设备安装与使用

项目需要 Codex 执行翻译、语义理解、镜头设计和审读；Python程序只做文件、状态、导出和确定性校验。克隆仓库不会自动启动整部剧生成，也不需要额外模型API密钥。

## 克隆与环境

安装Git和Python 3.10以上（推荐3.12），将仓库克隆到任何可写目录，不要求E盘或Administrator账号。

```text
git clone https://github.com/3593297903/jubenzhuantishici.git
cd jubenzhuantishici
```

若在Codex中操作，先用Codex的 `load_workspace_dependencies` 找到内置Python；当前环境已有python-docx和lxml时无需安装。把下面命令中的 `python` 换成该解释器路径即可。

没有现成文档运行时，显式创建本地环境并安装仓库声明的依赖。Windows PowerShell：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 setup_project.py --check
.\.venv\Scripts\python.exe -X utf8 verify_project.py
.\.venv\Scripts\python.exe -X utf8 setup_project.py
```

macOS或Linux：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -X utf8 setup_project.py --check
.venv/bin/python -X utf8 verify_project.py
.venv/bin/python -X utf8 setup_project.py
```

脚本默认将技能安装到当前用户的 `~/.codex/skills/short-drama-script-to-video`；设置了CODEX_HOME时使用其skills子目录。也可以使用 `--skills-dir /自定义位置/skills`。权限不足时按Codex正常权限提示授权，脚本不会自批权限。无需修改应用数据库或其他技能。

安装遇到同名文件差异会先停止，检查差异后可显式使用 `setup_project.py --update`：它把旧技能备份至项目 `_local/installations`，只更新本包文件，保留未知用户文件。安装记录含逐文件hash。Windows的install_skill.ps1是同一Python安装器的便捷入口，支持-Python、-SkillsDirectory和-Update。

## 在Codex中运行

打开这个项目或其他可写任务目录，在Codex技能选择器查找short-drama-script-to-video。如果当前聊天还未显示，可新开聊天再查找；不预设必须重启应用。

```text
$short-drama-script-to-video
（上传原始主剧本，或粘贴全文，或给出当前设备上的明确路径）
```

材料明确后连续交付三个阶段的完整DOCX和TXT。第一阶段保留非话音中文；第二阶段在完整英文话音稿上做分镜；第三阶段在完整分镜上严格转换。默认不生成配音或视频。

Codex内置Python优先。如果Codex没有文档运行时，明确让Codex使用项目.venv中的Python运行文件助手；本地环境可以保留供后续任务使用。单纯双击setup_project.py或运行workflow_io.py不能代替模型创作。

## 迁移中断任务

现有examples与outputs已随仓库保留。`examples/test-run`为已完成的走廊真实小样；`outputs`中的其他批次按各自state反映真实进度，不能因为上传而称为完成。本次上传不继续这些批次。

把整个run目录移到新设备后，向Codex提供新的run绝对路径：

```text
$short-drama-script-to-video
继续 当前设备上的项目路径/outputs/具体剧目_批次，从已保存状态恢复。
```

helper会使用run/input中的副本与相对成品路径，校验hash后恢复；旧state的Windows路径分隔符可在其他系统读取。历史source字段保留旧设备路径用于溯源，不要求该旧路径存在。输入、累计内容和state必须一起迁移，不能只拿state.json；还没有写入state的作者脚本/局部译文需模型实际重读，不冒充已完成成品。

`.gitattributes`禁止Git对资源自动转换换行，因此七份材料的字节hash在Windows/macOS/Linux克隆后仍一致。不要用编辑器自动格式化三份TXT或DOCX资源；需要更新时按固定材料更新流程修改版本清单。

## 验证与限制

`verify_project.py`不依赖原电脑桌面、C盘用户名、旧技能或系统Python路径：核验七份资源、发布清单、八份归档原材料、三阶段小样、已有输出状态，并运行文件行为与迁移测试。报告位于 `_local/verification.json`，测试日志位于 `_local/tests.log`。`--skip-tests`只跳过测试；`--original-machine`是原建设电脑额外检查，不应在新设备使用。

原建设过程的build_materials.py、adapt_materials.py和examples下的一次性作者脚本作为完整历史保留。它们不属于安装或日常运行入口，不要在已有成品上重新执行；新设备不需要访问它们记录的旧桌面路径。

DOCX文字读取、写回与导出只需上述Python依赖。逐页视觉渲染还需要当前环境提供适用的documents工具与渲染组件；缺少时应如实记录未完成视觉核对。本项目不自动安装LibreOffice或调用用户桌面Office。真实配音、拍摄和视频效果不由文件测试保证。
