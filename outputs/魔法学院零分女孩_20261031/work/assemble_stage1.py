import json,sys
from pathlib import Path
sys.path.insert(0,r'C:\Users\Administrator\.codex\skills\short-drama-script-to-video\scripts')
import workflow_io as w
run=Path(r'E:\shju\outputs\魔法学院零分女孩_20261031')
data=[json.loads((run/f'work/translation-{c}.json').read_text('utf-8')) for c in 'abc']
reps=[r for d in data for r in d['replacements']]
voices=[v for d in data for v in d['voices']]
revisions={
'V00584':"Who knows? She can't even find a guarantor, anyway.",
'V00789':"Yes. Judging by that, you seem to have magical power. It's just different from the kind most people use.",
'V00823':"She can make magic bigger on purpose now?",
'V01027':"In addition, Lia still has no confirmed guarantor for her care and training.",
'V01096':"Lia's formal guardianship guarantee is now in place."
}
for r in reps:
    if r['id'] in revisions:r['after']=revisions[r['id']]
for v in voices:
    if v['id'] in revisions:v['text']=revisions[v['id']]
reps.sort(key=lambda x:(x['location'],x['start']))
voices.sort(key=lambda x:x['source_locations'][0])
w.atomic_json(run/'work/translation-patch.json',{'source_sha256':data[0]['source_sha256'],'replacements':reps})
w.atomic_json(run/'work/voices.json',voices)
w.atomic_json(run/'notes/stage1-editorial-review.json',{'read_original_records':[1,1110],'voice_count':len(voices),'selected_scope_review':'引号对白逐项比对；p320无引号实际话音；p518/521嵌入动作；p669内心独白；p347明确闪回再次播放；非话音引号p88/p131/p836/p1078保持。','model_revisions':revisions,'timing':'原稿未指定秒码，因此无既有时间冲突可测；二阶段按自然表演设计。','source_wording_retained':['p985今天发生的事情的时间措辞按原话保留，不补当日训练事实。']})
print({'replacements':len(reps),'voices':len(voices)})

