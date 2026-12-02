# 工作文件与交接

## 运行目录与入口

本版每个生成段为 5–30 秒，含两端，单集最多 90 秒。单镜可短于 5 秒，连续长镜可跨段。新建独立批次，用本包的脚本恢复 work/state-5-30s.json。不得改名搬用其他版本的状态或待提交文件。

所有资源相对于当前 skill 目录定位；脚本通过自身位置找包，不依赖桌面、旧 skill 或 E 盘。优先用环境的 `load_workspace_dependencies` 定位已有 Python；没有该工具时使用已安装 python-docx 与 lxml 的 Python。下文 `PY`、`IO`、`RUN` 代表该解释器、当前包的 `scripts/workflow_io.py` 和本次可写目录，调用时替换实际路径。PowerShell 用 `& '解释器绝对路径' '脚本绝对路径' 子命令`。迁移目录后按新目录运行 status，旧 state 中的 Windows 反斜杠相对路径仍可读取，历史绝对来源路径只作溯源，恢复使用任务 input 副本。

```text
PY IO resources
PY IO init 原稿.docx 当前工作区/outputs/剧目_5-30s_批次
PY IO inspect 原稿.docx --out RUN/work/input-map.json
PY IO status RUN
PY IO read RUN --stage 1 --start 1 --count 150
PY IO ack-read RUN --stage 1 --start 1 --end 150 --sha 上个输出chunk_sha256 --note 实际读后理解记录
```

init 正常只建新目录，复制本次输入，保留来源/哈希和七份绑定版本；只有已有可核实的待提交初始化记录及输入副本时，才恢复这次未完成初始化，不把任意已有目录当新任务。多文件上下篇须模型核实次序，保留所有来源和合并定位，不静默选一份。粘贴内容先原样保存 UTF-8 TXT。run 包含 input、work、deliverables、notes。包目录禁止放单剧成品。

read 输出真实正文、稳定位置、整文件hash与区间hash；范围按1起的记录序号，DOCX位置p号为0起。模型读完工具返回后才 ack-read，不能在同个循环边提取边自动确认阅读。截断时缩小范围并补读。ack只是模型声明，不证明语义理解。完整覆盖当前上游才允许 commit。阶段2/3的 read 分别绑定上一步已提交的完整TXT，不能以摘要替代；DOCX也须结构/正文一致核对。参考材料使用 inspect 导出完整定位，分批阅读全部正文/表格/附属说明，并在 work/reference-reading.json 记录区间、文件hash、相关方法与已知冲突。对完全相同段落可保留指向已读全文的有序引用，不能仅读去重后标题而丢上下文。

inspect 包括正文、表格、文本框以及页眉页脚、脚注、尾注、批注中的 w:t；不OCR图中文字，不把域代码、删除修订当朗读文本。若原稿有修订/隐藏文字/图片话音，需按原稿含义检查并报告未解析处，不声称已完整覆盖。read/inspect 的位置与字符范围仅对源hash有效。

## 第一阶段精确写回

模型创建 `work/translation-patch.json`：

```json
{"source_sha256":"读取到的实际hash","replacements":[
 {"id":"V001","location":"word/document.xml#p00005","start":10,"end":14,"before":"实际原文","after":"Model-authored English."}
]}
```

start/end为Python Unicode字符偏移，左闭右开，包含跨run文本但不包含标签/引号/动作。以上位置数字只是格式示意，必须用inspect所得实际值。已是完整英文不列替换。跨tab或换行选择分别的文本范围。不得关键词自动判定发声。

```text
PY IO patch RUN/input/原稿.docx RUN/work/translation-patch.json RUN/deliverables/01_完整英文话音剧本.docx
PY IO extract RUN/deliverables/01_完整英文话音剧本.docx RUN/deliverables/01_完整英文话音剧本.txt
```

保存patch输出为 `work/stage1-scope-check.json`。脚本核对原hash、选区原文、无重叠；保留包内未改部件字节、段落/run/表格/样式结构，只改模型选定w:t；核对选区外文字与非文本XML不变。这不能证明模型所选范围就是全部正确话音，仍须逐处审读。TXT输入同样patch为完整TXT，再export为DOCX；export输出TXT须用新临时路径，核对与已patch的完整TXT一致后保留一份。

`work/voices.json` 是模型确认的实际播放顺序表，非朗读稿，重复制作记录用同一条source_locations指向多处：

```json
[{"id":"V001","origin":"original","source_locations":["word/document.xml#p00005:10-14"],"speaker":"原说话人标签","kind":"同期对白","text":"Model-authored English."}]
```

原始已有英文也要有对应记录。kind可使用原文的具体类别，后续逐字一致，不擅自变更。稳定ID不随分段改动。阶段2新增 voice 用新ID及origin=added，并记录理由/时长，保留全部 original 记录。

## 分批保存与恢复

```text
PY IO checkpoint RUN --stage 1 RUN/work/progress.json
```

progress最少包含 `completed_ranges`、`reviewed_ranges`、`next_start`、`content_files`（相对于RUN的真实累计正文文件）、`issues`，可加译名与人物状态。脚本保存内容快照及hash、原子更新state并留不可覆盖历史。state只有元数据，正文必须真实存在；不以完成条数代替稿件。恢复时 status 核版本，重读累计正文和相关交流后从 next_start 继续，不能再次追加已完成段。读取覆盖与审读范围分开记。

状态提交在本任务的 `work/pending-state-5-30s.json` 保存内部恢复依据：唯一操作标识、保存前版本/hash、固定候选状态及目标历史位置、依赖文件/hash，回修时还包括归档与当前成品清理清单。此记录先持久保存，再执行归档、不可覆盖历史发布和当前状态原子替换，最后核对并清理记录；失败不提前递增调用方内存版本。它不改变剧本、话音或时间线格式，也不是用户的新操作步骤。

status/current、read、ack-read、checkpoint、commit、revise及save_state在正常检查前先处理未完成提交。同一候选只提交一次；已有同内容历史复用，异内容历史保留并报冲突。当前状态既非登记旧状态也非候选、依赖或备份缺失/改动时停止恢复并保留证据，不覆盖其他有效更新。已经提交的回修收尾不删除后来写入的新稿。单任务用进程间文件锁和读取版本/hash检查避免覆盖；不同任务目录互不影响。

没有pending记录的正常旧任务沿原结构读取，不在安装时批量修改。发现仅有更高编号的旧历史时，只有匹配前驱历史、输入/材料与实际文件依据，且能核实具体变化时才恢复，例如逐条核验的追加阅读记录或有真实快照的checkpoint。缺少来源关系、存在编号缺口或其他证据不足时明确报告并保留现场，不跳号、删历史或推测阶段完成。

## 二三阶段导出与锁定数据

模型先完成真正完整正文 `work/stage2-body.txt` / `work/stage3-body.txt`，再：

```text
PY IO export RUN/work/stage2-body.txt RUN/deliverables/02_完整分镜剧本.docx RUN/deliverables/02_完整分镜剧本.txt
```

阶段3同理。脚本把全文逐段排入Word并检查与TXT正文完全相同，不改写正文。已存在输出拒绝覆盖。导出后依环境documents规范尝试渲染，实际看全部页面；缺组件记录具体路径/错误，不擅自安装或改用桌面Office。

模型将已设计时间/镜头/状态整理为 `work/timeline-stage2.json`，阶段3按实际成品核对同一已锁定数据存为 `timeline-stage3.json`。这些数据来自实际正文，不先用程序造一套排时。JSON不能代替全文，正文和JSON的语义对应由模型审读。

```json
{"episodes":[{"id":"E01","segments":[{"id":"S01","duration":8,"episode_start":0,
"setup":"完整人物/造型/场景/道具/开场状态","atmosphere":"已定画质和声音基调","tail":"末帧与下一起点",
"voices":[{"id":"V001","speaker":"原说话人标签","kind":"同期对白","start":1,"end":3,"text":"Model-authored English."}],
"shots":[{"id":"M001","start":0,"end":8,"framing":"已定景别","position":"已定机位","composition":"已定构图","movement":"已定运镜","action":"该镜实际动作阶段","expression":"原有表情","environment":"已定环境","sound":"已定环境/动作/配乐声或无","light":"已定光影特效或无","visible":"可见信息与切出状态","voice_refs":["V001"]}]
}]}]}
```

全局shot ID标识真实连续镜头，跨段同镜沿用ID，不因分段增切。事件按实际发声起点顺序写。跨段voice的text只含本段实际播放片段，保留拼接所需空格，直接连接必须还原voices中的同一句，后镜voice_refs仅引用不重复正文。脚本只核明确坐标、累计、话音拼接与字段等值，不判断语速、表演是否足够或观看价值。

```text
PY IO check-timeline RUN/work/timeline-stage2.json RUN/work/voices.json
PY IO check-timeline RUN/work/timeline-stage3.json RUN/work/voices.json --against RUN/work/timeline-stage2.json
```

## 阶段完成与回修

模型实际审读后写独立review JSON：`complete_range`为全稿准确范围，`semantic_review`、`scope_review`、`continuity_review`均为真实布尔结论，`issues`为未解决问题列表；加具体审读依据。不能自动填true充当审读。局部待核仍可保存草稿及checkpoint，不commit为完成。

```text
PY IO commit RUN --stage 1 RUN/work/review-stage1.json
```

commit核完整上游已读、完整六类命名中的本阶段两文件正文相等、review、话音映射，二三阶段检查时间线与原始英文，保存成品hash和审读快照。stage1/2完成后才允许read下阶段上游。阶段3成品须全部已定制作信息等值。完成记录既含真实正文与范围也含模型审读声明，不能宣称程序已验证剧情或英文质量。

```text
PY IO revise RUN --stage 2 --reason 具体位置与依据
```

从阶段s执行revise，只使s至3失效。先在run内work/versions的唯一目录保存回修前完整状态、受影响的完成记录和progress，以及progress引用的实际正文和可核实内容快照、必要制作记录；manifest.json逐项记来源、归档目标和hash。所有备份核实后，才按同一待提交记录清理当前受影响成品位置并提交新状态。文件归档中断也由上述恢复机制继续，不重复归档或损坏后来更新的文件。

新状态取消受影响阶段的完成记录及有效progress，旧的completed_ranges、reviewed_ranges和next_start只留在归档与历史，不能再当当前续跑起点。下游上游稿已失效的阅读记录同时取消；阶段s之前的成品、话音、完成状态、进度，以及上游未变的有效阅读记录保留。status显示当前回修阶段、原因和旧稿归档位置；尚无新checkpoint时明确要求按回修原因重新定位，不显示旧“无；全稿已完成”，也不编造完成范围。

归档旧稿可作为局部回修底稿。只改有证据的具体问题，再审读、导出完整成品并重新交接；失效完成状态不授权自由重写整剧。更换固定材料后必须从最早受影响阶段回修；输入更换建新run。旧快照不覆盖。修改原始英文要回阶段1，不能只在下游动字。

## 固定材料更新

只接受用户明确更新的那项。先备份项目副本和当前resources清单到项目audit，读取差异，替换该项工作文件，保留授权接入补丁；更新该项source/package hash与version，记录变更及受影响阶段。无关六项不变。若同步全局包需要权限，走正常权限流程；不要自动批准、改系统配置或触碰其他skill。全局更新不从任何示例原稿自动选剧。
