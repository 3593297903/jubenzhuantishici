"""Deterministic recording of MODEL-AUTHORED shots, times and text; no design/timing estimation."""
import json
from pathlib import Path
RUN=Path(__file__).resolve().parent.parent
BIBLE=json.loads((RUN/'work/production-bible.json').read_text('utf-8'))
VOICES={v['id']:v for v in json.loads((RUN/'work/voices-stage1.json').read_text('utf-8'))}
def voice(vid,start,end,text=None):
    v=VOICES[vid]
    return {k:v[k] for k in ['id','speaker','kind']}|{'start':start,'end':end,'text':v['text'] if text is None else text}
def shot(sid,start,end,framing,position,composition,movement,action,expression,visible,environment,sound,light,refs=()):
    return dict(id=sid,start=start,end=end,framing=framing,position=position,composition=composition,movement=movement,action=action,expression=expression,visible=visible,environment=environment,sound=sound,light=light,voice_refs=list(refs))
def segment(sid,duration,cast,place,state,atmosphere,shots,voices,tail,source):
    setup=BIBLE['format']+'。本段人物造型：'+'；'.join(n+'：'+BIBLE['characters'].get(n,n) for n in cast)+'。场景：'+place+'。开头状态及持物：'+state
    return dict(id=sid,duration=duration,episode_start=0,setup=setup,atmosphere=atmosphere,shots=shots,voices=voices,tail=tail,source=source)
def episode(eid,title,source,segments):
    t=0
    for s in segments:s['episode_start']=t;t+=s['duration']
    return dict(id=eid,title=title,source=source,segments=segments)
def save(name,episodes,review,added=None):
    (RUN/('work/'+name)).write_text(json.dumps({'episodes':episodes,'review':review,'added_voices':added or []},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

