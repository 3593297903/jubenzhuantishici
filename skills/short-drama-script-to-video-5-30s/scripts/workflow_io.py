"""File mechanics for a model-operated three-stage drama workflow.

No language model, translation, shot design, timing estimation or network calls.
Requires the environment's bundled Python with lxml and python-docx.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from functools import wraps
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import uuid
import zipfile
from lxml import etree as ET

PACKAGE = Path(__file__).resolve().parents[1]
SEGMENT_MIN_SECONDS, SEGMENT_MAX_SECONDS = 5, 30
# Keep both the checkpoint pointer and the recovery journal separate from 4-15s runs.
STATE_FILE = 'work/state-5-30s.json'
PENDING_FILE = 'work/pending-state-5-30s.json'
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
XMLSPACE = '{http://www.w3.org/XML/1998/namespace}space'
NAMES = {1:'01_完整英文话音剧本', 2:'02_完整分镜剧本', 3:'03_完整视频生成提示词'}

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def digest(value): return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()
def load(path): return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def require(condition, message):
    if not condition: raise ValueError(message)
def write_new(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    mode = 'xb' if isinstance(data, bytes) else 'x'
    with path.open(mode, **({} if isinstance(data,bytes) else {'encoding':'utf-8','newline':''})) as f: f.write(data)
def new_json(path, value): write_new(path, json.dumps(value, ensure_ascii=False, indent=2)+'\n')
def atomic_json(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.state-',suffix='.json')
    try:
        with os.fdopen(fd,'w',encoding='utf-8',newline='') as f:
            json.dump(value,f,ensure_ascii=False,indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if Path(tmp).exists(): Path(tmp).unlink()

def text_nodes(p):
    """Only text owned by this paragraph, never double count a nested text box."""
    result=[]
    for n in p.iter():
        if n.tag not in (W+'t',W+'tab',W+'br',W+'cr'): continue
        nearest=next((a for a in n.iterancestors() if a.tag==W+'p'),None)
        if nearest is p: result.append(n)
    return result
def node_text(n):
    if n.tag==W+'t': return n.text or ''
    return '\t' if n.tag==W+'tab' else '\n'
def docx_parts(path):
    with zipfile.ZipFile(path) as z:
        names = ['word/document.xml'] + sorted(n for n in z.namelist()
            if re.fullmatch(r'word/(?:header\d+|footer\d+|footnotes|endnotes|comments)\.xml',n))
        return {name:ET.fromstring(z.read(name)) for name in names if name in z.namelist()}
def inspect(path):
    """All paragraphs in body/tables/text boxes plus notes/headers/comments.

    Location ids are stable only for the recorded source hash. Images are not OCR.
    Field instructions/deletions are not playback text; field results are w:t.
    """
    path=Path(path)
    require(path.suffix.lower() in ('.txt','.docx'), 'Only DOCX or UTF-8 TXT is supported')
    records=[]
    if path.suffix.lower()=='.txt':
        for i,t in enumerate(path.read_text(encoding='utf-8-sig').split('\n')):
            records.append({'location':f'text#line{i:05d}', 'text':t})
    else:
        for part,tree in docx_parts(path).items():
            for i,p in enumerate(tree.iter(W+'p')):
                records.append({'location':f'{part}#p{i:05d}', 'text':''.join(map(node_text,text_nodes(p)))})
    return {'path':str(path.resolve()), 'sha256':sha(path),'records':records}
def plain(path):
    data=inspect(path)
    if Path(path).suffix.lower()=='.txt': return Path(path).read_text(encoding='utf-8-sig')
    body=[r['text'] for r in data['records'] if r['location'].startswith('word/document.xml#')]
    extra=[r for r in data['records'] if not r['location'].startswith('word/document.xml#') and r['text']]
    if extra:
        body+=['', '附属文档文字']+[r['location']+' '+r['text'] for r in extra]
    return '\n'.join(body)

def resources(package=PACKAGE):
    package=Path(package).resolve(); manifest=load(package/'references/resources.json')
    require(len(manifest['materials'])==7,'Exactly seven bound materials required')
    checked=[]
    for m in manifest['materials']:
        p=(package/m['path']).resolve()
        require(p.is_relative_to(package),'Resource path escapes skill package')
        require(p.is_file(),'Missing resource: '+m['path'])
        require(sha(p)==m['package_sha256'],'Resource version changed: '+m['path'])
        if p.suffix=='.docx': require(len(inspect(p)['records'])>0,'Unreadable DOCX')
        else: p.read_text(encoding='utf-8-sig')
        checked.append({'role':m['role'],'path':m['path'],'sha256':sha(p)})
    return checked

def patch(source, changes, output):
    """Replace ONLY model-selected character ranges, including spans across runs."""
    source=Path(source); output=Path(output)
    require(source.resolve()!=output.resolve(),'Never overwrite source')
    require(not output.exists(),'Output exists; preserve or revise it before writing')
    data=inspect(source)
    require(changes['source_sha256']==data['sha256'],'Source hash mismatch')
    records={r['location']:r['text'] for r in data['records']}
    grouped={}
    for c in changes['replacements']:
        require(c['location'] in records,'Unknown location')
        text=records[c['location']]; a,b=c['start'],c['end']
        require(isinstance(a,int) and isinstance(b,int) and 0<=a<b<=len(text),'Bad range')
        require(text[a:b]==c['before'],'Selected text mismatch: '+c['location'])
        require(isinstance(c['after'],str) and c['after'].strip(),'Empty replacement')
        grouped.setdefault(c['location'],[]).append(c)
    expected=dict(records)
    for loc,cs in grouped.items():
        cs.sort(key=lambda c:c['start'])
        require(all(a['end']<=b['start'] for a,b in zip(cs,cs[1:])),'Overlapping replacements')
        for c in reversed(cs): expected[loc]=expected[loc][:c['start']]+c['after']+expected[loc][c['end']:]
    report={'source_sha256':data['sha256'],'selected_ranges':len(changes['replacements']),
            'selected_locations':list(grouped), 'untouched_parts_preserved':True}
    if source.suffix.lower()=='.txt':
        write_new(output,'\n'.join(expected[r['location']] for r in data['records']))
    else:
        trees=docx_parts(source); altered={}
        for loc,cs in grouped.items():
            part,number=loc.rsplit('#p',1); p=list(trees[part].iter(W+'p'))[int(number)]
            nodes=text_nodes(p)
            for c in reversed(cs):
                spans=[]; offset=0
                for n in nodes:
                    t=node_text(n); spans.append((n,offset,offset+len(t))); offset+=len(t)
                touched=[(n,a,b) for n,a,b in spans if a<c['end'] and b>c['start']]
                require(touched and all(n.tag==W+'t' for n,_,_ in touched),
                        'Range includes a tab/break; select separate text ranges')
                for j,(n,a,b) in enumerate(touched):
                    t=n.text or ''; lo=max(0,c['start']-a); hi=min(len(t),c['end']-a)
                    n.text=t[:lo]+(c['after'] if j==0 else '')+t[hi:]
                    if n.text.startswith(' ') or n.text.endswith(' '): n.set(XMLSPACE,'preserve')
            altered[part]=ET.tostring(trees[part],xml_declaration=True,encoding='UTF-8',standalone=True)
        output.parent.mkdir(parents=True,exist_ok=True)
        # A fresh exclusive file prevents accidental replacement of prior work.
        with output.open('xb') as handle, zipfile.ZipFile(source) as zin, zipfile.ZipFile(handle,'w') as zout:
            for info in zin.infolist(): zout.writestr(info,altered.get(info.filename,zin.read(info.filename)))
        with zipfile.ZipFile(source) as a,zipfile.ZipFile(output) as b:
            require(a.namelist()==b.namelist(),'ZIP part inventory changed')
            for name in a.namelist():
                if name not in altered: require(a.read(name)==b.read(name),'Untouched package part changed')
            # Properties, run boundaries and all non-text XML remain unchanged.
            for name in altered:
                x=ET.fromstring(a.read(name)); y=ET.fromstring(b.read(name))
                xt=list(x.iter(W+'t')); yt=list(y.iter(W+'t'))
                require(len(xt)==len(yt),'Text-node structure changed')
                for original,result in zip(xt,yt):
                    result.text=original.text
                    if XMLSPACE in original.attrib: result.set(XMLSPACE,original.get(XMLSPACE))
                    else: result.attrib.pop(XMLSPACE,None)
                require(ET.tostring(x,method='c14n')==ET.tostring(y,method='c14n'),'Non-text OOXML changed')
    actual={r['location']:r['text'] for r in inspect(output)['records']}
    require(actual==expected,'Write-back scope verification failed')
    report['output_sha256']=sha(output); report['protected_text_preserved']=True
    return report

def export(body, docx_out, txt_out):
    """Format model-authored COMPLETE text; this does not author a script."""
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor
    from docx.oxml.ns import qn
    body=Path(body).read_text(encoding='utf-8-sig')
    require(body.strip(),'No body')
    require(not Path(docx_out).exists() and not Path(txt_out).exists(),'Export exists; use a new version')
    doc=Document(); sec=doc.sections[0]
    sec.top_margin=sec.bottom_margin=Inches(.7); sec.left_margin=sec.right_margin=Inches(.8)
    for name in ['Normal','Title','Heading 1','Heading 2']:
        style=doc.styles[name]; style.font.name='Arial'; style.font.color.rgb=RGBColor(0,0,0)
        style.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'),'Microsoft YaHei')
    doc.styles['Normal'].font.size=Pt(10.5)
    doc.styles['Normal'].paragraph_format.space_after=Pt(4)
    doc.styles['Normal'].paragraph_format.line_spacing=1.12
    for i,line in enumerate(body.split('\n')):
        p=doc.add_paragraph(line)
        if i==0: p.style='Title'
        elif re.match(r'^(第\d+集|第\d+生成段|【段落信息】)',line): p.style='Heading 1'
        elif line in ('基础设定','氛围与画质','分镜内容','段尾承接'): p.style='Heading 2'
    Path(docx_out).parent.mkdir(parents=True,exist_ok=True)
    with Path(docx_out).open('xb') as f: doc.save(f)
    write_new(txt_out,body)
    require(plain(docx_out)==body,'DOCX/TXT body mismatch')
    return {'docx_sha256':sha(docx_out),'txt_sha256':sha(txt_out),'body_equal':True}

def check_timeline(timeline, voices):
    """Check explicit model-specified coordinates and playback, not performance quality."""
    voice_map={v['id']:v for v in voices}
    require(len(voice_map)==len(voices),'Duplicate voice id')
    events=[]; shot_ids=[]; episode_ids=[]; segment_ids=[]; durations=[]
    for ep in timeline['episodes']:
        previous_segment_last=None
        require(ep['id'] not in episode_ids,'Duplicate episode id'); episode_ids.append(ep['id'])
        total=0
        for seg in ep['segments']:
            key=(ep['id'],seg['id']); require(key not in segment_ids,'Duplicate segment id'); segment_ids.append(key)
            d=seg['duration']; require(isinstance(d,(int,float)) and math.isfinite(d) and SEGMENT_MIN_SECONDS<=d<=SEGMENT_MAX_SECONDS,
                f'Segment must be {SEGMENT_MIN_SECONDS}–{SEGMENT_MAX_SECONDS}s')
            require(abs(seg['episode_start']-total)<1e-6,'Bad cumulative position')
            total+=d; end=0
            require(seg['shots'],'No shots')
            segment_shot_ids=set()
            for shot_index,shot in enumerate(seg['shots']):
                for field in ['id','start','end','framing','position','composition','movement','action','expression','environment','sound','light','visible','voice_refs']:
                    require(field in shot and shot[field] is not None,'Missing shot field: '+field)
                    if field not in ('start','end','voice_refs'): require(str(shot[field]).strip(),'Empty field: '+field)
                require(abs(shot['start']-end)<1e-6 and shot['end']>shot['start'],'Shot gap/overlap')
                require(shot['id'] not in segment_shot_ids,'Shot id repeated within one segment')
                if shot['id'] in shot_ids:
                    require(shot_index==0 and shot['id']==previous_segment_last,
                            'Shot id reused after a cut; only adjacent segment continuation is allowed')
                segment_shot_ids.add(shot['id'])
                end=shot['end']; shot_ids.append(shot['id'])
            require(abs(end-d)<1e-6,'Shot sum differs from segment')
            previous_segment_last=seg['shots'][-1]['id']
            require([e['start'] for e in seg['voices']]==sorted(e['start'] for e in seg['voices']),
                    'Voice events are not in chronological order')
            for event in seg['voices']:
                require(event['id'] in voice_map,'Unknown voice event')
                v=voice_map[event['id']]
                require(event['speaker']==v['speaker'] and event['kind']==v['kind'],'Speaker/category changed')
                require(0<=event['start']<event['end']<=d,'Voice outside segment')
                require(event['text']!='','Empty playback fragment')
                require(any(event['id'] in s['voice_refs'] and event['start']<s['end'] and event['end']>s['start'] for s in seg['shots']), 'Voice not linked to a shot')
                events.append(event)
            require(all(ref in voice_map for s in seg['shots'] for ref in s['voice_refs']),'Unknown shot voice reference')
        require(0<total<=90,'Episode must be at most 90s'); durations.append(total)
    # The chronological list may contain pieces of a voice across segments.
    ids=[]; reconstructed={}
    for ev in events:
        if not ids or ids[-1]!=ev['id']: ids.append(ev['id'])
        reconstructed[ev['id']]=reconstructed.get(ev['id'],'')+ev['text']
    require(ids==[v['id'] for v in voices],'Playback order, duplicate or missing voice')
    for v in voices: require(reconstructed.get(v['id'])==v['text'],'Playback lost/repeated/changed text: '+v['id'])
    return {'episodes':len(episode_ids),'segments':len(segment_ids),'shots':len(set(shot_ids)),
            'shot_phases':len(shot_ids),'episode_seconds':durations,'voice_text_order_speaker_kind_equal':True}

def run_file(run, relative):
    """Read legacy Windows separators after copying a run to any OS."""
    normalized=str(relative).replace('\\','/')
    require(not re.match(r'^(?:[A-Za-z]:|/)',normalized),'Run file path must be relative')
    root=Path(run).resolve(); result=(root/normalized).resolve()
    require(result.is_relative_to(root),'Run file path escapes task directory')
    return result
def state_path(run): return Path(run)/STATE_FILE

_STATE_LOCKS = {}
_STATE_THREADS = threading.local()

class _State(dict):
    """A JSON dict carrying a non-serialized optimistic-write lease."""
    def __init__(self, value, base_sha, recovered=None):
        super().__init__(value); self.base_sha=base_sha; self.recovered=recovered

@contextmanager
def _run_lock(run):
    root=Path(run).resolve(); key=os.path.normcase(str(root))
    require(root.is_dir(),'Task directory does not exist')
    require(not any((root/'work'/f).exists() for f in ('state.json','pending-state.json')),
            '这个批次属于其他版本。请用原版续写，或为 5-30s 版新建批次。')
    lock=_STATE_LOCKS.setdefault(key,threading.RLock())
    require(lock.acquire(blocking=False),'Task state is busy; retry after the other operation finishes')
    active=getattr(_STATE_THREADS,'active',set()); handle=None; held=False
    try:
        if key not in active:
            (root/'work').mkdir(parents=True,exist_ok=True)
            handle=(root/'work/state.lock').open('a+b'); handle.seek(0,os.SEEK_END)
            if handle.tell()==0: handle.write(b'\0'); handle.flush()
            handle.seek(0)
            try:
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as error:
                raise ValueError('Task state is busy; another process holds its lock') from error
            held=True; active.add(key); _STATE_THREADS.active=active
        yield
    finally:
        if held:
            active.remove(key); handle.seek(0)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_UN)
        if handle is not None: handle.close()
        lock.release()

def _locked(function):
    @wraps(function)
    def call(run,*args,**kwargs):
        with _run_lock(run): return function(run,*args,**kwargs)
    return call

def _json_bytes(value): return (json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
def _state_payload(value):
    return {k:v for k,v in value.items() if k not in ('revision','updated_at','checkpoint_changes','recovery_status')}

def _write_history(path, candidate):
    """Publish a complete snapshot exclusively; never replace historical bytes."""
    path=Path(path)
    if path.exists():
        require(load(path)==candidate,'History conflict: '+str(path)); return
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.history-',suffix='.json')
    try:
        with os.fdopen(fd,'wb') as handle:
            handle.write(_json_bytes(candidate)); handle.flush(); os.fsync(handle.fileno())
        try: os.link(tmp,path)
        except FileExistsError: require(load(path)==candidate,'History conflict: '+str(path))
    finally:
        if Path(tmp).exists(): Path(tmp).unlink()

def _progress_files(run, progress):
    """Locate current draft bytes and verifiable saved checkpoint bytes."""
    result={}
    for index,relative in enumerate(progress.get('content_files',[])):
        source=run_file(run,relative); expected=progress.get('sha256',{}).get(relative); valid=False
        if source.is_file():
            actual=sha(source); result[source.relative_to(Path(run).resolve()).as_posix()]=actual
            valid=expected is None or expected==actual
        if progress.get('snapshot'):
            snapshot=run_file(run,progress['snapshot'])/f'{index:03d}-{source.name}'
            if snapshot.is_file():
                actual=sha(snapshot)
                require(expected is None or actual==expected,'Progress snapshot hash mismatch: '+relative)
                result[snapshot.relative_to(Path(run).resolve()).as_posix()]=actual; valid=True
        require(valid,'Progress content/snapshot missing or changed: '+relative)
    return result

def _state_dependencies(run, state):
    result={state['input']['copy']:state['input']['sha256']}
    for item in state.get('stages',{}).values():
        if item.get('status')=='complete': result.update(item['artifacts'])
    for progress in state.get('progress',{}).values(): result.update(_progress_files(run,progress))
    return result

def _check_dependencies(run, record):
    # Equal resource bytes preserve the previously parsed documents; recovery need not parse them again.
    materials=load(PACKAGE/'references/resources.json')['materials']; fingerprints=[]
    require(len(materials)==7,'Pending state materials are incomplete')
    for material in materials:
        path=(PACKAGE/material['path']).resolve()
        require(path.is_relative_to(PACKAGE) and path.is_file(),'Pending resource path missing or outside package')
        actual=sha(path)
        require(actual==material['package_sha256'],'Pending resource version changed: '+material['path'])
        fingerprints.append({'role':material['role'],'path':material['path'],'sha256':actual})
    require(fingerprints==record['candidate']['resources'],'Pending state materials changed; preserve the pending record')
    for relative,expected in record['dependencies'].items():
        path=run_file(run,relative)
        require(path.is_file() and sha(path)==expected,'Pending dependency missing or changed: '+relative)

def _archive_file(run, operation):
    source=run_file(run,operation['source']); target=run_file(run,operation['target'])
    if target.exists():
        require(target.is_file() and sha(target)==operation['sha256'],'Archive conflict: '+operation['target']); return
    require(source.is_file() and sha(source)==operation['sha256'],'Archive source missing or changed: '+operation['source'])
    target.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=target.parent,prefix='.archive-')
    try:
        shutil.copy2(source,tmp)
        require(sha(tmp)==operation['sha256'],'Archive copy hash mismatch: '+operation['source'])
        os.fsync(fd)
        try: os.link(tmp,target)
        except FileExistsError: require(sha(target)==operation['sha256'],'Archive conflict: '+operation['target'])
    finally:
        os.close(fd)
        if Path(tmp).exists(): Path(tmp).unlink()

def _validate_pending(run, record):
    require(record.get('schema')==1 and re.fullmatch(r'[0-9a-f]{32}',record.get('operation_id','')),'Invalid pending operation id/schema')
    candidate=record['candidate']; revision=candidate['revision']; before=record['before']
    require(before is not None or record['operation']=='init','A missing old state requires an initialization record')
    require(revision==(before['revision']+1 if before else 1),'Invalid pending state revision')
    require(record['candidate_sha256']==hashlib.sha256(_json_bytes(candidate)).hexdigest(),'Pending candidate hash mismatch')
    require(record['history']==f'work/history/state-{revision:05d}.json','Invalid pending history location')
    run_file(run,record['history'])
    for relative in record['dependencies']: run_file(run,relative)
    archive=record.get('archive'); operations=record.get('file_ops',[])
    require(not operations or (record['operation']=='revise' and archive),'Invalid pending archive operation')
    if archive:
        root=run_file(run,archive['directory'])
        require(root.is_relative_to(run_file(run,'work/versions')),'Archive escapes work/versions')
        for op in operations:
            source=run_file(run,op['source']); target=run_file(run,op['target'])
            require(target.is_relative_to(root),'Archive target escapes its directory')
            if op['remove']:
                allowed={NAMES[s]+ext for s in range(archive['stage'],4) for ext in ('.docx','.txt')}
                require(source.parent==run_file(run,'deliverables') and source.name in allowed,'Invalid archive cleanup source')

def _finish_pending(run, record):
    """Replay the frozen journal before ordinary completed-artifact checks."""
    _validate_pending(run,record)
    pending=run_file(run,PENDING_FILE); pending_hash=sha(pending)
    path=state_path(run); actual=sha(path) if path.exists() else None
    old_hash=record['before']['sha256'] if record['before'] else None
    published=actual==record['candidate_sha256']
    require(published or actual==old_hash,'Pending state conflict: current state is neither recorded old nor candidate state')
    history=run_file(run,record['history'])
    if history.exists(): require(load(history)==record['candidate'],'History conflict: '+record['history'])
    _check_dependencies(run,record)
    if not published:
        for operation in record.get('file_ops',[]): _archive_file(run,operation)
    # A published state proves cleanup already ran: never delete a later draft on retry.
    for operation in record.get('file_ops',[]):
        target=run_file(run,operation['target'])
        require(target.is_file() and sha(target)==operation['sha256'],'Archive missing or changed: '+operation['target'])
    if record.get('archive'):
        archive=record['archive']; manifest=run_file(run,archive['directory'])/'manifest.json'
        _write_history(manifest,{'operation_id':record['operation_id'],'stage':archive['stage'],'reason':archive['reason'],
                                'before':record['before'],'candidate_sha256':record['candidate_sha256'],'files':record['file_ops']})
    if not published:
        for operation in record.get('file_ops',[]):
            source=run_file(run,operation['source'])
            if operation['remove'] and source.exists():
                require(sha(path)==old_hash,'Pending state conflict before archive cleanup')
                require(source.is_file() and sha(source)==operation['sha256'],'Archive source changed before cleanup: '+operation['source'])
                source.unlink()
        _check_dependencies(run,record)
    _write_history(run_file(run,record['history']),record['candidate'])
    if not published:
        require((sha(path) if path.exists() else None)==old_hash,'Pending state conflict before current replacement')
        atomic_json(path,record['candidate'])
    require(sha(path)==record['candidate_sha256'],'Current state did not match the committed candidate')
    require(sha(pending)==pending_hash,'Pending record changed during recovery')
    pending.unlink()
    return record

def _legacy_candidate(run, old, candidate):
    """Prove a narrow legacy transition, rather than trust a higher revision."""
    require(candidate.get('input')==old.get('input') and candidate.get('resources')==old.get('resources'),'Legacy orphan input/material identity differs')
    a=_state_payload(old); b=_state_payload(candidate)
    changed={key for key in set(a)|set(b) if a.get(key)!=b.get(key)}
    if changed<={'issues'}: return
    if changed=={'reads'}:
        old_reads=old.get('reads',{}); new_reads=candidate.get('reads',{})
        keys=[key for key in set(old_reads)|set(new_reads) if old_reads.get(key,[])!=new_reads.get(key,[])]
        require(len(keys)==1,'Legacy orphan has ambiguous reading changes')
        key=keys[0]; previous=old_reads.get(key,[]); receipts=new_reads.get(key,[])
        require(len(receipts)==len(previous)+1 and receipts[:-1]==previous,'Legacy orphan is not one appended reading receipt')
        receipt=receipts[-1]; source=upstream(run,old,int(key)); data=inspect(source)
        require(receipt['source_sha256']==data['sha256'] and 1<=receipt['start']<=receipt['end']<=len(data['records']),'Legacy orphan reading source/range invalid')
        require(receipt['chunk_sha256']==digest(data['records'][receipt['start']-1:receipt['end']]),'Legacy orphan reading hash invalid')
        return
    if changed=={'progress'}:
        previous=old.get('progress',{}); progress=candidate.get('progress',{})
        keys=[key for key in set(previous)|set(progress) if previous.get(key)!=progress.get(key)]
        require(len(keys)==1 and keys[0] in progress,'Legacy orphan has ambiguous progress changes')
        saved=progress[keys[0]]
        require(saved.get('content_files') and saved.get('snapshot') and saved.get('sha256'),'Legacy orphan lacks checkpoint evidence')
        _progress_files(run,saved); return
    raise ValueError('Legacy orphan lacks a verifiable operation/source relationship for fields '+', '.join(sorted(changed))+'; pending operation/commit or archive evidence is missing; preserve history for inspection')

def _recover_state(run):
    pending=run_file(run,PENDING_FILE); recovered=None
    if pending.exists(): recovered=_finish_pending(run,load(pending))
    path=state_path(run)
    require(path.is_file(),'State missing; a complete pending initialization record and input copy are required')
    state=load(path)
    future=sorted((int(match.group(1)),p) for p in (Path(run)/'work/history').glob('state-*.json')
                  if (match:=re.fullmatch(r'state-(\d+)\.json',p.name)) and int(match.group(1))>state['revision'])
    for revision,history in future:
        require(revision==state['revision']+1,'Legacy orphan history has a revision gap; no state was skipped')
        parent=run_file(run,f"work/history/state-{state['revision']:05d}.json")
        require(parent.is_file() and load(parent)==state,'Legacy orphan lacks matching predecessor history')
        candidate=load(history)
        require(candidate.get('revision')==revision,'Legacy orphan revision/content mismatch')
        _legacy_candidate(run,state,candidate)
        record=_pending_record(run,state,candidate,'legacy-recovery')
        atomic_json(pending,record); recovered=_finish_pending(run,record); state=load(path)
    return _State(state,sha(path),recovered)

def _pending_record(run, old, candidate, operation, file_ops=None, archive=None):
    return {'schema':1,'operation_id':uuid.uuid4().hex,'operation':operation,
            'before':{'revision':old['revision'],'sha256':sha(state_path(run))} if old is not None else None,
            'candidate':candidate,'candidate_sha256':hashlib.sha256(_json_bytes(candidate)).hexdigest(),
            'history':f"work/history/state-{candidate['revision']:05d}.json",'dependencies':_state_dependencies(run,candidate),
            'file_ops':file_ops or [],'archive':archive}

@_locked
def save_state(run, state, *, operation='save', file_ops=None, archive=None):
    pending=run_file(run,PENDING_FILE)
    old=_recover_state(run) if state_path(run).exists() or pending.exists() else None
    if old is not None and old.recovered and _state_payload(state)==_state_payload(old):
        state.clear(); state.update(deepcopy(dict(old)))
        if isinstance(state,_State): state.base_sha=old.base_sha
        return
    if old is not None:
        require(state.get('revision',0)==old['revision'],'Stale state revision; reload before saving')
        require(getattr(state,'base_sha',old.base_sha)==old.base_sha,'Stale state hash; another operation changed it')
    else:
        require(operation=='init','Only a recorded initialization may create the first state')
        require(not list((Path(run)/'work/history').glob('state-*.json')),'Initialization has orphan history but no pending record')
    candidate=deepcopy(dict(state)); candidate.pop('recovery_status',None); candidate.pop('checkpoint_changes',None)
    candidate['updated_at']=now(); candidate['revision']=(old['revision'] if old else 0)+1
    record=_pending_record(run,old,candidate,operation,file_ops,archive)
    _validate_pending(run,record); _check_dependencies(run,record)
    require(not pending.exists(),'An unfinished pending state must be recovered first')
    atomic_json(pending,record)
    _finish_pending(run,record)
    state.clear(); state.update(deepcopy(candidate))
    if isinstance(state,_State): state.base_sha=sha(state_path(run))
@_locked
def current(run):
    state=_recover_state(run); run=Path(run)
    require(sha(run_file(run,state['input']['copy']))==state['input']['sha256'],'Input copy changed; start a new batch')
    require(resources()==state['resources'],'Materials changed; revise from affected stage or start a new batch')
    for key,item in state['stages'].items():
        if item['status']=='complete':
            for f,h in item['artifacts'].items(): require(sha(run_file(run,f))==h,'Completed artifact changed: '+f)
    state['checkpoint_changes']=[rel for progress in state.get('progress',{}).values()
        for rel,h in progress.get('sha256',{}).items() if not run_file(run,rel).is_file() or sha(run_file(run,rel))!=h]
    if state.get('revisions'):
        revision=state['revisions'][-1]; progress=state.get('progress',{}).get(str(state['stage']))
        needs_relocation=progress is None and str(state['stage']) not in state['stages']
        state['recovery_status']={'stage':state['stage'],'reason':revision['reason'],'archive':revision['backup'],
            'needs_relocation':needs_relocation,'next_start':progress.get('next_start') if progress else None,
            'message':'按回修原因重新定位；尚无新的有效checkpoint' if needs_relocation else '按当前有效状态继续'}
    return state
def initialize(source,run):
    source=Path(source).resolve(); run=Path(run).resolve()
    require(source.is_file(),'Input missing')
    inspect(source)
    if run.exists():
        require(run_file(run,PENDING_FILE).is_file(),'Run directory exists; use status to resume')
        with _run_lock(run):
            if run_file(run,PENDING_FILE).exists():
                recovered=_recover_state(run)
                if recovered.recovered['operation']=='init' and recovered['input']['sha256']==sha(source): return recovered
        raise ValueError('Run directory exists; use status to resume')
    bound=resources()
    try: run.mkdir(parents=True,exist_ok=False)
    except FileExistsError as error: raise ValueError('Run directory exists; use status to resume') from error
    with _run_lock(run):
        for sub in ['input','work','deliverables','notes']: (run/sub).mkdir(parents=True,exist_ok=True)
        target=run/'input'/source.name; shutil.copy2(source,target)
        state={'schema':1,'created_at':now(),'revision':0,'input':{'source':str(source),'copy':target.relative_to(run).as_posix(),'sha256':sha(target)},
               'resources':bound,'stage':1,'reads':{},'progress':{},'stages':{},'issues':[]}
        save_state(run,state,operation='init'); return state
def upstream(run,state,stage):
    require(stage in (1,2,3),'Bad stage')
    if stage==1: return run_file(run,state['input']['copy'])
    prior=state['stages'].get(str(stage-1),{})
    require(prior.get('status')=='complete','Previous COMPLETE stage is required')
    return Path(run)/'deliverables'/(NAMES[stage-1]+'.txt')
@_locked
def read_chunk(run,stage,start,count):
    state=current(run); source=upstream(run,state,stage); data=inspect(source)
    require(start>=1 and count>0 and start<=len(data['records']),'Bad read range')
    end=min(len(data['records']),start+count-1); chunk=data['records'][start-1:end]
    return {'source_sha256':data['sha256'],'start':start,'end':end,'total':len(data['records']),
            'chunk_sha256':digest(chunk),'records':chunk}
@_locked
def acknowledge(run,stage,start,end,chunk_sha,note):
    state=current(run); data=read_chunk(run,stage,start,end-start+1)
    require(data['end']==end and data['chunk_sha256']==chunk_sha,'Read receipt mismatch')
    require(note.strip(),'Reading note required')
    receipt={k:v for k,v in data.items() if k!='records'}; receipt.update({'note':note,'acknowledged_at':now()})
    state['reads'].setdefault(str(stage),[]).append(receipt); save_state(run,state,operation='ack-read'); return receipt
def fully_read(run,state,stage):
    data=inspect(upstream(run,state,stage)); seen=set()
    for r in state['reads'].get(str(stage),[]):
        if r['source_sha256']==data['sha256']: seen.update(range(r['start'],r['end']+1))
    require(seen==set(range(1,len(data['records'])+1)),'Full upstream reading is not acknowledged')
    return data['sha256']
@_locked
def checkpoint(run,stage,progress_file):
    state=current(run); progress=load(progress_file)
    for k in ['completed_ranges','reviewed_ranges','next_start','content_files','issues']:
        require(k in progress,'Missing progress field: '+k)
    require(progress['content_files'],'Checkpoint must refer to real accumulated content')
    hashes={}
    for rel in progress['content_files']:
        p=run_file(run,rel); require(p.is_file(),'Bad checkpoint content path')
        hashes[rel]=sha(p)
    dest=Path(run)/'work/checkpoints'/f'{stage}-{datetime.now().strftime("%Y%m%d%H%M%S%f")}'
    dest.mkdir(parents=True)
    for i,rel in enumerate(hashes): shutil.copy2(run_file(run,rel),dest/f'{i:03d}-{run_file(run,rel).name}')
    progress['sha256']=hashes; progress['snapshot']=dest.relative_to(run).as_posix(); state.setdefault('progress',{})[str(stage)]=progress
    save_state(run,state,operation='checkpoint'); return progress
@_locked
def commit(run,stage,review_path):
    state=current(run); require(str(stage) not in state['stages'] or state['stages'][str(stage)]['status']!='complete','Stage already complete; use revise')
    source_hash=fully_read(run,state,stage); review=load(review_path)
    for key in ['complete_range','semantic_review','scope_review','continuity_review','issues']:
        require(key in review,'Missing review: '+key)
    require(review['complete_range'] and all(review[k] is True for k in ['semantic_review','scope_review','continuity_review']),'Stage review incomplete')
    require(not review['issues'],'Unresolved issues: retain draft and progress; do not mark complete')
    artifacts={}
    for suffix in ['.txt','.docx']:
        p=Path(run)/'deliverables'/(NAMES[stage]+suffix)
        require(p.is_file() and plain(p).strip(),'Missing complete body')
        artifacts[p.relative_to(run).as_posix()]=sha(p)
    doc=Path(run)/'deliverables'/(NAMES[stage]+'.docx'); txt=doc.with_suffix('.txt')
    require(plain(doc)==plain(txt),'DOCX/TXT text differs')
    result={'body_equal':True}
    voices_path=Path(run)/'work/voices.json'; require(voices_path.is_file(),'Model-confirmed voices.json required')
    voices=load(voices_path)
    require(all(v.get('origin') in ('original','added') for v in voices),'Voice origin required')
    require(len({v['id'] for v in voices})==len(voices),'Duplicate voice identifiers')
    if stage==1:
        selected_patch=Path(run)/'work/translation-patch.json'
        require(selected_patch.is_file(),'Stage1 selected-range patch is required')
        source=run_file(run,state['input']['copy'])
        check_dir=Path(run)/'work/scope-verification'/datetime.now().strftime('%Y%m%d%H%M%S%f')
        check_dir.mkdir(parents=True)
        recomputed=check_dir/('checked'+source.suffix)
        scope=patch(source,load(selected_patch),recomputed)
        if source.suffix.lower()=='.docx':
            with zipfile.ZipFile(recomputed) as expected,zipfile.ZipFile(doc) as actual:
                require(expected.namelist()==actual.namelist(),'Stage1 reconstructed the DOCX package')
                require(all(expected.read(n)==actual.read(n) for n in expected.namelist()),'Stage1 output differs from selected-range patch')
        else: require(plain(recomputed)==plain(txt),'Stage1 TXT differs from selected-range patch')
        scope['output_sha256']=sha(doc if source.suffix.lower()=='.docx' else txt)
        atomic_json(Path(run)/'work/stage1-scope-check.json',scope)
        artifacts['work/translation-patch.json']=sha(selected_patch)
        artifacts['work/stage1-scope-check.json']=sha(Path(run)/'work/stage1-scope-check.json')
        require(all(v['origin']=='original' for v in voices),'Stage1 cannot contain added voices')
        for v in voices:
            require(v.get('source_locations') and v['text'] in plain(txt),'Voice mapping missing from translation body')
        atomic_json(Path(run)/'work/voices-stage1.json',voices)
    else:
        originals=load(Path(run)/'work/voices-stage1.json')
        require([v for v in voices if v['origin']=='original']==originals,'Original voice ledger changed')
        timeline_path=Path(run)/f'work/timeline-stage{stage}.json'
        timeline=load(timeline_path); result.update(check_timeline(timeline,voices))
        cursor=0; body=plain(txt)
        for ep in timeline['episodes']:
            for seg in ep['segments']:
                for event in seg['voices']:
                    fragment=event['text'].strip()
                    found=body.find(fragment,cursor)
                    require(found>=0,'Playback text absent/out of order in deliverable: '+event['id'])
                    cursor=found+len(fragment)
        result['playback_fragments_present_in_body_order']=True
        if stage==3:
            require(timeline==load(Path(run)/'work/timeline-stage2.json'),'Stage3 changed locked stage2 production data')
        artifacts[timeline_path.relative_to(run).as_posix()]=sha(timeline_path)
    voice_snapshot=Path(run)/f'work/voices-stage{stage}.json'
    atomic_json(voice_snapshot,voices)
    artifacts[voice_snapshot.relative_to(run).as_posix()]=sha(voice_snapshot)
    # Freeze reviews in history, rather than trusting a mutable boolean later.
    review_copy=Path(run)/'work/reviews'/f'{stage}-{datetime.now().strftime("%Y%m%d%H%M%S%f")}.json'
    new_json(review_copy,review); artifacts[review_copy.relative_to(run).as_posix()]=sha(review_copy)
    state['stages'][str(stage)]={'status':'complete','upstream_sha256':source_hash,'artifacts':artifacts,'checks':result,'completed_at':now()}
    state['stage']=min(stage+1,3); save_state(run,state,operation='commit'); return state['stages'][str(stage)]
@_locked
def revise(run,stage,reason):
    # No recursive deletion, all previous files retained in a local version.
    state=_recover_state(run); require(reason.strip(),'Revision reason required')
    require(stage in (1,2,3),'Bad revision stage')
    if state.recovered and state.recovered['operation']=='revise':
        previous=state.recovered['archive']
        if previous['stage']==stage and previous['reason']==reason: return state
    bound=resources()
    old={m['role']:m['sha256'] for m in state['resources']}
    affected=[(1 if m['role']=='stage1_instruction' else 2 if m['role'].startswith('stage2') else 3)
              for m in bound if old.get(m['role'])!=m['sha256']]
    require(not affected or stage<=min(affected),'Revision must begin at the earliest changed material stage')
    dest=Path(run).resolve()/'work/versions'/uuid.uuid4().hex
    operations={}
    def archive_file(relative,expected=None,remove=False):
        artifact=run_file(run,relative)
        require(artifact.is_file(),'Revision evidence is missing: '+str(relative))
        actual=sha(artifact)
        require(expected is None or actual==expected,'Revision evidence hash mismatch: '+str(relative))
        target=dest/artifact.name if remove else run_file(dest,relative)
        operations[str(artifact)]={'source':artifact.relative_to(Path(run).resolve()).as_posix(),
            'target':target.relative_to(Path(run).resolve()).as_posix(),'sha256':actual,'remove':remove}
    archive_file(STATE_FILE)
    for s in range(stage,4):
        for relative,expected in state['stages'].get(str(s),{}).get('artifacts',{}).items():
            artifact=run_file(run,relative)
            archive_file(relative,expected,artifact.parent==run_file(run,'deliverables'))
        for relative,expected in _progress_files(run,state.get('progress',{}).get(str(s),{})).items(): archive_file(relative,expected)
        known=[f'work/stage{s}-body.txt',f'work/voices-stage{s}.json',f'work/review-stage{s}.json']
        known+=['work/translation-patch.json','work/stage1-scope-check.json'] if s==1 else [f'work/timeline-stage{s}.json']
        for relative in known:
            if run_file(run,relative).is_file(): archive_file(relative)
        for ext in ('.txt','.docx'):
            p=Path(run)/'deliverables'/(NAMES[s]+ext)
            if p.exists(): archive_file(p.relative_to(run).as_posix(),remove=True)
        state['stages'].pop(str(s),None); state['reads'].pop(str(s+1),None)
        state.get('progress',{}).pop(str(s),None)
    if run_file(run,'work/voices.json').is_file(): archive_file('work/voices.json')
    state['resources']=bound; state['stage']=stage
    state.setdefault('revisions',[]).append({'from':stage,'reason':reason,'backup':dest.relative_to(run).as_posix(),'at':now()})
    save_state(run,state,operation='revise',file_ops=list(operations.values()),
               archive={'directory':dest.relative_to(Path(run).resolve()).as_posix(),'stage':stage,'reason':reason})
    return state

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('resources')
    c=sub.add_parser('inspect'); c.add_argument('source'); c.add_argument('--out')
    c=sub.add_parser('init'); c.add_argument('source'); c.add_argument('run')
    c=sub.add_parser('read'); c.add_argument('run'); c.add_argument('--stage',type=int,required=True); c.add_argument('--start',type=int,default=1); c.add_argument('--count',type=int,default=150)
    c=sub.add_parser('ack-read'); c.add_argument('run'); c.add_argument('--stage',type=int,required=True); c.add_argument('--start',type=int,required=True); c.add_argument('--end',type=int,required=True); c.add_argument('--sha',required=True); c.add_argument('--note',required=True)
    c=sub.add_parser('patch'); c.add_argument('source'); c.add_argument('changes'); c.add_argument('output')
    c=sub.add_parser('extract'); c.add_argument('source'); c.add_argument('output')
    c=sub.add_parser('export'); c.add_argument('body'); c.add_argument('docx'); c.add_argument('txt')
    c=sub.add_parser('checkpoint'); c.add_argument('run'); c.add_argument('--stage',type=int,required=True); c.add_argument('progress')
    c=sub.add_parser('commit'); c.add_argument('run'); c.add_argument('--stage',type=int,required=True); c.add_argument('review')
    c=sub.add_parser('status'); c.add_argument('run')
    c=sub.add_parser('revise'); c.add_argument('run'); c.add_argument('--stage',type=int,choices=[1,2,3],required=True); c.add_argument('--reason',required=True)
    c=sub.add_parser('check-timeline'); c.add_argument('timeline'); c.add_argument('voices'); c.add_argument('--against')
    a=p.parse_args(argv)
    if a.command=='resources': result=resources()
    elif a.command=='inspect':
        result=inspect(a.source)
        if a.out: new_json(a.out,result); result={k:v for k,v in result.items() if k!='records'}
    elif a.command=='init': result=initialize(a.source,a.run)
    elif a.command=='read': result=read_chunk(a.run,a.stage,a.start,a.count)
    elif a.command=='ack-read': result=acknowledge(a.run,a.stage,a.start,a.end,a.sha,a.note)
    elif a.command=='patch': result=patch(a.source,load(a.changes),a.output)
    elif a.command=='extract': write_new(a.output,plain(a.source)); result={'output':a.output,'sha256':sha(a.output)}
    elif a.command=='export': result=export(a.body,a.docx,a.txt)
    elif a.command=='checkpoint': result=checkpoint(a.run,a.stage,a.progress)
    elif a.command=='commit': result=commit(a.run,a.stage,a.review)
    elif a.command=='status': result=current(a.run)
    elif a.command=='revise': result=revise(a.run,a.stage,a.reason)
    elif a.command=='check-timeline':
        t=load(a.timeline); result=check_timeline(t,load(a.voices))
        if a.against: require(t==load(a.against),'Production information differs'); result['locked_data_equal']=True
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try: main()
    except (ValueError,OSError,KeyError,zipfile.BadZipFile,ET.XMLSyntaxError) as error:
        print(f'ERROR: {error}',file=sys.stderr); sys.exit(2)
