# 独立技能审阅

当前状态：初审两项P2均已修复，独立回归4项全部通过。下面保留初审依据，末尾记录修正后验证。

审阅者：reference1_forward_review。日期：2026-10-31。仅审阅代码与文档，未修改技能主文件、源材料或旧技能。

## 通过项

- 已读取入口、工作契约、材料索引、资源绑定、UI元数据及实际辅助脚本；将三份包内TXT与只读原始副本逐行比对，差异限于任务书授权接入。
- 翻译指令原始字节及SHA保持不变；没有将v1.2换为v1.3。阶段2仅改主稿/三参考绑定、缺参考行为、原定英文保护、新增英语及4秒下限解释。阶段3仅删除旧剧首行、绑定第二阶段/指定参考、统一回修和分段规则，没有顺手润色无关语言方法。
- 原稿识别明确使用当前附件/路径/粘贴内容；仅确有缺失或版本歧义时询问，不把SKILL说明或示例主稿当输入。用户指定范围优先。
- 三阶段要求实际读取已保存完整成品，读回执按当前文件hash与全部记录覆盖核验，阶段内可分批、阶段全稿完成审读后方可交接。程序不创作、不估语速，不把提取成功当审读。
- 原DOCX范围写回以源hash、实际位置及before文本确认选区；跨run支持。未改ZIP部件字节与段落/run/表格/样式非文本XML有独立保护检查。步骤1禁止抽纯文本重建Word。
- 回修规则明确：译文错误回一，制作设计/状态/时间问题回二；保留旧成品，失效下游。资源变更要求从最早受影响阶段回修；输入更换建新批次。
- PACKAGE由脚本自身位置推导，资源相对定位；入口/契约不需要E盘、桌面来源或旧技能。resources中的patch_audit只是项目审计元数据，实际资源读取只用path。
- 本剧短杖规则未固化到通用入口，默认不做配音、视频或整剧媒体生成。

## 可复现问题与最小修正

### P2 非相邻同镜号会通过并低报真实镜数

位置：`scripts/workflow_io.py` 的 `check_timeline`，shot_ids集合计数分支。契约称全局ID标识真实连续镜头、跨段同镜才沿用，但程序未检查重复ID是否属于连续边界。

内存调用实测：一个8秒段使用M1 0–3、M2 3–5、M1 5–8，其他字段均齐全且两条话音时序正确，函数成功返回 `shots=2, shot_phases=3`。实际有三个切换后镜头段，第三个M1不是前一个M1的无切镜接续。可令镜头统计及二三阶段锁定记录掩盖误复用镜号。

最小修正：同段ID不重复；跨段ID只可复用上一段的最后ID，且必须位于下一段第一镜的接续阶段；已被其他镜号隔开的ID不可再次使用。增加一个非相邻重用失败和一个合法边界接续通过的行为检查。

### P2 第一阶段完成门未强绑定范围写回证据

位置：`commit` stage==1分支。当前只检查DOCX/TXT正文相等、voices文本子串和source_locations非空，再保存完成状态。`patch`自带保护检查很好，但commit不核对成品确为该选区写回产物，也不要求或复核scope报告。因此误用export把DOCX重建、或误改非话音后生成匹配TXT，仍可能在填好人工review后完成；契约中的强保护步骤会变成仅靠人工记得执行。

这是代码路径审阅，未为此创建伪成品或篡改真实小样。最小修正：第一阶段提交读取本轮patch，针对input副本重新生成临时产物并核对实际成品的全文及所有非授权包结构，或提供等价独立验证函数；将源hash、patchhash、成品hash与保护结果收入完成审计。保持模型负责话音范围是否选对，勿声称程序可判全部话音。

## 已观察到的并行修正

审阅期间`check_timeline`新增实际start排序检查。先前发现的话音数组顺序正确但start逆序问题，最新内存复测已按 `Voice events are not in chronological order` 拒绝，不再列为未解决问题。

## 验证边界

本审阅验证指令、补丁、文件保护机制与可复现时间线行为；未替代主代理的小样成品审读、整剧运行、逐页渲染或真实媒体测试。覆盖完整参考1的独立证据见同目录reading-reference1.json。

## 审阅快照哈希

- `SKILL.md` `5356e02470341cd6dd1eca1e522c2c74d275d7267402b31f95b8c1fe51289d6f`
- `references/workflow-contract.md` `fba1c8d3d60e10aa3afe2441486ae1597fc291c5d3e3a4a95a4189e2275d77df`
- `references/material-index.md` `b08caeb6ae0ae4de9f203c2e6f822163d483f421dbc6081541260c31e933199a`
- `references/resources.json` `1d1cd4c5dd464a432954c4825078796555b92cdb66d894c62a89629f31a4ab75`
- `references/中文转英文提示词.txt` `daef1b865c641722302a1768a6f95dfcdcdf341a139b85e9708f3481291e2603`
- `references/改剧本提示词.txt` `023d3e5db05bca4a17a7802b0d360c3f50940aaf73d9567bc4103592e3e5567d`
- `references/改提示词提示词.txt` `ea560da3679fc5d81d08b5f3770b9e05ecd317be11784e11fa8f362391b3c3f0`
- `agents/openai.yaml` `5a6882e5b1839e46f4dd05f268fddc8b780f70779ede5d478eefefbca9a431a0`
- `scripts/workflow_io.py` `1ae6ab72cec4146d89bee0265003ad0d29c1c596afa9a3ff9ceb85bd193e14a2`

## 修正后独立回归

主代理修正后，以新的普通workspace目录运行独立测试；未使用TemporaryDirectory，也未修改主脚本。测试入口为 `independent-regression-v2/regression.py`，完整结果为 `independent-regression-v2/regression-results.json`。合成微型稿仅为文件行为测试，不属于用户正式作品。

- 同段M1 0–3、M2 3–5、M1 5–8：拒绝，错误为 `Shot id repeated within one segment`。
- 相邻两段分别是同一连续镜M1接续：通过，统计1个真实镜头、2个接续阶段、全长8秒。
- 合法原DOCX选区写回：通过第一阶段提交；成品含跨run译文，保留表格、既有英文、非话音、样式和结构，提交artifacts包含translation-patch及stage1-scope-check，源/成品hash绑定核对成功。
- 用export将相同全文重建为Word（正文与TXT仍完全相等）：被第一阶段提交拒绝，错误为 `Stage1 output differs from selected-range patch`；拒绝后未记录完成阶段。

原fixture哈希保持不变，所有测试通过。当前未留下本轮审阅发现的未解决问题。以上不扩大为语义正确性、整剧或媒体验证结论。

回归所测脚本SHA-256：`69904880ec411ed6a4e0db398f25b3fa779b1101ca7decbdda25eff611707a79`。
