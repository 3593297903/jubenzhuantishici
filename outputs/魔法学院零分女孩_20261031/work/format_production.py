"""Formats the model-authored production fields without new shots, speech or estimates."""
import json,copy,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from authoring_helpers import RUN
def tc(n):
    mins=int(n//60);sec=n-mins*60
    t=f'{sec:06.3f}'.rstrip('0').rstrip('.')
    return f'{mins:02d}:{t}'
def stats(t):
    e=t['episodes'];s=[s for e in e for s in e['segments']];shots=[h for s in s for h in s['shots']]
    return dict(episodes=len(e),segments=len(s),shots=len({h['id'] for h in shots}),seconds=sum(s['duration'] for s in s))
def compose(t,stage,added=()):
    z=stats(t)
    title='魔法学院里的零分女孩完整'+('分镜剧本' if stage==2 else '视频生成提示词')
    lines=[title,
    f"覆盖原第01至22集全剧。制作集{z['episodes']}集，生成段{z['segments']}段，连续镜头{z['shots']}个，总时长预估{tc(z['seconds'])}。全部时长为表演预估，未录音实测。",
    "英文话音沿用第一阶段定稿。每段时码从00:00重置；集内位置另列。话音正文在各段唯一时间线列出，相关镜头只引用编号；切到听者时声音接续原发声者，听者不替说话者对口型。内心独白不做可见说话口型。无新添旁白、字幕或配乐。",
    "基础制作选择为9:16竖屏、1080×1920、30fps、真人写实奇幻学院质感。数字与签名等主稿已有画面文字保留，不另加解释字幕。"
    ]
    if stage==3:
        lines+=["以下各生成段均可独立使用，完整列出当前人物、场景、持物、摄影、声音与末帧状态。严格执行已定时间、镜号及切点，跨段承接不得重做上一段已完成动作。对应主稿位置用于溯源；未提供源视频、源音轨、参考帧或已绑定参考图，不附虚构素材编号。"]
    for i,e in enumerate(t['episodes'],1):
        total=sum(s['duration'] for s in e['segments'])
        lines+=['',f"第{i}集 {e['title']}","制作集代码 "+e['id']+"；对应主稿 "+e['source']+f"；总时长 {tc(total)}；生成段{len(e['segments'])}；连续镜头{len({h['id'] for s in e['segments'] for h in s['shots']})}。"]
        for j,s in enumerate(e['segments'],1):
            lines+=['',f"【段落信息】第{i}集 第{j}生成段 "+e['id']+'/'+s['id']+f"；段长{tc(s['duration'])}；集内{tc(s['episode_start'])}–{tc(s['episode_start']+s['duration'])}",
            "主稿位置 "+s['source'],"基础设定",s['setup'],"氛围与画质",s['atmosphere'],"分镜内容"]
            for h in s['shots']:
                lines+=[f"镜头 {h['id']}｜段内{tc(h['start'])}–{tc(h['end'])}｜{tc(h['end']-h['start'])}",
                f"景别 {h['framing']}；机位 {h['position']}；构图 {h['composition']}；运镜 {h['movement']}。",
                "主体动作与阶段 "+h['action'],"表情 "+h['expression']+"；可见信息及切出状态 "+h['visible'],
                "环境 "+h['environment']+"；光影及特效 "+h['light']+"；声音 "+h['sound'],
                "话音引用 "+('、'.join(h['voice_refs'])+"，按本段唯一时间线持续或起止，不因切镜重起。" if h['voice_refs'] else "无语词话音。")]
            lines+=["本段唯一话音时间线"]
            if s['voices']:
                for v in s['voices']:
                    lines+=[f"{v['id']}｜{tc(v['start'])}–{tc(v['end'])}｜{v['speaker']}｜{v['kind']}",
                        v['text']]
            else:lines+=["无语词话音。非语词人声及动作声以逐镜声音栏为准。"]
            lines+=["段尾承接",s['tail']]
    lines+=['',"制作集与生成段汇总"]
    for i,e in enumerate(t['episodes'],1):
        lines += [f"制作第{i}集 {e['id']}｜原稿{e['source']}｜总{tc(sum(s['duration'] for s in e['segments']))}｜"+'；'.join(s['id']+' '+tc(s['duration'])+' '+str(len(s['shots']))+'镜阶段' for s in e['segments'])]
    lines+=['',"必要补充说明","非话音制作衔接：原第14集父亲在既有交流中走至桌后坐下，才能随后起身拍桌；第21集格蕾开审落座、作证起立、说明后坐回，再起立承担担保。法杖归袋、本笔取放、搀扶与纸笔转交在相关镜头明确，不增新事件。","第16集第二天按火球事故翌日处理，与第15集同日；第21集today's events逐字保留，画面不补当天训练。第20集只演校长所见事故后托付，不编造最初失控经过。"]
    for v in added:
        lines += [v['id']+'｜'+v.get('source','')+'｜'+v.get('reason','')+'｜预估话音'+str(v.get('estimated_seconds',''))+'秒。']
    lines+=["除上列少量必要话音外无新增英语。所有原始话音保持对应编号、顺序、说话人与声音类别。无待解决的剧情依赖；角色外观与摄影参数为本稿统一制作安排。"]
    return '\n'.join(lines)
def assemble():
    parts=[json.loads((RUN/('work/design-'+c+'.json')).read_text('utf-8')) for c in 'acb']
    timeline={'episodes':[e for p in parts for e in p['episodes']]}
    added=[v for p in parts for v in p.get('added_voices',[])]
    original=json.loads((RUN/'work/voices-stage1.json').read_text('utf-8'))
    vm={v['id']:v for v in original+added}
    order=[]
    for e in timeline['episodes']:
        for s in e['segments']:
            for v in s['voices']:
                if not order or order[-1]!=v['id']:order.append(v['id'])
    assert len(set(order))==len(order)
    assert set(order)==set(vm),(set(vm)-set(order),set(order)-set(vm))
    voices=[vm[i] for i in order]
    for name,data in [('timeline-stage2.json',timeline),('voices.json',voices),('design-reviews.json',[p['review'] for p in parts])]:
        (RUN/('work/'+name)).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (RUN/'work/stage2-body.txt').write_text(compose(timeline,2,added),encoding='utf-8')
    print(stats(timeline))
if __name__=='__main__':assemble()

