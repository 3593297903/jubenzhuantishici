# 工作文件与交接

## 运行目录与入口

每个生成段 5–30 秒，含两端。单镜可短于 5 秒。先按原集定镜和排段，再在整段之间划分不超过 90 秒的制作集。恢复时读 `work/state-5-30s.json`，按建批规则续做。

v0.4.1 的状态记录 `package_version`、`directing_version=4`、`review_version=2`。首排和定稿快照各自保留同一审查版本及封存指纹。建批、冻结、重编、提交、恢复与回修均遵守该版本。新版缺审查版本或与快照冲突时先查原件，不能改号降级。v0.4.0 仍用导演契约 4 的原审查格式。更早批次按原状态恢复。不要给旧任务添加新字段来重跑审查。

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

read 输出真实正文、稳定位置、整文件hash与区间hash；范围按1起的记录序号，DOCX位置p号为0起。模型读完工具返回后才 ack-read，不能在同个循环边提取边自动确认阅读。截断时缩小范围并补读。ack只是模型声明，不证明语义理解。完整覆盖当前上游才允许 commit。阶段2/3的 read 分别绑定上一步已提交的完整TXT，不能以摘要替代；DOCX也须结构/正文一致核对。四份固定范本的历史通读和本次原文取用按下节执行。新读或另查的段落可用 inspect 导出完整定位，记录区间、文件指纹、相关方法与已知冲突。对完全相同段落可保留指向已读全文的有序引用，不能仅读去重后标题而丢上下文。

inspect 包括正文、表格、文本框以及页眉页脚、脚注、尾注、批注中的 w:t；不OCR图中文字，不把域代码、删除修订当朗读文本。若原稿有修订/隐藏文字/图片话音，需按原稿含义检查并报告未解析处，不声称已完整覆盖。read/inspect 的位置与字符范围仅对源hash有效。

## 范本通读与本剧取用

包内[有序通读索引](reference-reading.json)对应四份 Word，涵盖正文、表格与页眉页脚共 24,406 个有序位置。每份均以原文件指纹和每一位置、文字的有序指纹对应历史完整阅读底本。

```text
PY IO study-references --stage 2
PY IO study-references --stage 3
```

命令逐文件核对完整有序正文，输出当前 Word 里的连续段落及定位。可加 `--out RUN/work/本阶段范本镜例.json` 保存，随后打开并阅读其中的 passage。针对本剧情节需要，继续用 inspect 看其他连续片段，或扩大到原场上下文。用户要求这次重读每个位置时照办。报告中分别注明“复用同指纹历史通读”“本次实际读到的区间”。文件指纹或段落顺序失配时核对材料版本，按已授权的材料更新流程重读和更新索引。

从 v0.2.0 新建的批次，在阶段二、三的 review JSON 中加入 `reference_uses`。阶段二每份分镜范本各留一个可回查的选择，字段键为 `stage2_reference_1`、`stage2_reference_2`、`stage2_reference_3`。阶段三使用 `stage3_reference`。下面是一项的格式示意，first、last 是本次实际阅读的原件正文段落号，含两端、从零起。其他字段填本剧的制作集、段、镜、成稿原句，以及这个取舍怎样服务当下的戏。已经能在同框演清的戏可以举“保留”实例，静默戏可以举手、视线或环境声的承接。多份参考可以帮助解决同一镜。提交时程序逐份验证原文范围和所引成稿位置。作者负责判断方法是否适合这一场。

```json
{"reference_uses":{"stage3_reference":{"first":168,"last":201,"episode":"E01","segment":"S02","shot":"M005","quote":"她的手仍托着布边","decision":"分镜在切出前还没有放手，成品用镜末这只手交给下一段。"}}}
```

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
"setup":"全段持续设定及注明时点的现场安排","atmosphere":"已定画质和声音基调","tail":"末帧与下一起点",
"voices":[{"id":"V001","speaker":"原说话人标签","kind":"同期对白","start":1,"end":3,"text":"Model-authored English."}],
"shots":[{"id":"M001","start":0,"end":8,"framing":"已定景别","position":"已定机位","composition":"已定构图","movement":"已定运镜","action":"该镜实际动作阶段","expression":"原有表情","environment":"已定环境","sound":"已定环境/动作/配乐声或无","light":"已定光影特效或无","visible":"可见信息与切出状态","voice_refs":["V001"]}]
}]}]}
```

全局 shot ID 标识真实连续镜头。新批次一镜只归一段。只有历史契约已登记的跨段长镜沿用同一 ID 恢复。事件按实际起声顺序写。默认完整 V 只在一段起声，后镜的 voice_refs 引已播放的声音。仅适用的旧批次或经确认的[话音例外](#先保护再选择生成段)可跨段分写。分写时 text 只含本段实际播放片段，保留拼接空格，直接连接须还原 voices 中的同一句。话音例外不放开镜头跨段。

```text
PY IO check-timeline RUN/work/timeline-stage2.json RUN/work/voices.json
PY IO check-timeline RUN/work/timeline-stage3.json RUN/work/voices.json --against RUN/work/timeline-stage2.json
```

## 声画时序

自 v0.3.1 起，新批次在阶段二和三审读 JSON 的顶层使用 `cue_checks`。先通读原稿与成稿，登记明确约定的声画先后和直接剪辑。没有这类约定的场面可以留空。每行给出稳定的 id、kind、制作集 episode、段 segment、镜 shot，以及该阶段印在这镜里的原句 quote。第三阶段沿用二排的时序，替换成最终提示词的对应引文。计算发现语义与声轨冲突时，在首次出错阶段决定换切点、调整时长、采用合理省略，或准确写出话音跨镜。保留真实的创作选择。

```json
{"cue_checks":[
  {"id":"listen","kind":"cut_after_voice","episode":"E01","segment":"S02","shot":"M011","quote":"话落才切入柜台内侧","voice":"V004","edge":"in"},
  {"id":"hang","kind":"action_before_voice","episode":"E01","segment":"S03","shot":"M016","quote":"号码牌挂稳，她才报号","action_id":"A5","voice":"V008"},
  {"id":"wait","kind":"action_after_voice","episode":"E01","segment":"S03","shot":"M017","quote":"她等问题问完才开口回答","action_id":"A6","voice":"V009"},
  {"id":"reply","kind":"action_during_voice","episode":"E01","segment":"S03","shot":"M017","quote":"开口回答","action_id":"A6","voice":"V010"},
  {"id":"match","kind":"direct_cut","episode":"E01","segment":"S04","shot":"M019","quote":"切入站台的同形标牌","from":{"episode":"E01","segment":"S03","shot":"M018"}}
]}
```

- 新审查用 `action_id` 引定稿动作，`episode/segment/shot` 取动作结束镜，`quote` 引该镜对应动作所在行的成稿短句，须与 `proof`（跨镜取 `end_proof`，另有改写用 `action_phrasings`）同在一行。程序用动作全剧时钟与同原集的实际 V 发声区间比对。不得另填 `seconds`、`from_offset`、`from` 或自定起止。两阶段动作、话音、位置和承诺相同，允许成品等义改写引文。
- `action_before_voice` 核动作结束不晚于起声，`action_after_voice` 核动作起始不早于完整话尾，`action_during_voice` 核有真实重叠。上例回答动作 A6 同时等询问 V009 说完，并与本人回答 V010 相交。原稿要求抢话时不要强加整句后置，核实已经听到的词和本人的发声。嘴未入画不造口型证据。
- 若承诺仅涉及剪切，`cut_after_voice` 核完整话尾与本镜 `edge` 指定的切入 in 或切出 out。`direct_cut` 核 `from` 和本镜在全剧紧邻。切点不能证明镜内动作起止。
- 适用旧批次的 action_before_voice 和 action_after_voice 仍用正数 seconds、估演依据 basis 和已有的起镜 from、镜内起点 from_offset。沿用原稿保存的可用时间核算和两阶段偏移，不给旧批次另造动作。

## 动作与生成边界

本节适用于 `directing_version: 4`。其中“新审查”仅用于 `review_version=2`。七份绑定材料保留原始创作示范，涉及默认切分话音、拆长镜续段、按字数推算词级时码的旧做法不覆盖本节。用户仅交原稿即可。以下均为制作端内部记录。

### 从整场到成员镜

先在原文找出可见变化、声源、必要的先后和后文要用的事实。确定组要回答的问题，把声音和观众要看的对象分别排好。`attention` 每项照常写 `edit` 和 `reason`。涉及交接、动作结果、不可重演的状态或明确时间承诺时标 `action_required: true`。起始成员的 `shows` 指向同一个观看时刻，`actions` 写在该成员上。不要给每次眨眼建账。普通观察无须虚构动作。

```json
{
  "actions": [{
    "id": "A4", "moment": "W4", "start": 0.2, "end": 2.9, "basis": "text_estimate",
    "requires": [{"relation": "finish_before_voice", "voice": "V002"}],
    "changes": [
      {"scope":"present","entity":"key","field":"holder","before":"Ella.right","after":"Ella.right","origin":"source"},
      {"scope":"present","entity":"Ella.right","field":"pose","before":"open","after":"closed","origin":"source"}
    ],
    "uses": ["May.right"],
    "proof": "梅没有拿钥匙。她轻轻合上艾拉的手指，撤回手",
    "keep_together": true
  }],
  "boundary": {"kind":"prefer","reason":"撤手后听清她的回答，停在合拢的手上"}
}
```

上例仅示成员增量。假如 V002 在本镜 3.2 秒起声，则撤手到开口间隔 0.3 秒。不要将这个数设成全剧缓冲。

- `id` 全剧唯一，`moment` 引用起镜已拍出的观看时刻，`proof` 逐字摘取对应画面或声音栏。`start` 和 `end` 从本镜起点算秒。跨镜时给 `end_member` 写终镜的成员 key，跨组补 `end_group`，`end` 改从终镜起点算，并在 `end_proof` 写终镜证据。同一动作不能跨原集。编镜后动作表的时码统一为全剧秒，手稿仍用镜内秒。
- `basis` 写本次估时或实录依据。确有排演下限时可写正数 `min_seconds`。`uses` 仅列实际独占的资源，双人共同托住时可分别记手的占用，把物品持有人明确为共同持有。同一 `scope/entity/field` 依时间接续，`before` 必须等于上次 `after`。未移交可前后相同。现实、回忆、照片分开管理，跨集沿用同一现实状态。`origin` 说明来自原文或本次调度。
- `requires` 是可选数组。`finish_before_voice` 要求完成后才能起声，`start_after_voice` 等完整话尾，`during_voice` 只证明有实声重叠。三者均给 `voice`。`{"relation":"start_after_action","action":"A3"}` 以另一个动作完成点为准。
- 句中已有反应时用 `{"relation":"after_phrase","voice":"V002","phrase":"leave","occurrence":2,"offset":1.7,"time_basis":"按本次试读的第二个 leave 末音估算"}`。重复原词必填从 1 开始的 `occurrence`。`offset` 从整条 V 首次起声算，按实际词尾标记。没有依据就同时省略 `offset` 和 `time_basis`。程序只核到实际片段，词尾不确定时会留下复听提示。话音连续跨镜可从开始就只看听者、物件或目标，不要求先拍说话人。
- 打印稿换措辞用 `action_phrasings`，每项含 `id`、`shot` 和真实 `quote`，跨镜首尾分别给引文。它与 `watch_phrasings`、`cut_phrasings` 并行。证明用镜内摄制正文，不能拿段头、参考图或作者说明充数。

### 新审查的动作关系

`attention.voice` 只定位承载画面。仅观察时不必虚构动作。需要动作时标 `action_required: true`。只要 `moment` 带 `voice`，归在这个时刻的每条动作都要用 `requires` 绑定该 V。不同触发可在同一镜分写观看时刻。画面 before、after、during 对应完成再起声、话尾才开始、实声中重叠。听到句中原词就动用同词的 `after_phrase`，画面设 during 时还须与实声重叠。不要把跨镜连续的声窗当成动作已按时完成。

在 `requires` 中用其他动作的 `action` 编号指明下列关系，仅登记剧情需要的条件。共用动作可重复引用，时间只填在被引用的动作上。

| relation | 本动作应满足的条件 |
|---|---|
| overlap_action | 与指定动作有实际重叠，仅首尾相接不计 |
| start_during_action | 本动作起点不早于指定动作起点，且早于其终点 |
| finish_by_action | 本动作结束不晚于指定动作结束 |
| supported_by | 画内动作全程由另一画内动作支撑或提供动力，不得循环引用 |
| sound_at_start、sound_at_end | 声音动作分别在画面动作开始或结束时起响。可有声尾，须有声音栏证据。画外提前声、刻意无声按原意保留 |

例如 A1 贴墙，A2 下滑。若要求下滑中衣袖起裂且离墙前裂完，给起裂至裂完的 A3 写下列约束。不能只核三件事在同一镜。

```json
{"requires":[{"relation":"start_during_action","action":"A1"},{"relation":"start_during_action","action":"A2"},{"relation":"finish_by_action","action":"A1"}]}
```

**持有与释放。** 动作的 `scope` 默认 present。回忆与照片另设作用域，显式 scope 或登记占用时与该动作的 changes 一致。相互关联的动作和声音在同一时空。短时独占用字符串 `uses`。拿起以后仍占用，就把对应项写成对象，指定 resource、item 及释放动作 until。持续到全剧结束写 `"$end"`。用 `with` 指向持有的起始动作，限同一资源、同一物件的相容操作或释放。要等持稳再开始释放。当 `changes.field` 为 `holder`、前后值不同且 `after` 正是本动作独占的手名时，给该手写上述持续占用对象，item 用 `entity` 的原代号。下表的编号独立于上例。

| 动作 | 该动作内的 uses |
|---|---|
| A1 右手拿起手机 | `[{"resource":"甲.右手","item":"手机","until":"A3"}]` |
| A2 用右手持机接听 | `[{"resource":"甲.右手","item":"手机","with":"A1"}]` |
| A3 右手把手机放稳后松开 | `[{"resource":"甲.右手","item":"手机","with":"A1"}]` |
| A4 空出右手提箱 | `["甲.右手"]`，最早从 A3 完成时开始 |

换手就先给接手方登记新占用，从接稳到原手松开保持连续。省略普通经过要在分镜说明时间和释放依据。`uses` 管资源能否同时使用，持有人、姿势、地点的具体前后值仍按 `changes` 接续。需要惯性滑行的一段写清离手后怎样移动、向哪边、在哪里停，勿给滑行强加一直握住的手。

### 先保护，再选择生成段

普通独立生成时整条 V 只写一个 `playback`，允许穿过多个 M。整句及 `keep_together: true` 的动作内部禁止断段。原集末、`break_after` 剧情断点必须断开。可选 `boundary` 给出 `kind` 和 `reason`，`forbid` 禁止在本镜后断段，`prefer` 表示同样成本下优先，`select` 锁定经导演选定的自然停点。用户锁定整段时，在段内禁断、末端锁定，原集末无需重复锁定。确实不可牺牲的情绪或素材界限用硬约束。只修锁定成稿时保留原镜号与时间，对照原稿修表达，无法兼顾的明确交代。

除非已确认有连续外部音轨或明确允许以语义停顿分段，否则不得把长句改成几条 V。获准后才在手稿顶层加 `"voice_exceptions":{"V002":{"mode":"semantic_pause","reason":"两分句之间已有获准独立生成的停顿"}}`。另一种模式为 `external_track`。用同一 V 分写实际播放片段，保留拼接空格与顺序，不得同时改词。语义停顿不可截断单词，连续音轨在同一个镜末无缝接续。两个片段间只有一个真实镜末可用，遇多个候选须明选，其余仍禁断。无声段保留无声。超长或冲突回本场重新调度，不随意增删词或拖慢表演。

编镜器把 `packing` 同时写入镜序与时间线。`version` 为 4，`forbidden` 按镜号列保护原因，`preferred`、`selected` 和 `voice_exceptions` 分别保存偏好、确定断点和例外依据。实际选点在各段末镜。先满足时长、必断和禁断，再求最少段数，同数优先命中更多偏好，仍同分取能排完余镜的最远镜末。相邻两至三段可微调，保住已取的偏好、不减少 28–30 秒段数，用各段低于 28 秒的差值平方和比较短尾，平手再看贴近上限的段数和移动量。只移动整镜边界。单集内先定 5–30 秒生成段，生产分集在下一完整段会超 90 秒前收尾。无解回分镜处理，禁止篡改已派生文件。

### 回读每一段实际输入

首排和定稿快照有 `review_flags`。阶段二复查原稿、手稿和分镜正文，阶段三复查定稿和模型能看到的整份提示词。导出 Word 与 TXT 后，在技能根目录按实际阶段运行下列内部核对。`PY` 表示本机兼容解释器，`RUN` 表示本批次目录。

```text
PY scripts/verify_delivery.py RUN --stage 2 --flags
PY scripts/verify_delivery.py RUN --stage 3 --flags
```

`flags` 的键标识各复读位置。提交前重取本阶段真实结果。在 review 顶层 `continuity_checks` 逐条填 `key`、该键对应的完整原对象 `evidence` 和 `decision`。旧任务保持原字段、原顺序。新审查在这三项之外再填 `issue`、`quote`、`result`。不要只对首处命中签字，也不要在正文里打印审查记录。

- `issue` 写清照本处可能拍成的另一件事，`quote` 逐字取该项 `evidence.lines` 中足以定位问题的整行 `text`，说明涉事段镜与栏目。`decision` 写怎样保留或从哪里改。`result` 写修后或复读时实际读到的结果。例子是“可能把未接拍成退回”“保留右掌入画，切回确认对方双手原位”“钥匙一直在递出者掌中，动机仍未知”。实际引文和证据须从当次文件取得。
- 逐段从首帧排到末帧，再把标题、共用栏、镜内、声音、图注、切出和段尾关于同一事实的所有指令合读。对照定稿核否定、假设、谎言、回忆和真正的时点。程序只定位线索与版本，不能凭关键词确认语义。即使未命中也要读完。改动后更新相应意见，重查下一处依赖和后文使用。遗漏关键动作回分镜，纯转写问题改提示词。

### 可见状态与实际用图

阶段三每段首镜前独占一行“首帧 …”，最后一镜及播放行后独占一行“段尾承接 …”。共用文字只写全段常量。首帧写此刻能摆出的状态，镜内只演一次变化，切出与段尾交代结果或未完进度。不把场外物件、后得物品和未揭晓内容提前写进首帧。`segment_reviews` 每段除原证据外填 `opening`、`closing`。新审查抄这两行去掉栏名后的完整内容，`states` 按动作表的 `scope/entity/field` 逐项核对应的初始 before 和最终 after。跨段动作在开始段核起点、结束段核结果，中间由读者查接续。

```json
{
  "opening":"缆绳仍握在女孩手里。","closing":"缆绳落在地上。",
  "states":[
    {"edge":"opening","scope":"present","entity":"缆绳","field":"位置","value":"手里","quote":"缆绳仍握在女孩手里。"},
    {"edge":"closing","scope":"present","entity":"缆绳","field":"位置","value":"地上","quote":"缆绳落在地上。"}
  ]
}
```

- **边缘可见。** `quote` 用对应的 opening 或 closing 完整陈述。只摘“手里”无法证明“手里没有绳”。若原句用另一个指代、内部代号或等义表达，未原样包含 entity 或 value 时加 `equivalence` 解释主体、状态及时点，不可用解释抵消正文冲突。
- **边缘看不见。** 仍保留该状态的 edge、scope、entity、field、value。另写 `reason`、首次看清的 `shot` 与该镜含栏目名的整行 `quote`。初态要在本段内首次变化前或同一镜看清，末态在最后变化镜或之后，可延至后段。另一个地点的物件要到当地再写。全剧故意隐藏、无可见镜时，用 `reason`、原稿位置 `source` 与原文 `source_quote` 代替镜号和摄制引文，不能虚构画面。
- **再次可见。** 反打、遮挡或切回后仍看不清就继续等待。需要追踪时，在该状态的 `reappearances` 数组按顺序写 `shot`、该镜整行 `quote`、`reason`、当时最新的 `value`。必要时同样说明等义。核实中间若有转手就按新持有人接。照片、回忆和现实按各自时点续接。
- **实际用图。** 无图不生成图号，不用填图表。只把本次实际采用的可读图片副本存入 RUN。每段的 `assets` 逐图写完整 `id`（如 `@图片1`）、`role`、本段含该号的 `quote`、指向 RUN 内真实文件的 `path`（可用相对 RUN 的路径）、其 `sha256`、适用镜号数组 `shots` 与核过内容及适用时点的 `decision`。`@图片1` 和 `@图片10` 分开取证，不能用同一前缀替代。每段登记实际用图，同一编号跨段仍须对应同一文件指纹。非标准图号要核准再写。按实际提供顺序核图，区分面部、服装、伤处、场景、手中物和姿势。看不清或时点冲突的图不作对应依据，不可读注明影响。
- **仅恢复旧稿。** v0.4.0 的 opening、closing 和 states 沿用原首尾引文规则，assets 沿用 id、role 和 quote。其他字段按建批约定，禁止混填新版依据。

## 整剧首排与二排

### 按剧情组编镜

v0.4.1 与 v0.4.0 的 `directing_version` 都是 4，前者另有 `review_version=2`。v0.3.4 的值 3 按原约定恢复。先封存原稿事实 source-facts，再登记组内观看对象、真实话音和每个切留理由。首排、两份分读、二排与定稿使用[当前入口与完整格式](首排与分读.md)。v0.3.3 批次记录值 2，沿用原有结构化观看时刻和两份分读。下文值 1 的例子用于恢复 v0.3.2 的字符串 attention 和小组手稿。新旧共用原文定位、组界、声音、整镜顺排和成品打印规则。

v0.3.2 新批次在状态内记录 `directing_version: 1`。先完成英文稿及阶段二的上游阅读。场次、待回答的剧情和组内观看顺序先于镜号形成。按下列顺序工作，每个文件都属于本次剧本。原集较长时可分场写草稿，用现有 `checkpoint` 保存各份真实手稿和下一场，再按场序汇总。

```text
PY IO source-plan RUN RUN/work/原场与组.json
PY IO first-cut RUN RUN/work/组内首稿.json
PY IO first-view RUN --out RUN/notes/首排读者稿.txt
PY IO first-read RUN RUN/work/首排读评.json
PY IO final-cut RUN RUN/work/组内二稿.json
```

**原场与组。** 在下节原文登记的每场补入原集 `episode`、连续排演 `staging`、按叙事顺序的 `groups`。组号在本剧内唯一。每组给真实原文短引 `basis`、观众正在等什么 `question`、触发的台词或动作 `trigger`、落定的可见或可听证据 `payoff`，以及按顺序写的观看重点 `attention`。纯过场也可把一次过渡演成一镜。相邻自然场若在一个连续镜内交接，镜头只在一处写；另一场用 `shared_group` 引同原集相邻场的那组，并保留自己的 `groups` 数组（可空）。交叉剪辑按出现顺序登记连续的原场片段。下例原稿位置仅作格式演示。

```json
{"scenes":[{"id":"A","source":"text#line00000","episode":"E01","points":[],"staging":"女儿在取景器后等母亲坐好，凳脚声让她抬眼，母亲掸净身边的空位。","groups":[{"id":"G1","basis":[{"source":"text#line00000","quote":"母亲掸净空凳"}],"question":"母亲给谁留了位置？","trigger":"凳脚声让女儿抬眼","payoff":"空凳被特意掸净","attention":["女儿循声抬眼","母亲身边空凳的凳面"]}]}]}
```

对原稿已经登记的关键变化，在承载它的组里用 `point_ids` 引事项号。同场只有一组，或原文短引能唯一对到一组时，工具可自动关联。一个变化的触发和结果分属两组，就在两组各列同一事项号。跨场共镜只共用组界那一镜。二排新发现的变化在修订计划及对应的 `added_points` 登记，后续引文始终能追到原句、组和成员镜。

**组内手稿。** 顶层为 `{"groups":[{"id":"G1","shots":[…]}]}`。每个成员用组内稳定的 `key`，重排和移切点时沿用原代号。填写 `duration` 秒、镜末已演至本组第几处观看重点 `through`（从 1 起）、实际切在哪一下 `cut_on`，再给下例中的十项制作文字。可以一镜演完多个重点，也可用连续几镜兑现同一重点。明确换机位硬切就另写一个成员。只在剧情必须断段的镜上写 `break_after` 及依据。例如上组可先写“循声抬眼”镜，through 为 1，再写“看清空凳”镜，through 为 2。下例是同组在另一种构图中一镜完成的完整手稿。

```json
{"groups":[{"id":"G1","shots":[{"key":"听见并看清","through":2,"duration":8.5,"cut_on":"母亲的手离开掸净的凳面","framing":"双人中景","position":"取景器侧后方","composition":"女儿的侧脸在前，母亲和空凳在后","movement":"随女儿视线移焦到凳面","action":"女儿听到凳脚响才抬眼，母亲把凳面掸净","expression":"女儿视线离开取景器停在凳面","environment":"照相馆背景布前","sound":"凳脚擦地一声","light":"同侧窗光","visible":"母亲身边留出一张干净的空凳"}]}]}
```

有发声时在起声的成员镜内加 `playback`，如 `[{"id":"V01","start":0.3,"end":4.8}]`。时码以该镜起点为零，话尾可以越过组界和多次切镜。说话人、类别、完整英文取自本批 `work/voices.json`。新批次只在实际起声镜写一次整条话音。只有旧批次恢复或[已核准例外](#动作与生成边界)按真实段界分写 `text` 并保留拼接空格。工具根据重叠时段关联画内镜号。没有发声的成员可以省略 playback。

**全剧首排与读评。** `first-cut` 按组和成员的实际顺序编 M 号，再调用整镜顺排，给出 P 制作集、S 生成段及段内时码。它封存原稿和英文稿指纹、预定组界、全部手稿、组内代号到总镜号的对应、时间线与声轨。比如同组先后两镜各 20、15 秒，可以落入两段，仍查回同一个剧情结果。实际排段还会计入前后相邻镜。

首排一冻结即单独评价。`first-view` 输出完整声画和场次范围；提供给读者的文件隐去组题、预期答案、总镜数和作者自评。先逐场复述，再读原文，逐场记录所见、所引镜号、镜内原句和原稿依据。使用 `first-cut` 返回的哈希填写 `first_cut_sha256`。有独立读者写 `independent`，作者隔稿自读写 `self_read`。`clear` 表示该场表达成立；`revise` 另填 `issue`，说明会误拍什么。命令列出的连续单镜组所在场补 `boundary_read`，说明相邻结果是否各自落定，可保留或重划。通过状态只核查读评范围与证据来处，实际理解由读者判断。

```json
{"first_cut_sha256":"填写本批首排哈希","mode":"self_read","scenes":[{"scene":"A","readback":"女儿听声才看见母亲替她留了位置。","basis":[{"source":"text#line00000","quote":"母亲掸净空凳"}],"shot":"M001","quote":"女儿听到凳脚响才抬眼","status":"clear"}]}
```

**二排与回修。** 从首排手稿继续创作，沿原声逐项决定留镜、改镜位、拆合或移切点。若剧情组定义或所含成员改动，在二稿顶层写 `changes`，逐项列旧组 `before`、新组 `after`、具体理由 `reason`。如将 G2、G3 合为 G23，分别填 `["G2","G3"]` 和 `["G23"]`；组内加一镜则两边都填原组号。单纯移动切点可在逐场复核中解释。若改组、发现漏场，另给 `final-cut … --plan 修订原场与组.json`，包含全剧有效场序、组序及原场的原始引文登记。新发现的场和变化仍按下节登记到二排审读。首排前就需修改计划时用 `source-plan … --changes 改组依据.json`，该文件为同格式的改组数组，旧计划随状态存档。

`final-cut` 输出 `work/director-groups.json`、`work/shot-order.json`、`work/timeline-stage2.json`，可从同一手稿重建。阶段二由这些数据写完整正文，每镜在“镜末”写清定稿的实际切出时刻。读者在首排指出的每个问题，在二排 review 顶层的 `first_read_resolutions` 中按场给出 `scene, decision, episode, segment, shot, quote`，引本场定稿正文。原文明确要看清同一连续动作，可在有关原稿 point 登记 `view: "same_shot"`；明确直接切入则登记 `view: "direct_cut"`。在分镜正文和成品分别指认这两处事实，连续时落在同一镜，直接切换时落在相邻两镜。阶段三沿用完整二排，逐项核成品里实能看到或听到的片段。

把组内确定的 `cut_on` 写成一个简短、可拍的动作或状态。二阶段“镜末”和三阶段“切出画面”都可以带入这几个词并展开。需要等义重写时，在本阶段 review 的 `cut_phrasings` 逐处列 `shot, cut_on, quote`，分别指向本镜定稿的原切点和实际印出的连续短语，读者核实仍是同一下。二排封存后要重作，用 `revise --stage 2` 保存旧定稿，继续使用最早的首排和读评。改译稿从阶段一回修并重做其后的首排。带走整个批次即可凭相对路径恢复。

### 原文登记与成稿落点

状态含 `source_plan_version: 1` 的批次执行下列交接。新建状态的 `package_version` 记录制作开始时的版本，七份材料的指纹与原稿副本一并保留。迁移带这种记录的批次时使用支持该契约的包。先读完整原剧本与阶段一成稿，在分配镜号前保存原稿登记。

```text
PY IO source-plan RUN RUN/work/source-plan.draft.json
```

`scenes` 按自然场登记。每个场有唯一 `id`、原稿起止位置 `source`、`last_source`（省略时为同一位置）及 `points` 数组。单独写一项能保护剧情意思的变化。一项可引用多个真实段落，同一段也可支持多个不同事项。纯过场可用空数组。所有有文字的位置应归入原场范围或附有理由的 `context_ranges`，后者用于目录、页眉、附录等。位置来自本批原稿的 inspect。下列为字段例。

```json
{"scenes":[{"id":"站台","source":"text#line00001","last_source":"text#line00003","points":[{"id":"袖口","basis":[{"source":"text#line00003","quote":"铃响后，她才松手"}],"expect":"铃响前手还握着，铃响后才松。"}]}],"context_ranges":[{"source":"text#line00000","reason":"剧名"}]}
```

命令冻结原稿指纹、英文稿指纹及登记，重复提交同一内容可安全恢复。随后 `first-cut` 的各场 id、source 与这份登记一一对应。旧批次没有此标志，依建批时的契约续做。

阶段二 `scene_reviews` 的现有字段照填。每个登记事项在所属场的 `points` 中处置一次。二排新发现的变化先放进该行 `added_points`，格式与原始登记相同，然后在 `points` 中举证。初排漏了整个场时，在 review 顶层 `added_scenes` 按登记格式附上新场，再写对应的 scene_reviews 行。可以让相邻两场共用一镜。原稿中确属说明、或已有另一项表达同一事实时，可用 `status: "context"` 或 `"merged"`，给出 `reason`、原文 `basis`，合并另指向有真实镜内依据的 `into`。

```json
{"points":[{"point_id":"袖口","evidence":[{"part":"握着","episode":"E01","segment":"S01","shot":"M002","quote":"手指仍扣住袖口"},{"part":"放手","episode":"E01","segment":"S02","shot":"M003","quote":"铃声一落才松手"}]}]}
```

阶段三每个 `segment_reviews` 行的 `point_evidence` 只列本段实际呈现的事项。照二排保留 point_id、分步及制作集/段/镜，quote 改引本阶段镜内真正印出的文字。多项可共用一镜。每项仅有一处证据时可省略 part。二排未指定分步名时按证据数组顺序从字符串 "1" 编号。单个镜内同项有多个分步时，阶段三必须明确对应哪一步。分镜和提示词可以等义表达。

```json
{"point_evidence":[{"point_id":"袖口","part":"放手","episode":"E01","segment":"S02","shot":"M003","quote":"铃响后，手指从衣袖上松开"}]}
```

段首简介、制作笔记、别的同号镜都不能替代该镜正文。程序核对原文、已登记项目及其证据去向。原稿里还有什么没登记、从这个机位能否分辨表演，仍由读者全文复核。普通阶段二返修保留最初登记与首排。阶段一回修或第二阶段参考变更，登记与首排一并归档。阶段三只读取本次已提交的二排审读快照。实际原稿字节更换时另开批次。

**旧批次入口。** 阶段二带 `director_pass: 1` 且状态没有 `directing_version` 时，仍提交当时制作的时间线与原场清单。在 work/voices.json 中列出首排实际话音。时间线格式与 timeline-stage2.json 相同。原场清单逐场给出 id、source、first_shot、last_shot 和 intent。

```json
[{"id":"场一","source":"text#line00001","first_shot":"M001","last_shot":"M003","intent":"女孩先看见门已开，听完请求后才选择留下。"}]
```

```text
PY IO first-cut RUN RUN/work/首排时间线.json RUN/work/原场.json
```

命令保存完整首排，返回场次、镜头数和原声跨镜概况，供导演定位需要细读的段。二排保留或改变镜数都可以，首排与定稿逐场回查。阶段二原有 scene_reviews 每行保留 source、first_shot、last_shot、decision，另填对应的 scene_id，以及 evidence_shot、quote。quote 为该镜实际印在分镜动作、反应、声音或镜末等描述中的连续片段。decision 写清实际比较过的两种拍法及选择，或连续镜应保留的原稿依据。场次得到完整复核才提交。阶段三的 segment_reviews 每段原有 episode、segment、evidence 之外同样填写 evidence_shot、quote，引用本段成品正文。程序核对首排确已保存、计划中每场都被回应、引用确实出现在指定镜头；影片是否讲清楚，仍需依据原文读稿。

首排返回 three_repeated_fields，列出“动作、表情、可见画面”三栏同文的镜头数量和首批位置。逐处回到原场，把实际发生的动作、演员的反应以及从这个机位能看见的结果分清。确需让同一个可见动作承担全部信息，例如有意守在静止的手上，可保留这镜；在阶段二 review 的可选数组 `repeated_field_reviews` 写 episode、segment、shot、reason 和 quote，引用该镜成稿说明为何留镜。通常修清分镜后无需这份数组。检查只识别三栏重复，语义相似的套话仍须导演复读。

已有批次延用创建时的提交约定。正式回修阶段二时沿用已保存首排作为对照；阶段一原稿或英文回修后按更新的上游重新保存首排。

## 阶段完成与回修

### 原稿明列的画面与拍法

用 `PY IO source-anchors SOURCE` 查看原稿里的编号画面和独立成段的“镜头安排”“运镜与转场”等拍法，以及“最后一镜”等首尾镜要求。加 `--out RUN/work/source-anchors.json` 可保存带正文与定位的清单。自然场清单可以合并连续行动，原稿点名的每项拍摄要求仍各自核到成稿。没有这些标题的剧本依自然场次和文中实际措辞复核。

有显式条目时，在 `RUN/work/source-checks.json` 以数组保留每一原文位置、成稿镜号、该镜逐字引句、这项要求如何在一镜或连续数镜成立的说明。引句取自分镜 Word 实际打印的动作、镜末等镜内文字，也可取该镜的起声行。多个原画面或拍法可以落在同一镜，保留真实拍摄关系。经核实属于表格索引、附录复述或弃用稿的条目，可写 `context_only: true` 并在 `decision` 写具体来源和理由，这些例外单列给读者。正常阶段二提交自动核对每个明确位置和镜内引文。遇到识别范围以外的原文拍法，以逐场二读和独立读稿核对。

```json
[{"source":"text#line00006","evidence_shot":"M004","quote":"她松开纸的右下角","decision":"手指松开后纸边才完整可读，下一镜接对方视线。"}]
```

## 成品定位行

第二、三阶段成品沿用以下定位行。每个制作集、生成段和实际镜头各有标题。新排一个镜号只归一个生成段，只有原契约允许且已经记录跨段镜号的旧批次才按原号接续。时码为当前段的本地时码。镜头动作和镜末各独占一行，此外照常写齐摄影、环境、声音、反应、光影等正文。两阶段动作和切出可以等义表达，不用标题或清单代替镜头正文。

```text
制作集 E01 | 本集标题
生成段 S01 | 00:00.0 起 | 8.0 秒 | 本段标题
M001 | 00:00.0—00:08.0 | 8.0 秒 | 中景
动作　此处写该镜实际动作
镜末　此处写切走时可见的状态
原声 V001 | 甲 | 现场对白 | 00:01.0—00:03.0 | “I can wait.”
```

阶段三沿用集、段、镜标题，将“动作”“镜末”“原声”分别写成“主体动作”“切出画面”“实际播放”。普通跨镜对白只在起声镜完整印一次。二、三阶段每个承接中途声音的后镜都在声音栏标原 V 号、说话人及截止位置。另以在段内 5.3 秒结束的 V001 为例，可写“声音及接续　甲在画外接续 V001，至段内 5.3 秒”。不要在其他栏目再印可被朗读的正文，不用非标准播放行。原稿确实重复的话按各次核准编号播放。旧批次或已核准的跨段例外按时间线逐段写实际片段，保留引号内的拼接空格。静默段无播放行。标题使用时间线原 ID，ID 不含空白和分隔符。时间和时长用实际精度。

新批次在原有 review JSON 里放入真实二读记录，无需另交一份审稿表。阶段二的 `scene_reviews` 每行取一个原场，写原稿 inspect 给出的真实段落位置、该场首末镜及具体取舍。交叉剪辑可为同一场写多行，同镜覆盖两个原场时也可共用镜号。全部区间合起来覆盖全剧镜头。阶段三的 `segment_reviews` 每个实际生成段一行，写单独读该段后能从哪一镜还原什么动作、信息或声音，以及它如何接续。引文出自镜头标题之后至镜末为止的摄制文字，或在该镜起声的播放行。段后说明另行排印。契约 4 还须加本节前述首尾引文、适用的状态和复读线索。下例的编号、动作和引文须换成当次成稿中的实际内容。

```json
{"scene_reviews":[{"source":"text#line00001","first_shot":"M001","last_shot":"M003","scene_id":"A01","decision":"M002 听清最后一个词后才松手，承接前镜尚未完成的动作。","evidence_shot":"M002","quote":"她的手指离开帘边"}]}
```

```json
{"segment_reviews":[{"episode":"E01","segment":"S01","evidence":"M003 她仍扶在帘边，下一段首镜可以从这只手的原位置接入。","evidence_shot":"M003","quote":"她的手仍扶在帘边"}]}
```

程序核对来源位置确有文字、镜号区间覆盖、逐段记录完整；是否遗漏了原文中的自然场次、引证是否真正成立，须对照原稿审读。

新批次第二、三阶段正常 `commit` 会自动核对两种成品的正文一致，并逐段将这些行与时间线对上。从旧版本迁入的批次按创建时的成品格式续作。单独回放已有上述版式的成品时，在包的 scripts 目录执行以下命令。

```text
PY verify_delivery.py RUN --stage 2
PY verify_delivery.py RUN --stage 3
```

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

## 逐镜顺排

契约 4 由编镜器从成员手稿自动派生完整 packing，下方简例只示旧格式。按原剧集和叙事顺序将定稿镜号、实际表演需要的秒数写入 `work/shot-order.json`。每个原集用一个稳定的 `id`。同一原集拆成制作分部时，各分部时间线的 `source_episode` 填这个原集 ID。对白与同步动作按实际经过的时间计算，跨镜的同一句只占一次发声时间。单镜超过 30 秒先回分镜重选自然切点并记录新的镜号。

```json
{"episodes":[{"id":"E01","shots":[{"id":"M001","duration":17.2},{"id":"M002","duration":12.8},{"id":"M003","duration":8.1}]}]}
```

示例在可断处排出前两镜 30.0 秒和末镜 8.1 秒。整镜按顺序累加，完整表演和保护条件优先。必要的剧情断点在该镜加 `break_after` 并写明具体剧情理由，按相同镜号与理由写入时间线顶层 `story_breaks`。一集结束自动收段。分部只在已定的生成段之间选边界。第三阶段沿用第二阶段的段界和时码。旧版或经核准例外的跨段英文只在两边分别印出实际说到的部分，按原顺序连起来应逐字还原。绑定操作提示词提到的超长镜技术续段仅供恢复适用旧稿。新排不得拆同一 M 跨段。

```text
PY scripts/pack_shots.py RUN/work/shot-order.json --out RUN/work/segment-plan.json
PY scripts/pack_shots.py RUN/work/shot-order.json --check RUN/work/timeline-stage2.json
```

新批次提交时按镜号、镜长、原集与可核查的剧情断点复算段界。逐段明细标注收段原因，汇总总秒数、段数和总镜数。28–30 秒占比只用来了解排期。

以下为旧批次顺排法。新批次使用[动作与生成边界](#动作与生成边界)的约束。旧批次可生成段沿用 5 秒下限。先选能装下的最远镜末；若这样会让剩余镜头无法组成 5–30 秒的段，才把边界回退到仍能让后续合规的最近镜末。明细标为 `short_remainder`。一集或确须独立的剧情整体不足 5 秒，或整镜怎样组合都无解时，指出具体镜号，回第二阶段审看切点。表演时长、英语语速和镜头顺序各按剧情保留。

## 已导演镜头组合段

在同一组内，用从零起算的秒数保存各镜 start、end 和已定的全部制作字段。在 director-groups.json 的 groups 数组按播放顺序保存组，每组含 id、duration、shots。镜头字段与 timeline-stage2.json 的 shots 相同，组内采用相对时码。若同时保存 voices，使用全剧起点为零的 start、end，并沿用实际各段的 id、speaker、kind、text；旧批次或例外的跨段断句沿用已经定好的播放片段。

v0.3.2 起的批次提交时自动从封存的组内手稿复编核验。单独核验时传入状态中 `final_cut.path` 指向的快照。

```text
PY scripts/verify_shot_groups.py RUN/work/director-groups.json RUN/work/timeline-stage2.json --cut 封存的定稿快照.json
```

旧批次使用以下命令。

```text
PY scripts/verify_shot_groups.py director-groups.json timeline-stage2.json
```

脚本还原全剧时间轴，对齐镜号、起止、制作字段与原定声轨。契约 4 从原手稿重新计算动作、声音、切点约束与段界。旧批次或已核准例外中同一句跨段的相邻片段按原始时码和原文拼回检查。旧稿中同一长镜的历史接续仍可计作一镜。新排时每个真实镜号只落在一个生成段。有意新增反应镜或延长表演时，先修原镜头组，再按新定稿重排和核对。
