"""Authorized integration edits only. Source originals stay untouched."""
from pathlib import Path
import difflib, json, hashlib
ROOT=Path(__file__).parent
PKG=ROOT/'skills/short-drama-script-to-video'
AUDIT=ROOT/'audit/20261031_build'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
changes={
'改剧本提示词.txt':[
('主剧本：输入要改的是哪本','主剧本：第一阶段已完成、审读并保存的完整英文话音剧本；实际读取该完整文件后执行。'),
('参考资料：除了主剧本的其他都是参考的','参考资料：仅参考剧本1.docx、参考剧本2.docx、参考剧本3.docx，三份均须完整读取。'),
('单个视频段时长下限:4秒，单段视频生成不能低于4秒，低于的放到下一段','单个视频段时长下限：4秒。按第四条调整相邻分界或组合，使全部生成段为4—15秒，不机械挪入下一段造成超限，不添加等待凑时长。'),
('原有对白、旁白、内心独白和画外话音逐字保留，保持说话人及声音类别正确。除非我明确授权翻译或修改，否则不得擅自增删改写原有话音。','原有对白、旁白、内心独白和画外话音是第一阶段定稿英文，逐字保留，保持说话人及声音类别正确。不得在本阶段重新翻译或改写原有话音。'),
('原有对白保持不变；必要补充部分可以自行设计少量新对白，但不要重复解释已经清楚的信息。','原有英文对白保持不变；必要补充部分可以自行设计少量符合人物的英语新对白，核对相邻声口与剧情，不重复解释已经清楚的信息，并按本条记录新增位置、理由与所占时长。'),
('参考资料数量和题材不限，不照搬其集数、镜头数量、原视频时码或不符合本次要求的时长设置。','本工作流固定结合上述三份参考，不照搬其集数、镜头数量、原视频时码或不符合本次要求的时长设置。'),
('没有参考资料时，直接依据主剧本设计清楚、连贯的分镜，不虚构参考来源。','本工作流缺少任一指定参考时，保留已完成内容并报告缺少文件，取得三份参考后执行；不虚构参考来源。')],
'改提示词提示词.txt':[
('把我有钞能力剧本的参考这个提示词来做成提示词\n',''),
('主稿：本次明确指定需要转换的剧本、分集剧本、分镜稿或已有视频提示词。','主稿：第二阶段已完成、审读并保存的完整分镜剧本；实际读取该完整文件后执行。'),
('模板参考：本次明确指定只供参考格式与写法的文档或粘贴内容；未提供时使用第八条的通用结构，不虚构参考来源，也不因缺少模板而停止转换。','模板参考：固定为参考提示词1.docx，须完整读取；缺少时保留已完成内容并报告缺少文件，取得该参考后执行，不虚构参考来源。'),
('主稿已有分段且符合本轮片段上限时，沿用原分段。确有超过上限的内容，只在原稿能够确定的动作或话音接续点做技术续段，保留原段编号和定位，用续段标记建立对应关系。技术续段只改变生成任务的包装，不改变原镜头的实际起止、话音区间、事件时点或总时长，不增加切镜、停顿、转场或重复画面。若原稿依据不足以确定符合上限的接续点，列为待核，不用新增估时、截词或改镜头解决。','本工作流正常交接的第二阶段已满足每段4—15秒，直接沿用全部分段。发现超过上限或其他排时冲突时，定位具体问题并返回第二阶段修正完整成品、保留版本后同步本阶段；不在第三阶段自行技术续段或重排时间。'),
('主稿没有分段，但已有足够明确的镜头、话音及时间安排时，才按上述原则做技术分装；依据不足时保留已有内容，将分装位置和缺失时间列为待核，不先编一套排时。没有统一的片段最低时长，不凑满上限，不给短尾段补等待或重复画面。保留原集划分；未分集的主稿保持原场次顺序，不为参考模板另定固定集数。','若第二阶段缺少分段或出现不足4秒的生成段，返回第二阶段处理具体分界并更新完整成品后同步。保留原集划分，不凑满上限，不给短尾段补等待或重复画面，不为参考模板另定固定集数。'),
('既有安排存在矛盾时按第七条待核，不自行重排或估时。','既有安排存在矛盾时按第七条定位并处理，不自行重排或估时。'),
('只有主稿已经明确写出且无矛盾的制作信息，才能按原意拆分到对应栏目，不根据常识或模板推测缺失安排。影响故事事实、原有镜头或原时长的缺项和冲突，列入独立的“待核问题”附录，写清位置、原文依据和影响。受影响段在制作索引标为待核，问题说明不混入朗读文本或生成动作。','只有主稿已经明确写出且无矛盾的制作信息，才能按原意拆分到对应栏目，不根据常识或模板推测缺失安排。纯栏目或等义表达问题在本阶段整理；第二阶段权限内的制作缺项、状态、镜头或排时矛盾，回到第二阶段修正具体位置并更新完整成品，再同步受影响内容；实际翻译错误回到第一阶段修正并同步后续。回修保留版本、依据和影响范围，不任意重做全稿。超出已有权限、改变主线或译义无法判断的问题，列入独立的“待核问题”附录并说明位置、依据和影响；受影响段标为待核，问题说明不混入朗读文本或生成动作。')]
}
for name,pairs in changes.items():
    p=PKG/'references'/name
    before=p.read_text(encoding='utf-8'); after=before
    for old,new in pairs:
        if after.count(old)!=1: raise ValueError(f'Expected one edit target: {name} {old[:25]}')
        after=after.replace(old,new,1)
    p.write_text(after,encoding='utf-8',newline='')
    (AUDIT/(name+'.diff')).write_text(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='original/'+name,tofile='working/'+name)),encoding='utf-8')
    (AUDIT/(name+'.patches.json')).write_text(json.dumps([{'before':a,'after':b} for a,b in pairs],ensure_ascii=False,indent=2),encoding='utf-8')
materials=[]
for e in json.loads((AUDIT/'source-manifest.json').read_text(encoding='utf-8')):
    n=e['name']
    if n=='原始主剧本.docx': continue
    role=('stage1_instruction' if n=='中文转英文提示词.txt' else 'stage2_instruction' if n=='改剧本提示词.txt' else 'stage3_instruction' if n=='改提示词提示词.txt' else 'stage3_reference' if n=='参考提示词1.docx' else 'stage2_reference_'+n[4])
    rel=('assets/' if n.endswith('.docx') else 'references/')+n
    materials.append({'role':role,'path':rel,'source_sha256':e['sha256'],'package_sha256':sha(PKG/rel),
       'version':'source-20261031' if n=='中文转英文提示词.txt' or n.endswith('.docx') else 'source-20261031+integration-v1',
       'patch_audit':None if n not in changes else n+'.diff'})
(PKG/'references/resources.json').write_text(json.dumps({'schema':1,'binding_version':'20261031-v1','materials':materials},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(materials,ensure_ascii=False,indent=2))
