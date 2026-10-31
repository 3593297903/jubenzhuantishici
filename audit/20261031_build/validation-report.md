# 三阶段工作流建设与验证结果

2026年10月31日 Asia/Shanghai。项目、真实小样和全局安装完成；未启动整部剧生成。

## 交付位置

|内容|实际位置|
|---|---|
|项目使用、恢复、材料更换说明|E:\shju\README.md|
|项目skill|E:\shju\skills\short-drama-script-to-video|
|全局skill|C:\Users\Administrator\.codex\skills\short-drama-script-to-video|
|真实小样六份完整DOCX/TXT|E:\shju\examples\test-run\deliverables|
|六份小样打包|E:\shju\examples\三阶段真实小样_六份成品.zip|
|安装文件清单与哈希|E:\shju\audit\install_20261031_130932_568\installation.json|
|安装后独立读取与哈希复核|installation-verification.json|

有效技能包13文件：SKILL.md；agents/openai.yaml；assets的参考剧本1/2/3.docx和参考提示词1.docx；references的三TXT、material-index.md、workflow-contract.md、resources.json；scripts/workflow_io.py。逐文件字节数和SHA-256见package-manifest.json。没有安装原始主剧本、本剧专用设置、测试代码、缓存、成品或备份。

## 材料与读取

八份源文件均存在、可读，实际SHA-256与任务书全部一致。七份固定资源绑定及source/package指纹在技能references/resources.json。翻译提示词为source-20261031（仅话音中译英v1.2正文，无版本标题），原字节保持；三份分镜参考和一份视频参考也是source-20261031，原字节保持。

三份TXT已完整读取；四DOCX已完整提取正文/表格及相关附属文字，并分批实际阅读、补读输出截断区域，不能把提取成功等同阅读。阅读覆盖：参考1共7902非空记录，参考2共1218记录，参考3共4607记录，视频参考共9861记录。精确重复段落采用已读全文的有序位置引用，保留原位置与上下文；所有不同正文实际读过。证据为reading-main.json、reading-reference1.json、reading-reference23.json、reading-video-reference.json与video-reference-line-map.json。

示例主稿完整阅读1088非空记录/1095正文段落，识别重复第九集、历史命令、异写、掌心施法及混写发声边界。它只作本次示例，未安装成默认原稿。

## 授权接入差异

改剧本提示词采用source-20261031+integration-v1：只绑定阶段一完整成品与三份参考，适配缺参考行为，保留原有英语、明确必要新增话音用英语并登记，以及4—15秒尾段处理。改提示词提示词采用同接入版本：只删除旧剧名残留首行，绑定阶段二和指定视频参考，适配缺模板行为，锁定分段及具体问题回修。各7处目标替换以patches.json逐处记录，并有unified diff。

验证程序从审计原文按授权补丁重算，结果与实际工作副本完全相等，未顺手润色其他条款。B/C工作TXT保存为UTF-8 LF，源CRLF原字节保留在originals。第一份翻译指令没有升级为v1.3、没有改写自然度条款；总控只补完整DOCX和TXT交付要求。

## 真实小样结果

选原稿word/document.xml p00244—p00287完整走廊交谈：克莱尔主动追上莉娅，道谢、讲述观察之眼与火球收缩，再邀请组队，莉娅答应。与此前练习场议论和随后庄园书房隔离。44段、17条同期对白均实际由当前模型翻译、审读，并在原DOCX场景副本按字符范围写回。

中途在V001—V008保存真实累计Word和位置/译名状态，另进程status、重读累计正文后按V009继续，最终17处唯一替换。scope核对证明所有未授权文字、段落/run/表格/样式结构及未改ZIP部件保留，原稿副本未覆盖。对应证据在小样work/translation-patch.json、stage1-scope-check.json、checkpoints、history及review-stage1.json。

第二阶段实际读取完整第一阶段成品后结合三参考设计：7生成段，18真实连续镜头，21跨段镜头阶段，全场预估84秒；段长12/12/14/14/11/12/9秒。第三阶段分三批实际读全第二阶段271记录，再拆分制作字段；保存后完整回读456行。未从摘要或模型记忆接稿。

V006与V009跨段后19条实际播放片段拼接还原17条原话音；V007跨镜不断声，后镜只标接续；M006/M009/M016跨段仍算同一镜。第三阶段英语、说话人、声音类别、镜号、摄影、动作状态与时间和第二阶段一致；没有新增对白/情节、施法、魔法、源视频/音轨/参考帧绑定。声音正文与已锁数据核对和模型连续性审读均留记录，程序不代替剧情或表演判断。

三个阶段均已commit为完整小样，DOCX/TXT正文完全一致；JSON状态记录真实上游指纹、全稿覆盖、语义/范围/连续性审读和成品hash。见verification.json、sample work/state.json、review-stage1/2/3.json、stage3-checks.json、stage3-trace.json。

## 程序与独立回归

11项unittest通过，日志tests-final.log。覆盖中文/空格/括号路径、分散在run与表格中的话音、动作内嵌话音、已有英文与非话音保护、原稿及已存在输出覆盖拒绝、错误hash/范围/重叠、DOCX/TXT完整等值、阅读门禁、进度快照与恢复、累计文件变化提示、跨段拼接、实际起声顺序和回修备份/下游失效。

skill-creator独立审阅发现的三个确定性问题均修复：按数组顺序掩盖真实声音逆序、非相邻复用镜号低报镜数、第一阶段误重建Word仍可能提交。修复后4项独立回归通过：同段M1-M2-M1拒绝、相邻跨段同镜允许、合法精确写回提交允许、同全文重建Word提交拒绝。阶段2/3还检查交付正文按顺序实际包含播放片段；摄影与状态仍由模型审读。证据在independent-skill-review.md与independent-regression-v2。

回修新行为专项测试通过：保存DOCX/TXT和patch、scope、voice、timeline、review旧版本及hash，失效受影响阶段与下游，保留未受影响阶段和输入。输入或资源变更不继续使用旧完成状态。

项目和全局的原版quick_validate.py均返回Skill is valid。bundled Python缺PyYAML，校验器改用环境已有C:\Python314\python.exe及已装PyYAML 6.0.3；无任何依赖安装。DOCX工作始终用已加载的bundled Python/lxml/python-docx。

## 安装与保护

13:09:32通过require_escalated正常权限执行项目install_skill.ps1，目标原先不存在，仅创建指定全局技能目录并复制13文件。安装记录和安装后逐项hash均与项目清单一致。在audit工作目录直接运行全局脚本读取七份资源成功，确认包不依赖E盘项目或桌面源材料。全局quick_validate通过。

安装前后八源文件哈希不变，short-drama-voice-translate与short-drama-adapt-localize完整文件树哈希不变；未写入transdrama或任何其他技能。源备份在originals，旧技能before/after清单在old-skills-before/after.json。全局原先不存在，故无需同名旧包备份。

## 验证限制

已实际尝试官方render_docx.py，环境未提供LibreOffice，soffice.exe不在PATH；随后其临时目录清理还发生受限token WinError5。未产生PNG，未逐页检查。第三阶段失败日志在sample notes/stage3-render-attempt.txt；正文/结构/样式保护检查与视觉排版检查分开记。没有安装组件或调用桌面Office。

尚未做整剧运行、真实配音、拍摄或视频效果验证；84秒为表演预估。本次未自动启动整部《魔法学院》。全局文件安装、资源读取、规范与hash已验证，当前聊天没有动态技能目录刷新接口，未验证应用UI自动发现或从选择器实际调用。若当前聊天未显示新skill，可新开聊天调用，不要求预设重启，不修改应用数据库。
