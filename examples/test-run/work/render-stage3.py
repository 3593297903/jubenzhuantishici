"""Task-local formatter for the model-reviewed, locked sample; not skill logic."""
from pathlib import Path
import importlib.util
import json
import re
import shutil

RUN = Path(__file__).resolve().parents[1]
IO_PATH = Path(r'E:\shju\skills\short-drama-script-to-video\scripts\workflow_io.py')
spec=importlib.util.spec_from_file_location('workflow_io',IO_PATH)
io=importlib.util.module_from_spec(spec); spec.loader.exec_module(io)
source=RUN/'deliverables/02_完整分镜剧本.txt'
source_doc=source.with_suffix('.docx')
body=source.read_text(encoding='utf-8')
assert io.plain(source_doc)==body
timeline=io.load(RUN/'work/timeline-stage2.json')
lines=body.split('\n')
starts=[i for i,s in enumerate(lines) if re.match(r'^第\d+生成段 ',s)]
end=lines.index('时长与镜头汇总')
starts.append(end)
parsed=[]
for n,(start,stop) in enumerate(zip(starts,starts[1:])):
    block=lines[start:stop]; seg=timeline['episodes'][0]['segments'][n]
    assert block[3]==seg['setup'] and block[5]==seg['atmosphere']
    shots=[]; indices=[i for i,s in enumerate(block) if re.match(r'^M\d+｜',s)]
    indices.append(block.index('段尾承接'))
    for k,(a,b) in enumerate(zip(indices,indices[1:])):
        src=block[a:b]; expected=seg['shots'][k]
        header=re.fullmatch(r'(M\d+)｜([\d.]+)—([\d.]+)秒｜时长([\d.]+)秒',src[0])
        assert header and header[1]==expected['id']
        assert float(header[2])==expected['start'] and float(header[3])==expected['end']
        photo=re.fullmatch(r'景别：(.*?)；机位：(.*?)；构图：(.*?)；运镜：(.*?)。',src[1])
        assert photo
        actual=dict(zip(['framing','position','composition','movement'],photo.groups()))
        for label,key in [('主体动作：','action'),('人物表情：','expression'),('环境细节：','environment'),
                          ('环境声与动作声及配乐：','sound'),('光影与特效：','light'),('画面内容与切出状态：','visible')]:
            actual[key]=next(s[len(label):] for s in src if s.startswith(label))
        for key,value in actual.items(): assert value==expected[key],(seg['id'],expected['id'],key)
        actual.update(id=header[1],start=float(header[2]),end=float(header[3]),source_line_start=start+a,source_line_end=start+b-1)
        actual['voice_refs']=expected['voice_refs']
        actual['source_voices']=[s for s in src if re.match(r'^V\d+｜',s)]
        shots.append(actual)
    assert block[block.index('段尾承接')+1]==seg['tail']
    for ev in seg['voices']:
        label=f"{ev['id']}｜{ev['speaker']}｜{ev['kind']}｜本段{ev['start']:g}—{ev['end']:g}秒：“{ev['text']}”"
        assert sum(label in s['source_voices'] for s in shots)==1
    parsed.append(dict(segment=seg,shots=shots,source_start=start,source_end=stop-1))

person='莉娅与克莱尔，两名学院女学生，无伤。莉娅棕色齐肩发，深蓝学院袍与浅色内衫，双臂始终抱课本于胸前；克莱尔浅金发束在脑后，深蓝学院袍与浅色内衫，双手空闲。'
prop='两人的短法杖收于各自腰侧杖套，本场不取出、不施法。'
scene='白天，皇家魔法学院练习场旁的石柱走廊，外侧通练习场，内侧为浅灰石墙。'
prefix=person+prop+scene
seen_shots=set(); pages=[]; trace=[]
for n,item in enumerate(parsed,1):
    seg=item['segment']; shots=item['shots']; assert seg['setup'].startswith(prefix)
    opening=seg['setup'][len(prefix):]
    out=[f'第{n}生成段 {seg["title"]}',
         f'【段落信息】第1集｜{seg["id"]}｜总时长{seg["duration"]:g}秒｜本集{seg["episode_start"]:g}—{seg["episode_start"]+seg["duration"]:g}秒。段内时码从0开始。',
         f'对应主稿：02_完整分镜剧本，第1集/{seg["id"]}/{shots[0]["id"]}—{shots[-1]["id"]}，TXT行{item["source_start"]+1}—{item["source_end"]+1}。',
         '基础设定', '人物：'+person, '场景：'+scene,
         '道具与持物：'+prop+'莉娅的课本保持在胸前双臂内，克莱尔双手空闲。',
         '入段状态与空间关系：'+opening,
         '话音安排：本段仅有下列已列明的同期对白。朗读正文只在起声镜头列一次；切到听者时发声者持续，画内听者不替其对口型。',
         '氛围与画质',
         '画幅：9:16竖屏。帧率、分辨率：未指定。',
         '视觉风格与画质：写实奇幻学院质感。',
         '光线与色调：侧面自然散射日光，肤色中性，石墙浅灰，衣袍深蓝。',
         '声音基调：背景低声部走廊空气声连续，无人群台词、无配乐。',
         '其他制作安排：无新增魔法特效、旁白、内心声、字幕或海报。',
         '分镜内容']
    for shot in shots:
        sid=shot['id']; continuity='｜接续阶段' if sid in seen_shots else ''
        seen_shots.add(sid)
        out.extend([f'{sid}｜{shot["start"]:g}—{shot["end"]:g}秒｜时长{shot["end"]-shot["start"]:g}秒{continuity}',
                    f'对应主稿：第1集/{seg["id"]}/{sid}，本集{seg["episode_start"]+shot["start"]:g}—{seg["episode_start"]+shot["end"]:g}秒。',
                    '景别：'+shot['framing'],'机位：'+shot['position'],'构图：'+shot['composition'],'运镜：'+shot['movement'],
                    '主体动作：'+shot['action'],'人物表情：'+shot['expression'],'环境细节：'+shot['environment']])
        if sid=='M001':
            env='走廊空气声。'; action_sound='两人的脚步声随行走停止，莉娅停下不再持续脚步。'
        elif sid=='M002':
            env='走廊空气声。'; action_sound='克莱尔最后一步脚步声在本段7.2秒止。'
        elif sid=='M014':
            env='走廊空气声。'; action_sound='本段0—0.4秒克莱尔一步轻脚步声，之后停止。'
        else:
            env='走廊空气声持续。'; action_sound='无新增动作音效。'
        out.extend(['环境声：'+env,'动作声：'+action_sound,'配乐：无。',
                    '光影与已有特效：'+shot['light'],'画面内容与切出状态：'+shot['visible']])
        active=[ev for ev in seg['voices'] if ev['start']<shot['end'] and ev['end']>shot['start']]
        continuing=[ev for ev in active if ev['start']<shot['start']]
        for ev in continuing:
            out.append(f'话音接续：{ev["id"]}由{ev["speaker"]}继续，本镜实际接续区间为本段{max(shot["start"],ev["start"]):g}—{min(shot["end"],ev["end"]):g}秒，声音类别仍为{ev["kind"]}。仅接续已起话音，不重读；画内听者不替发声者对口型。')
        out.extend(shot['source_voices'])
        if not active: out.append('话音：无。')
        trace.append({'segment':seg['id'],'shot':sid,'source_lines':[shot['source_line_start']+1,shot['source_line_end']+1],
                      'body_fields_preserved':list(k for k in shot if k not in ('source_voices','source_line_start','source_line_end'))})
    out+=['段尾承接',seg['tail']]
    pages.append('\n'.join(out))

text='\n'.join(['魔法学院走廊交谈完整视频生成提示词','第1集 我愿意和她试一试',
    '全场84秒，7个独立生成段，18个真实镜头，21个跨段镜头阶段。时长沿用完整分镜的表演预估，未实录。',
    '每段按已列明的基础设定与镜头执行，镜内动作、表情和画面状态描述同一次表演。英文话音按起声位置朗读一次，编号与制作说明不朗读。',''])+'\n\n'.join(pages)+\
    '\n\n时长与镜头汇总\n本集84秒；各段12、12、14、14、11、12、9秒。M006、M009、M016跨段保持原镜号与连续拍摄，不新增切镜；18个真实镜头、21个镜头阶段。\nV006跨S02/S03、V009跨S03/S04的实际播放文字直接拼接还原原话；V007跨镜持续，后镜只列接续。原17条话音、说话人、同期对白类别及顺序均保留。\n'

io.write_new(RUN/'work/stage3-body.txt',text)
io.write_new(RUN/'work/stage3-trace.json',json.dumps({'upstream_txt_sha256':io.sha(source),'upstream_docx_sha256':io.sha(source_doc),'source_used':'完整分镜正文逐字段读取与拆分；timeline只作为已锁数据的交叉核验','shots':trace},ensure_ascii=False,indent=2))
io.write_new(RUN/'work/timeline-stage3.json',(RUN/'work/timeline-stage2.json').read_bytes())
result=io.export(RUN/'work/stage3-body.txt',RUN/'deliverables/03_完整视频生成提示词.docx',RUN/'deliverables/03_完整视频生成提示词.txt')
print(json.dumps(result,ensure_ascii=False))
