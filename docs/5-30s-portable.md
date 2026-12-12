# 5–30 秒版跨设备安装与调用

适用版本 v0.3.4。把整个 ZIP 传到要制作短剧的电脑。包内含三份操作提示词、四份完整 Word 范本、导演复核方法和校验工具。四份范本的原件与有序通读记录随包携带，换设备仍能打开同一段镜例。本版在二排定好每镜之后按顺序累加，尽量靠近 30 秒，制作分部在生成段之后安排。首排从独立原稿事实开始，按整场定组，逐处写明切留理由。旧批次按创建时的契约继续。解压位置可自选。每部剧的制作文件保存在这部剧的工作区。

## 在另一台电脑安装或更新

在目标电脑把 ZIP 交给 Codex，发送这句话即可。

> 请将附件里的 5–30 秒 v0.3.4 技能安装到本机用户的 Codex 技能目录。先找现有同名技能与可用的文档 Python，校验版本清单和七份材料。同名且有差异就备份到我的 Documents/Codex/skill-backups，然后用包内安装器更新。只安装这一版。告诉我安装位置、使用的解释器，以及校验和备份结果。

也可解压后在包所在目录运行下列命令。Windows PowerShell 示例使用当前用户的技能目录；如已将同名技能安装在其他受支持的位置，向 `--skills-dir` 传入那个父目录。使用 Python 3.10 或更高版本，推荐 3.12。优先使用 Codex 文档运行时，或已有 python-docx 与 lxml 的 Python。以下命令中的 `python` 代表这个解释器。

```powershell
python -X utf8 setup_project.py --variant 5-30s --check
python -X utf8 setup_project.py --variant 5-30s --skills-dir "$env:USERPROFILE\.agents\skills" --audit-dir "$env:USERPROFILE\Documents\Codex\skill-backups" --update
```

macOS 或 Linux 在同一目录执行以下命令，使用该设备的解释器和技能发现目录。

```sh
python3 -X utf8 setup_project.py --variant 5-30s --check
python3 -X utf8 setup_project.py --variant 5-30s --skills-dir "$HOME/.agents/skills" --audit-dir "$HOME/Documents/Codex/skill-backups" --update
```

缺少文档依赖时，在当前用户自己的虚拟环境运行 `python -m pip install -r requirements.txt`，再用该环境的解释器安装。安装记录列出版本、解释器绝对路径、目标、全部受管文件的 SHA-256 及旧版备份位置。可将记录中的解释器路径留给后续创作。相同文件跳过，有差异先备份，用户自加文件保留。

## 开始一部新剧

新开一个聊天，从技能列表选择 `short-drama-script-to-video-5-30s`，附上当次的原剧本 DOCX 或 TXT，发送：

```text
$short-drama-script-to-video-5-30s
请按原剧本完成全剧三阶段，交付完整 Word 和 TXT。
```

如有指定语种、画幅或必须保留的拍法，一并写出。阶段一保留原稿事实与非话音文字。阶段二沿原稿和英文话音排整场，读三份分镜范本，先定观众等待的结果，再在各组内选连续镜、移焦或切镜。工具从手稿编出全剧首排。成员镜用原稿时刻和镜内声画短引说明为何留镜或切镜。原稿观察和首排观感分别封存，再按问题对照，二排再沿原声补漏、拆合或移切点，逐项对回实际打印的镜内表演。第三阶段重开已归档的二排记录，把镜内表演追到各段实际印出的提示词，再从每段第一帧回读到末帧。每段 5–30 秒，镜数由这部剧决定。

如果原文或导演设计指定听完才切、先做完才说或两镜直接相接，二排和最终成品都会把这个约定核回同一条声画时间线。读者还要单看段首、灯光、声音和镜末，核对物件、声源与人物何时真正到场。

最终交付英文话音剧本、分镜剧本、视频生成提示词，各有 DOCX 与 TXT。需要续作时迁移整个制作批次，包含 input、work、deliverables 和 notes。旧批次按创建时的约定恢复；要让一部旧剧走新的完整流程，另建批次并提供原剧本。
