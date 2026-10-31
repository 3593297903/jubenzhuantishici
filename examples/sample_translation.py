"""Current-model-authored sample translations; not used by the installed skill."""
from pathlib import Path
import importlib.util, json
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('io',ROOT/'skills/short-drama-script-to-video/scripts/workflow_io.py')
io=importlib.util.module_from_spec(spec); spec.loader.exec_module(io)
RUN=ROOT/'examples/test-run'
TRANSLATIONS={
3:'Lia!',
6:'Claire... did you need something?',
8:'Thank you for saving me back there.',
12:'Actually, I saw something strange back there.',
14:'Something strange?',
15:'Our family has an inherited ability called the Eye of Observation. It lets us see fluctuations in magical energy.',
17:'When that fireball came near me, I saw its magic suddenly contract inward.',
19:'Contract?',
21:"Yeah. I don't think the fireball really disappeared. I think you made it really, really small.",
25:"But... I always thought all I could do was make other people's magic disappear.",
26:"That's why I thought maybe we could figure it out together.",
28:'We really can?',
30:"Of course. But we'll need Ms. Gray's help to find out if what I saw was right.",
34:'By the way, Lia, would you be my partner in the paired magic assessment?',
36:'You... you want to team up with me?',
38:"Yeah! I'd like to give it a try with you.",
41:"Yes! I'd love to!"
}
def make():
    source=RUN/'input/魔法学院_走廊完整场景_原稿.docx'; data=io.inspect(source); changes=[]; voices=[]
    for order,(i,english) in enumerate(TRANSLATIONS.items(),1):
        r=data['records'][i]; text=r['text']; a=text.index('“')+1; b=text.rindex('”'); speaker=text[:text.index('：')]
        changes.append({'id':f'V{order:03d}','location':r['location'],'start':a,'end':b,'before':text[a:b],'after':english})
        voices.append({'id':f'V{order:03d}','origin':'original','source_locations':[f"{r['location']}:{a}-{b}"], 'speaker':speaker,'kind':'同期对白','text':english})
    return source,{'source_sha256':data['sha256'],'replacements':changes},voices
if __name__=='__main__':
    source,changes,voices=make()
    io.new_json(RUN/'work/translation-patch.json',changes)
    io.new_json(RUN/'work/voices.json',voices)
    partial={**changes,'replacements':changes['replacements'][:8]}
    result=io.patch(source,partial,RUN/'work/translation-batch1.docx')
    io.new_json(RUN/'work/progress-stage1.json',{'completed_ranges':['话音V001—V008'],'reviewed_ranges':['V001—V008译义/类别/非话音范围'],'next_start':'V009 / word/document.xml#p00021','content_files':['work/translation-batch1.docx','work/translation-patch.json'],'issues':[], 'names':{'莉娅/莉亚':'Lia','克莱尔':'Claire','格蕾':'Gray'}})
    io.checkpoint(RUN,1,RUN/'work/progress-stage1.json')
    print(json.dumps(result,ensure_ascii=False,indent=2))
