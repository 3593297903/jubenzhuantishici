"""File mechanics for a model-operated three-stage drama workflow.

No language model, translation, shot design, timing estimation or network calls.
Requires the environment's bundled Python with lxml and python-docx.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from functools import lru_cache, wraps
import hashlib
import json
import math
import os
from pathlib import Path
import re
from runpy import run_path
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

@lru_cache(maxsize=8)
def _check_bound_docx(path, expected_sha):
    # Avoid reparsing the same four books at every state read in one process.
    data = inspect(path)
    require(data['sha256'] == expected_sha and data['records'], 'Unreadable or changed DOCX: '+path.name)


def resources(package=PACKAGE):
    package=Path(package).resolve(); manifest=load(package/'references/resources.json')
    require(len(manifest['materials'])==7,'Exactly seven bound materials required')
    checked=[]
    for m in manifest['materials']:
        p=(package/m['path']).resolve()
        require(p.is_relative_to(package),'Resource path escapes skill package')
        require(p.is_file(),'Missing resource: '+m['path'])
        actual = sha(p)
        require(actual==m['package_sha256'],'Resource version changed: '+m['path'])
        if p.suffix=='.docx': _check_bound_docx(p, actual)
        else: p.read_text(encoding='utf-8-sig')
        checked.append({'role':m['role'],'path':m['path'],'sha256':actual})
    return checked

def study_references(stage, uses=None, package=PACKAGE):
    """Verify the ordered reading record, then return the chosen passages from the actual DOCX."""
    package = Path(package)
    materials = load(package/'references/resources.json')['materials']
    index = load(package/'references/reference-reading.json')
    roles = ('stage2_reference_1', 'stage2_reference_2', 'stage2_reference_3') if stage == 2 else ('stage3_reference',)
    require(stage in (2, 3), 'References are used in stage 2 or 3')
    if uses is not None:
        require(isinstance(uses, dict) and set(uses) == set(roles), 'reference_uses must cover this stage’s bound references')
    paths = {m['role']: m for m in materials}
    passages = []
    for role in roles:
        entry, material = index[role], paths[role]
        path = (package/material['path']).resolve()
        require(path.is_relative_to(package.resolve()), 'Reference path escapes package')
        document = inspect(path)
        records = document['records']
        sequence = [[r['location'], r['text']] for r in records]
        encoded = json.dumps(sequence, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        digest = hashlib.sha256(encoded).hexdigest()
        require(document['sha256'] == entry['document_sha256'] == material['package_sha256']
                and len(records) == entry['records'] and digest == entry['ordered_sha256'],
                'Reference reading index differs from the bound original: '+role)
        body = [r for r in records if r['location'].startswith('word/document.xml#p')]
        if uses is None:
            first, last = entry['passage']
        else:
            row = uses[role]
            require(isinstance(row, dict), 'Expected a reference use for '+role)
            first, last = row.get('first'), row.get('last')
        require(type(first) is int and type(last) is int and 0 <= first <= last < len(body),
                'Reference passage outside document body: '+role)
        selected = body[first:last+1]
        require(any(r['text'].strip() for r in selected), 'Empty reference passage: '+role)
        passages.append({'role': role, 'file': material['path'], 'document_sha256': document['sha256'],
                         'ordered_records': len(records), 'ordered_sha256': digest, 'method': entry['method'],
                         'first': first, 'last': last, 'passage': selected})
    return passages


def check_reference_uses(stage, review, shot_lines):
    uses = review.get('reference_uses')
    require(isinstance(uses, dict), '缺少 reference_uses，请把范本片段和实际成稿镜头对应')
    passages = study_references(stage, uses)
    for passage in passages:
        row = uses[passage['role']]
        decision, quote = row.get('decision'), row.get('quote')
        require(isinstance(decision, str) and decision.strip(), 'Reference decision missing: '+passage['role'])
        lines = shot_lines.get((row.get('episode'), row.get('segment'), row.get('shot')), ())
        require(isinstance(quote, str) and quote.strip() and any(quote.strip() in line for line in lines),
                'Reference decision lacks a quote in its printed shot: '+passage['role'])
    return {'references': len(passages), 'printed_evidence': len(uses)}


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
        elif re.match(r'^(第\d+集|第\d+生成段|【段落信息】|制作集\s+\S+\s*[|｜])',line): p.style='Heading 1'
        elif line in ('基础设定','氛围与画质','分镜内容','段尾承接') or re.match(r'^生成段\s+\S+\s*[|｜]', line): p.style='Heading 2'
    Path(docx_out).parent.mkdir(parents=True,exist_ok=True)
    with Path(docx_out).open('xb') as f: doc.save(f)
    write_new(txt_out,body)
    require(plain(docx_out)==body,'DOCX/TXT body mismatch')
    return {'docx_sha256':sha(docx_out),'txt_sha256':sha(txt_out),'body_equal':True}

def check_timeline(timeline, voices):
    """Check explicit model-specified coordinates and playback, not performance quality."""
    from decimal import Decimal
    voice_map={v['id']:v for v in voices}
    require(len(voice_map)==len(voices),'Duplicate voice id')
    events=[]; shot_ids=[]; episode_ids=[]; segment_ids=[]; durations=[]
    for ep in timeline['episodes']:
        previous_segment_last=None
        require(ep['id'] not in episode_ids,'Duplicate episode id'); episode_ids.append(ep['id'])
        total=Decimal(0)
        for seg in ep['segments']:
            key=(ep['id'],seg['id']); require(key not in segment_ids,'Duplicate segment id'); segment_ids.append(key)
            d=seg['duration']; require(isinstance(d,(int,float)) and math.isfinite(d) and SEGMENT_MIN_SECONDS<=d<=SEGMENT_MAX_SECONDS,
                f'Segment must be {SEGMENT_MIN_SECONDS}–{SEGMENT_MAX_SECONDS}s')
            require(abs(Decimal(str(seg['episode_start']))-total)<Decimal('0.000001'),'Bad cumulative position')
            total+=Decimal(str(d)); end=0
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
        require(0<total<=90,'Episode must be at most 90s'); durations.append(float(total))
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
    for key in ('source_facts', 'first_cut', 'source_plan', 'source_read', 'screen_read', 'first_read', 'final_cut'):
        if pointer := state.get(key): result[pointer['path']]=pointer['sha256']
    for pointer in state.get('source_plan_history', []): result[pointer['path']]=pointer['sha256']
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

def _review_contract(run, state):
    """Pin the review rules to creation, including during journal replay and repair."""
    release = state.get('package_version')
    directing = state.get('directing_version')
    require(directing in (None, 1, 2, 3, 4), '当前安装包不支持本批的导演契约')
    modern = release == 'v0.4.1'
    if modern:
        require(directing == 4 and type(state.get('review_version')) is int and state['review_version'] == 2,
                'v0.4.1 批次须使用导演契约 4 和审查规则 review_version=2')
        require(all(state.get(k) == 1 for k in ('cue_review', 'printed_layout', 'director_pass',
                'reference_pass', 'whole_shot_packing', 'source_plan_version')), '新版批次缺少必要的交付检查')
    else:
        require('review_version' not in state, '旧批次不能改用新版审查规则')
        if directing == 4 or release == 'v0.4.0':
            require(directing == 4 and release == 'v0.4.0', '导演契约 4 的包版本缺失或不受支持')
    # Compare the original history even if both labels have been changed or removed.
    creation = run_file(run, 'work/history/state-00001.json')
    if creation.is_file():
        original = load(creation)
        if directing == 4 or original.get('directing_version') == 4:
            require(all(original.get(k) == state.get(k) for k in
                        ('package_version', 'directing_version', 'review_version')), '建批版本与当前审查规则不一致')
    elif modern:
        require(state['revision'] == 1, '缺少新批次的建批记录')
    if directing != 4:
        return
    for key in ('first_cut', 'final_cut'):
        if pointer := state.get(key):
            path = run_file(run, pointer['path'])
            require(path.is_file() and sha(path) == pointer['sha256'], f'{key} 封存的导演记录已改变')
            frozen = load(path)
            require(frozen.get('directing_version') == directing and
                    ('review_version' in frozen) == modern and
                    frozen.get('review_version') == state.get('review_version'),
                    f'{key} 与建批审查规则 review_version 不一致')


def _validate_pending(run, record):
    require(record.get('schema')==1 and re.fullmatch(r'[0-9a-f]{32}',record.get('operation_id','')),'Invalid pending operation id/schema')
    candidate=record['candidate']; revision=candidate['revision']; before=record['before']
    require(before is not None or record['operation']=='init','A missing old state requires an initialization record')
    require(revision==(before['revision']+1 if before else 1),'Invalid pending state revision')
    require(record['candidate_sha256']==hashlib.sha256(_json_bytes(candidate)).hexdigest(),'Pending candidate hash mismatch')
    _review_contract(run, candidate)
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
    _review_contract(run, state)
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
    if first := state.get('first_cut'):
        require(sha(run_file(run,first['path']))==first['sha256'],'Saved first cut changed')
    if plan := state.get('source_plan'):
        require(sha(run_file(run,plan['path']))==plan['sha256'],'Saved source plan changed')
    for pointer in [state.get('source_facts'), state.get('source_read'), state.get('screen_read'), state.get('first_read'),
                    state.get('final_cut'), *state.get('source_plan_history', [])]:
        if pointer:
            require(sha(run_file(run,pointer['path']))==pointer['sha256'],'封存的导演记录已改变')
    if state.get('revisions'):
        revision=state['revisions'][-1]; progress=state.get('progress',{}).get(str(state['stage']))
        needs_relocation=progress is None and str(state['stage']) not in state['stages']
        state['recovery_status']={'stage':state['stage'],'reason':revision['reason'],'archive':revision['backup'],
            'needs_relocation':needs_relocation,'next_start':progress.get('next_start') if progress else None,
            'message':'按回修原因重新定位；尚无新的有效checkpoint' if needs_relocation else '按当前有效状态继续'}
        if all(state['stages'].get(str(i), {}).get('status') == 'complete' for i in (1, 2, 3)):
            state['recovery_status'].update(needs_relocation=False, next_start=None,
                                            message='三阶段已完成，可直接读取六份成品。')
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
    entry = (PACKAGE/'SKILL.md').read_text(encoding='utf-8')
    release = re.search(r'^  version: (v\d+\.\d+\.\d+)$', entry, re.M)
    require(release and release[1] == 'v0.4.1', '技能入口与工作流版本不符，请校验 v0.4.1 安装清单')
    try: run.mkdir(parents=True,exist_ok=False)
    except FileExistsError as error: raise ValueError('Run directory exists; use status to resume') from error
    with _run_lock(run):
        for sub in ['input','work','deliverables','notes']: (run/sub).mkdir(parents=True,exist_ok=True)
        target=run/'input'/source.name; shutil.copy2(source,target)
        state={'schema':1,'printed_layout':1,'director_pass':1,'reference_pass':1,'whole_shot_packing':1,'created_at':now(),'revision':0,'input':{'source':str(source),'copy':target.relative_to(run).as_posix(),'sha256':sha(target)},
               'source_plan_version':1,'directing_version':4,'review_version':2,'cue_review':1,'package_version':release[1],'resources':bound,
               'stage':1,'reads':{},'progress':{},'stages':{},'issues':[]}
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
def source_facts(run, facts_file):
    state = current(run)
    require(state.get('directing_version') in (3, 4), '本入口适用于 v0.3.4 起的新批次')
    upstream_sha = fully_read(run, state, 2)
    raw = inspect(run_file(run, state['input']['copy']))
    facts = load(facts_file)
    counts = run_path(str(PACKAGE/'scripts/verify_delivery.py'))['validate_facts'](facts, raw['records'])
    snapshot = dict(facts=facts, input_sha256=raw['sha256'], upstream_sha256=upstream_sha)
    saved = _freeze_directing(run, state, 'source_facts', 'source-facts', snapshot)
    return dict(snapshot=saved['path'], sha256=saved['sha256'], **counts)


def registered_facts(run, state, source_sha, upstream_sha):
    pointer = state.get('source_facts')
    require(pointer, '先独立阅读原稿并封存 source-facts，再按整场戏定组')
    sealed = load(run_file(run, pointer['path']))
    require(sealed['input_sha256'] == source_sha and sealed['upstream_sha256'] == upstream_sha,
            '原稿事实清单与当前原稿或英文稿版本不同')
    return sealed['facts']


@_locked
def source_plan(run, draft_file, changes_file=None):
    state = current(run)
    require(state.get('source_plan_version') == 1, '旧批次沿用建批时的原场契约')
    upstream_hash = fully_read(run, state, 2)
    source = inspect(run_file(run, state['input']['copy']))
    draft = load(draft_file)
    verifier = run_path(str(PACKAGE/'scripts/verify_delivery.py'))
    version = state.get('directing_version')
    directed = version in (1, 2, 3, 4)
    if version in (3, 4):
        facts = registered_facts(run, state, source['sha256'], upstream_hash)
        draft = verifier['plan_with_facts'](draft, facts)
    scenes, points, _, _ = verifier['source_inventory'](draft, source['records'], directed=directed)
    originals = load(run_file(run, 'work/voices-stage1.json')) if version in (2, 3, 4) else ()
    count = verifier['directing_plan'](draft, source['records'], version, originals) if directed else None
    canonical = json.loads(json.dumps(draft, ensure_ascii=False, sort_keys=True))
    snapshot = {'input_sha256': source['sha256'], 'upstream_sha256': upstream_hash, 'plan': canonical}
    if version in (3, 4):
        snapshot['source_facts_sha256'] = state['source_facts']['sha256']
    previous = state.get('source_plan')
    if changes_file is not None:
        require(directed and previous and not state.get('first_cut'), '仅可在分配镜号前修订已登记的组界')
        changes = load(changes_file)
        old = load(run_file(run, previous['path']))
        if canonical == old['plan']:
            require(old.get('changes') == changes, '同一修订请使用原有改组依据')
            return {'snapshot':previous['path'], 'scenes':len(scenes), 'points':len(points), 'groups':count}
        require(changes, '修改已登记的导演方案须写改动依据')
        run_path(str(PACKAGE/'scripts/directed_cut.py'))['change_history'](old['plan'], canonical, changes)
        snapshot.update(previous=previous['sha256'], changes=changes)
    elif previous and load(run_file(run, previous['path']))['plan'] == canonical and directed:
        return {'snapshot':previous['path'], 'scenes':len(scenes), 'points':len(points), 'groups':count}
    checksum = hashlib.sha256(_json_bytes(snapshot)).hexdigest()
    relative = f'work/source-plans/{checksum}.json'
    pointer = {'path': relative, 'sha256': checksum}
    if previous and changes_file is None:
        require(state['source_plan'] == pointer, '原稿登记已冻结，新增或更正放入二排记录')
    else:
        require(not state.get('first_cut') and '2' not in state['stages'], '原稿登记须在首排前完成')
        _write_history(run_file(run, relative), snapshot)
        if previous: state.setdefault('source_plan_history', []).append(previous)
        state['source_plan'] = pointer
        save_state(run, state, operation='source-plan')
    result = {'snapshot': relative, 'scenes': len(scenes), 'points': len(points)}
    if directed: result['groups'] = count
    return result


@_locked
def first_cut(run, timeline_file, scene_file=None):
    state = current(run)
    if state.get('directing_version') in (1, 2, 3, 4):
        require(state.get('source_plan'), '分配镜号前请先保存 source-plan 剧情组')
        require(scene_file is None, '本版 first-cut 从剧情组手稿编镜，不能提交已编号的时间线')
        return _directed_cut(run, state, timeline_file, final=False)
    require(state.get('director_pass') == 1, '这个批次沿用创建时的工作契约')
    require(scene_file is not None, '旧批次 first-cut 需要时间线和原场清单')
    upstream_sha = fully_read(run, state, 2)
    timeline, scenes = load(timeline_file), load(scene_file)
    voices = load(Path(run)/'work/voices.json')
    originals = [v for v in voices if v.get('origin') == 'original']
    require(originals == load(Path(run)/'work/voices-stage1.json'), '首排原话与已提交英文稿不一致')
    stats = check_timeline(timeline, voices)
    source = inspect(run_file(run, state['input']['copy']))
    positions = {r['location'] for r in source['records'] if r['text'].strip()}
    verifier = run_path(str(Path(__file__).with_name('verify_delivery.py')))
    verifier['check_scene_plan'](scenes, timeline, positions)
    snapshot = {'upstream_sha256': upstream_sha, 'scenes': scenes, 'timeline': timeline, 'voices': voices}
    if state.get('source_plan_version') == 1:
        pointer = state.get('source_plan')
        require(pointer, '分配镜号前请先保存 source-plan 原稿登记')
        saved = load(run_file(run, pointer['path']))
        require(saved['upstream_sha256'] == upstream_sha and saved['input_sha256'] == source['sha256'],
                '原稿登记对应的输入或英文稿已改变')
        registered = {row['id']: row['source'] for row in saved['plan']['scenes']}
        require({row['id']: row['source'] for row in scenes} == registered, '首排原场未逐一对应原稿登记')
        snapshot['source_plan_sha256'] = pointer['sha256']
    checksum = hashlib.sha256(_json_bytes(snapshot)).hexdigest()
    relative = f'work/first-cuts/{checksum}.json'
    pointer = {'path': relative, 'sha256': checksum}
    if state.get('first_cut'):
        require(state['first_cut'] == pointer, '本轮首排已保存；二排改定稿，旧首排用于比较')
    else:
        require('2' not in state['stages'], '阶段二已完成')
        _write_history(run_file(run, relative), snapshot)
        state['first_cut'] = pointer
        save_state(run, state, operation='first-cut')
    covered = {v['id']: set() for v in originals}
    for episode in timeline['episodes']:
        for segment in episode['segments']:
            for event in segment['voices']:
                if event['id'] in covered:
                    for shot in segment['shots']:
                        if min(shot['end'], event['end']) > max(shot['start'], event['start']):
                            covered[event['id']].add(shot['id'])
    repeated = verifier['repeated_shot_fields'](timeline)
    return {'snapshot': relative, 'scenes': len(scenes), 'shots': stats['shots'], 'segments': stats['segments'],
            'three_repeated_fields': {'count': len(repeated), 'first_locations': repeated[:8]},
            'original_voices': len(covered), 'original_voices_across_cuts': sum(len(ids) > 1 for ids in covered.values()),
            'voices_to_rehearse': verifier['voice_rehearsal'](timeline, voices)}


def _freeze_directing(run, state, key, directory, content):
    canonical = json.loads(json.dumps(content, ensure_ascii=False, sort_keys=True))
    checksum = hashlib.sha256(_json_bytes(canonical)).hexdigest()
    relative = f'work/{directory}/{checksum}.json'
    pointer = {'path': relative, 'sha256': checksum}
    if key in state:
        require(state[key] == pointer, f'{key} 已封存，请保留原稿对照；定稿回修使用 revise --stage 2')
    else:
        require('2' not in state['stages'], '阶段二已提交')
        _write_history(run_file(run, relative), canonical)
        state[key] = pointer
        save_state(run, state, operation=key.replace('_', '-'))
    return pointer


def _directed_cut(run, state, manuscript_file, *, final, plan_file=None):
    version = state.get('directing_version')
    require(version in (1, 2, 3, 4), '此入口用于按剧情组编镜的新批次')
    pointer = state.get('source_plan')
    require(pointer, '首排前须保存 source-plan')
    upstream_sha = fully_read(run, state, 2)
    source = inspect(run_file(run, state['input']['copy']))
    registered = load(run_file(run, pointer['path']))
    require(registered['upstream_sha256'] == upstream_sha and registered['input_sha256'] == source['sha256'],
            '原稿或英文稿与组计划不符')
    plan = load(plan_file) if plan_file is not None else registered['plan']
    manuscript = load(manuscript_file)
    allowed = {'groups', 'changes'} if final else {'groups'}
    if version == 4:
        allowed.add('voice_exceptions')
    require(isinstance(manuscript, dict) and not manuscript.keys() - allowed,
            '请使用按组写成的成员镜手稿')
    verifier = run_path(str(PACKAGE/'scripts/verify_delivery.py'))
    compiler = run_path(str(PACKAGE/'scripts/directed_cut.py'))
    originals = load(run_file(run, 'work/voices-stage1.json'))
    if version in (3, 4):
        facts = registered_facts(run, state, source['sha256'], upstream_sha)
        require(registered.get('source_facts_sha256') == state['source_facts']['sha256'], '组计划使用了另一版原稿事实')
        plan = verifier['plan_with_facts'](plan, facts, final=final)
    verifier['directing_plan'](plan, source['records'], version, originals)
    if final:
        require(state.get('first_read'), '进入二排前请先封存完整首排的 first-read')
        first = load(run_file(run, state['first_cut']['path']))
        # Original scene and point citations remain available for the downstream review.
        current_scenes = {s['id']:s for s in plan['scenes']}
        for previous in first['plan']['scenes']:
            new = current_scenes.get(previous['id'], {})
            require(new.get('source') == previous['source'] and new.get('last_source') == previous.get('last_source'),
                    '二排须保留原场；漏场可另行补记')
            points = {p['id']:p for p in new['points']}
            require(all(points.get(p['id']) == p for p in previous['points']), '二排须保留首排已登记的原文事项')
        compiler['change_history'](first['plan'], plan, manuscript.get('changes', []), first['manuscript'], manuscript)
    voices = load(run_file(run, 'work/voices.json'))
    require(all(v.get('origin') in ('original', 'added') for v in voices), '每条话音须标原稿或新增')
    require([v for v in voices if v.get('origin') == 'original'] == originals,
            '组内手稿须沿用已提交的原英语及话音顺序')
    compiled = compiler['compile_cut'](plan, manuscript, voices, version)
    stats = check_timeline(compiled['timeline'], voices)
    snapshot = {key:compiled[key] for key in ('projection', 'timeline', 'scenes')}
    snapshot.update(input_sha256=source['sha256'], upstream_sha256=upstream_sha, source_plan_sha256=pointer['sha256'],
                    plan=plan, manuscript=manuscript, voices=voices)
    if version in (2, 3, 4):
        snapshot['directing_version'] = version
    if version in (3, 4):
        snapshot['source_facts_sha256'] = state['source_facts']['sha256']
    if version == 4:
        snapshot.update(actions=compiled['actions'], warnings=compiled['warnings'])
        if state.get('review_version') == 2:
            snapshot['review_version'] = 2
            verifier['VIEW']['review_actions'](snapshot)
        snapshot['review_flags'] = verifier['review_flags'](snapshot, source['records'])
    if final:
        snapshot.update(first_cut_sha256=state['first_cut']['sha256'], first_read_sha256=state['first_read']['sha256'])
        saved = _freeze_directing(run, state, 'final_cut', 'final-cuts', snapshot)
        # Regenerate derived work copies on retry after a partial write.
        for name, key in [('director-groups', 'director'), ('shot-order', 'order'), ('timeline-stage2', 'timeline')]:
            path = run_file(run, f'work/{name}.json')
            if not path.exists() or load(path) != compiled[key]:
                atomic_json(path, compiled[key])
    else:
        saved = _freeze_directing(run, state, 'first_cut', 'first-cuts', snapshot)
    repeated = verifier['repeated_shot_fields'](compiled['timeline'])
    result = {'snapshot': saved['path'], 'sha256': saved['sha256'], 'scenes': len(compiled['scenes']),
            'groups': len(compiled['director']['groups']), 'shots': stats['shots'], 'segments': stats['segments'],
            'reread_boundaries': verifier['singleton_scenes'](snapshot),
            'three_repeated_fields': {'count': len(repeated), 'first_locations': repeated[:8]},
            'voices_to_rehearse': verifier['voice_rehearsal'](compiled['timeline'], voices)}
    if version in (2, 3, 4):
        result['reread_group_endpoints'] = verifier['VIEW']['reread_groups'](plan)
    if version in (3, 4):
        result['episode_readback'] = verifier['VIEW']['episode_readback'](compiled['timeline'], voices)
    if version == 4:
        if 'review_version' in snapshot:
            result['review_version'] = snapshot['review_version']
        result.update(actions=len(snapshot['actions']), timing_warnings=snapshot['warnings'],
                      review_count=len(snapshot['review_flags']), review_locations=list(snapshot['review_flags'])[:12],
                      protected_boundaries=len(compiled['order']['packing']['forbidden']))
    return result


@_locked
def first_view(run, output=None):
    state = current(run)
    require(state.get('directing_version') in (1, 2, 3, 4) and state.get('first_cut'), '请先封存当前全剧首排')
    pointer = state['first_cut']
    cut = load(run_file(run, pointer['path']))
    view = run_path(str(PACKAGE/'scripts/verify_delivery.py'))['first_view'](cut)
    if output is None:
        return view
    path = Path(output)
    if path.exists():
        require(path.read_bytes() == view.encode('utf-8'), '读者稿位置已有不同内容')
    else:
        write_new(path, view)
    return {'path':str(path), 'first_cut_sha256':pointer['sha256']}


@_locked
def first_read(run, review_file, part=None):
    state = current(run)
    require(state.get('directing_version') in (1, 2, 3, 4) and state.get('first_cut'), '请先封存当前全剧首排')
    pointer = state['first_cut']
    cut = load(run_file(run, pointer['path']))
    review = load(review_file)
    raw = inspect(run_file(run, state['input']['copy']))['records']
    verifier = run_path(str(PACKAGE/'scripts/verify_delivery.py'))
    if part is not None:
        require(state.get('directing_version') in (2, 3, 4) and part in ('source', 'screen'), '分读只适用于 v0.3.3 起的新批次')
        if part == 'source':
            verifier['VIEW']['source_notes'](review, raw, verifier['source_inventory'])
        else:
            verifier['VIEW']['screen_notes'](review, cut)
        payload = dict(notes=review, input_sha256=cut['input_sha256'], upstream_sha256=cut['upstream_sha256'],
                       first_cut_sha256=pointer['sha256'])
        saved = _freeze_directing(run, state, part + '_read', part + '-reads', payload)
        return {'snapshot':saved['path'], 'sha256':saved['sha256'], 'scenes':len(review['scenes'])}
    require(review.get('first_cut_sha256') == pointer['sha256'], '读评对应的首排版本不符')
    if state.get('directing_version') in (2, 3, 4):
        require(state.get('source_read') and state.get('screen_read'), '先分别封存原稿观察与首排观感')
        require(set(review) == {'mode', 'first_cut_sha256', 'source_read_sha256', 'screen_read_sha256', 'findings'}
                and review['mode'] in ('self_read', 'independent'), '请按新契约提交逐问题对读并标明实际读法')
        for key in ('source_read', 'screen_read'):
            require(review[key + '_sha256'] == state[key]['sha256'], '独立观察的版本不符 ' + key)
        source_notes = load(run_file(run, state['source_read']['path']))['notes']
        review['finding_basis'] = verifier['VIEW']['findings'](review, source_notes, cut, raw, verifier['_source_basis'])
        checks = {'mode':review['mode'], 'scenes':len(cut['scenes']), 'findings':len(review['findings']),
                  'to_revise':[r['id'] for r in review['findings'] if r['status'] != 'clear']}
    else:
        checks = verifier['first_readback'](cut, review, raw)
    saved = _freeze_directing(run, state, 'first_read', 'first-reads', review)
    return {'snapshot':saved['path'], **checks}


@_locked
def final_cut(run, manuscript_file, plan_file=None):
    return _directed_cut(run, current(run), manuscript_file, final=True, plan_file=plan_file)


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
        directed = state.get('directing_version') in (1, 2, 3, 4)
        if directed:
            require(state.get('first_read') and state.get('final_cut'), '须先保存首排读评和二排组内定稿 final-cut')
            final = load(run_file(run, state['final_cut']['path']))
            require(final.get('directing_version', 1) == state['directing_version'], '定稿与建批导演契约不符')
            if state.get('directing_version') in (3, 4):
                facts = state['source_facts']
                require(final.get('source_facts_sha256') == facts['sha256'], '定稿与原稿事实并非同一版')
                artifacts[facts['path']] = facts['sha256']
            require(final['voices'] == voices and final['first_read_sha256'] == state['first_read']['sha256']
                    and final['first_cut_sha256'] == state['first_cut']['sha256'], '定稿的首排、读评或声轨版本不符')
        timeline_path=Path(run)/f'work/timeline-stage{stage}.json'
        timeline=load(timeline_path); result.update(check_timeline(timeline,voices))
        if directed:
            groups = run_file(run, 'work/director-groups.json')
            verify = run_path(str(PACKAGE/'scripts/verify_shot_groups.py'))['verify']
            result['directed_groups'] = verify(load(groups), timeline, final)
            artifacts['work/director-groups.json'] = sha(groups)
            for key in ('first_read', 'final_cut'):
                saved = state[key]
                artifacts[saved['path']] = saved['sha256']
            if state['directing_version'] in (2, 3, 4):
                for key in ('source_read', 'screen_read'):
                    saved = state[key]
                    artifacts[saved['path']] = saved['sha256']
        if state.get('whole_shot_packing') == 1:
            order_path = Path(run)/'work/shot-order.json'
            require(order_path.is_file(), '缺少定稿镜序及镜长 work/shot-order.json')
            packer = run_path(str(Path(__file__).with_name('pack_shots.py')))
            result['whole_shot_packing'] = packer['verify_timeline'](timeline, load(order_path))
            artifacts['work/shot-order.json'] = sha(order_path)
        cursor=0; body=plain(txt)
        if state.get('printed_layout') == 1:
            verifier = run_path(str(Path(__file__).with_name('verify_delivery.py')))
            shot_lines = {} if state.get('director_pass') == 1 else None
            cut_phrasings = review.get('cut_phrasings', []) if directed else None
            result['printed_delivery'] = verifier['check_printed'](body, timeline, stage, shot_lines, cut_phrasings=cut_phrasings)
            source_positions = set()
            if stage == 2:
                input_records = inspect(run_file(run, state['input']['copy']))['records']
                source_positions = {record['location'] for record in input_records if record['text'].strip()}
            result['readback_coverage'] = verifier['check_readback'](review, timeline, stage, source_positions)
            if state.get('reference_pass') == 1:
                result['reference_uses'] = check_reference_uses(stage, review, shot_lines)
                if stage == 2:
                    result['repeated_field_review'] = verifier['check_repeated_shot_review'](timeline, review, shot_lines)
            if shot_lines is not None:
                first = state.get('first_cut')
                require(first, '缺少真实首排，请先保存 first-cut 并完成逐场二排')
                snapshot = load(run_file(run, first['path']))
                effective_scenes = snapshot['scenes']
                if state.get('source_plan_version') == 1:
                    pointer = state.get('source_plan')
                    require(pointer and snapshot.get('source_plan_sha256') == pointer['sha256'],
                            '首排与原稿登记不相符')
                    if stage == 2:
                        plan = load(run_file(run, pointer['path']))['plan']
                        proofs = verifier['storyboard_points'](plan, input_records, review, timeline, shot_lines, directed=directed)
                        if directed:
                            readback = load(run_file(run, state['first_read']['path']))
                            source_scenes = {s['id']:s for s in [*plan['scenes'], *review.get('added_scenes', [])]}
                            reviewed = {s:{p['id']:p for p in r['points']} for s, r in source_scenes.items()}
                            for row in review['scene_reviews']:
                                reviewed[row['scene_id']].update((p['id'], p) for p in row.get('added_points', []))
                            require(set(reviewed) == {s['id'] for s in final['plan']['scenes']}, '补记场次须与二排手稿对应')
                            for scene in final['plan']['scenes']:
                                sid = scene['id']
                                require(all(source_scenes[sid].get(k) == scene.get(k) for k in ('source', 'last_source'))
                                        and reviewed[sid] == {p['id']:p for p in scene['points']},
                                        '补记的原文位置和变化须与二排手稿对应：' + sid)
                            result['directed_evidence'] = verifier['directed_delivery'](final, readback, review, shot_lines, proofs, input_records)
                        effective_scenes = [*effective_scenes, *review.get('added_scenes', [])]
                        result['source_points'] = {'filmed_points': len(proofs),
                                                   'printed_occurrences': sum(map(len, proofs.values()))}
                        artifacts[pointer['path']] = pointer['sha256']
                    else:
                        previous = state['stages']['2']
                        archived = previous['review_file']
                        require(archived in previous['artifacts'], '二排审读快照未归档')
                        board = load(run_file(run, 'work/timeline-stage2.json'))
                        require(timeline == board, 'Stage3 changed locked stage2 production data')
                        board_lines = {}
                        verifier['check_printed'](plain(upstream(run, state, 3)), board, 2, board_lines)
                        plan = load(run_file(run, pointer['path']))['plan']
                        raw = inspect(run_file(run, state['input']['copy']))['records']
                        board_review = load(run_file(run, archived))
                        proofs = verifier['storyboard_points'](plan, raw, board_review, board, board_lines, directed=directed)
                        distinct = set()
                        if directed:
                            points = [p for s in [*plan['scenes'], *board_review.get('added_scenes', [])] for p in s['points']]
                            points.extend(p for r in board_review['scene_reviews'] for p in r.get('added_points', []))
                            merged = {p['point_id']:p['into'] for r in board_review['scene_reviews']
                                      for p in r.get('points', []) if p.get('status') == 'merged'}
                            distinct = {merged.get(p['id'], p['id']) for p in points if p.get('view') == 'same_shot'}
                        result['source_points'] = verifier['prompt_points'](proofs, review, shot_lines, distinct_points=distinct)
                        if state.get('directing_version') in (2, 3, 4):
                            result['watch_occurrences'] = len(verifier['VIEW']['printed'](final, review, shot_lines))
                    if state.get('cue_review') == 1:
                        cue_cut = final if state.get('review_version') == 2 else None
                        previous_cues = None
                        if stage == 3:
                            previous_cues = verifier['cue_checks'](board, board_lines, board_review, cut=cue_cut)
                        cues = verifier['cue_checks'](timeline, shot_lines, review, previous_cues, cut=cue_cut)
                        result['timing_cues'] = len(cues)
                    if state.get('directing_version') == 4:
                        result['production_review'] = verifier['production_review'](
                            final, input_records if stage == 2 else (), body, stage, review, run=Path(run))
                result['director_evidence'] = verifier['check_director_evidence'](
                    review, timeline, stage, effective_scenes, shot_lines)
                if stage == 2:
                    artifacts[first['path']] = first['sha256']
                    result['voices_to_rehearse'] = verifier['voice_rehearsal'](timeline, voices)
                    anchors = verifier['source_anchors'](input_records)
                    if anchors:
                        mapping = Path(run)/'work/source-checks.json'
                        require(mapping.is_file(), '原稿含明确编号画面或拍法，缺少 work/source-checks.json')
                        result['source_anchors'] = verifier['check_source_anchors'](
                            anchors, load(mapping), shot_lines)
                        artifacts['work/source-checks.json'] = sha(mapping)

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
    if stage == 2 and state.get('source_plan_version') == 1:
        state['stages']['2']['review_file'] = review_copy.relative_to(run).as_posix()
    state['stage']=min(stage+1,3); save_state(run,state,operation='commit'); return state['stages'][str(stage)]
@_locked
def revise(run,stage,reason,from_facts=False):
    # No recursive deletion, all previous files retained in a local version.
    run = Path(run).resolve()
    state=_recover_state(run); require(reason.strip(),'Revision reason required')
    require(stage in (1,2,3),'Bad revision stage')
    require(not from_facts or (stage == 2 and state.get('directing_version') in (3, 4)),
            '--from-facts 仅适用于新版批次从阶段二重读原稿')
    if state.recovered and state.recovered['operation']=='revise':
        previous=state.recovered['archive']
        if previous['stage']==stage and previous['reason']==reason and previous.get('from_facts', False)==from_facts: return state
    bound=resources()
    old={m['role']:m['sha256'] for m in state['resources']}
    affected=[(1 if m['role']=='stage1_instruction' else 2 if m['role'].startswith('stage2') else 3)
              for m in bound if old.get(m['role'])!=m['sha256']]
    require(not affected or stage<=min(affected),'Revision must begin at the earliest changed material stage')
    dest=run/'work/versions'/uuid.uuid4().hex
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
    restart_directing = from_facts or stage == 1 or any(item <= 2 for item in affected)
    fields = ['final_cut'] if stage <= 2 else []
    if restart_directing:
        fields.extend(('source_facts', 'first_cut', 'source_plan', 'source_read', 'screen_read', 'first_read'))
        for previous in state.pop('source_plan_history', []):
            archive_file(previous['path'], previous['sha256'])
    for field in fields:
        if previous := state.pop(field, None):
            archive_file(previous['path'], previous['sha256'])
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
               archive={'directory':dest.relative_to(Path(run).resolve()).as_posix(),'stage':stage,'reason':reason,
                        **({'from_facts':True} if from_facts else {})})
    return state

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('resources')
    c=sub.add_parser('study-references'); c.add_argument('--stage',type=int,choices=(2,3),required=True); c.add_argument('--out')
    c=sub.add_parser('inspect'); c.add_argument('source'); c.add_argument('--out')
    c=sub.add_parser('source-anchors'); c.add_argument('source'); c.add_argument('--out')
    c=sub.add_parser('init'); c.add_argument('source'); c.add_argument('run')
    c=sub.add_parser('read'); c.add_argument('run'); c.add_argument('--stage',type=int,required=True); c.add_argument('--start',type=int,default=1); c.add_argument('--count',type=int,default=150)
    c=sub.add_parser('ack-read'); c.add_argument('run'); c.add_argument('--stage',type=int,required=True); c.add_argument('--start',type=int,required=True); c.add_argument('--end',type=int,required=True); c.add_argument('--sha',required=True); c.add_argument('--note',required=True)
    c=sub.add_parser('patch'); c.add_argument('source'); c.add_argument('changes'); c.add_argument('output')
    c=sub.add_parser('extract'); c.add_argument('source'); c.add_argument('output')
    c=sub.add_parser('export'); c.add_argument('body'); c.add_argument('docx'); c.add_argument('txt')
    c=sub.add_parser('checkpoint'); c.add_argument('run'); c.add_argument('--stage',type=int,required=True); c.add_argument('progress')
    c=sub.add_parser('first-cut'); c.add_argument('run'); c.add_argument('manuscript'); c.add_argument('scenes', nargs='?', help='旧批次的原场清单')
    c=sub.add_parser('source-plan'); c.add_argument('run'); c.add_argument('draft'); c.add_argument('--changes')
    c=sub.add_parser('source-facts'); c.add_argument('run'); c.add_argument('facts')
    c=sub.add_parser('first-view'); c.add_argument('run'); c.add_argument('--out')
    c=sub.add_parser('first-read'); c.add_argument('run'); c.add_argument('review'); c.add_argument('--part', choices=('source','screen'))
    c=sub.add_parser('final-cut'); c.add_argument('run'); c.add_argument('manuscript'); c.add_argument('--plan')
    c=sub.add_parser('commit'); c.add_argument('run'); c.add_argument('--stage',type=int,required=True); c.add_argument('review')
    c=sub.add_parser('status'); c.add_argument('run')
    c=sub.add_parser('revise'); c.add_argument('run'); c.add_argument('--stage',type=int,choices=[1,2,3],required=True); c.add_argument('--reason',required=True)
    c.add_argument('--from-facts', action='store_true', help='归档现有分镜记录，从原稿事实重排阶段二')
    c=sub.add_parser('check-timeline'); c.add_argument('timeline'); c.add_argument('voices'); c.add_argument('--against')
    a=p.parse_args(argv)
    if a.command=='resources': result=resources()
    elif a.command=='study-references':
        result=study_references(a.stage)
        if a.out:
            new_json(a.out,result)
            result={'path':a.out,'documents':len(result),'ordered_records':sum(p['ordered_records'] for p in result)}
    elif a.command=='inspect':
        result=inspect(a.source)
        if a.out: new_json(a.out,result); result={k:v for k,v in result.items() if k!='records'}
    elif a.command=='source-anchors':
        verifier = run_path(str(Path(__file__).with_name('verify_delivery.py')))
        result = verifier['source_anchors'](inspect(a.source)['records'])
        if a.out:
            new_json(a.out, result)
            result = {'path': a.out, 'count': len(result)}
    elif a.command=='init': result=initialize(a.source,a.run)
    elif a.command=='read': result=read_chunk(a.run,a.stage,a.start,a.count)
    elif a.command=='ack-read': result=acknowledge(a.run,a.stage,a.start,a.end,a.sha,a.note)
    elif a.command=='patch': result=patch(a.source,load(a.changes),a.output)
    elif a.command=='extract': write_new(a.output,plain(a.source)); result={'output':a.output,'sha256':sha(a.output)}
    elif a.command=='export': result=export(a.body,a.docx,a.txt)
    elif a.command=='checkpoint': result=checkpoint(a.run,a.stage,a.progress)
    elif a.command=='first-cut': result=first_cut(a.run,a.manuscript,a.scenes)
    elif a.command=='source-plan': result=source_plan(a.run,a.draft,a.changes)
    elif a.command=='source-facts': result=source_facts(a.run,a.facts)
    elif a.command=='first-view': result=first_view(a.run,a.out)
    elif a.command=='first-read': result=first_read(a.run,a.review,a.part)
    elif a.command=='final-cut': result=final_cut(a.run,a.manuscript,a.plan)
    elif a.command=='commit': result=commit(a.run,a.stage,a.review)
    elif a.command=='status': result=current(a.run)
    elif a.command=='revise': result=revise(a.run,a.stage,a.reason,a.from_facts)
    elif a.command=='check-timeline':
        t=load(a.timeline); result=check_timeline(t,load(a.voices))
        if a.against: require(t==load(a.against),'Production information differs'); result['locked_data_equal']=True
    if isinstance(result, str): print(result, end='')
    else: print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try: main()
    except (ValueError,OSError,KeyError,zipfile.BadZipFile,ET.XMLSyntaxError) as error:
        print(f'ERROR: {error}',file=sys.stderr); sys.exit(2)
