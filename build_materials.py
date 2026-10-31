"""One-time read-only source inventory and package preparation."""
from pathlib import Path
import hashlib, json, shutil, zipfile
from lxml import etree as E

ROOT = Path(__file__).parent
SOURCE = Path(r'C:\Users\Administrator\Desktop\新建文件夹 (11)')
AUDIT = ROOT / 'audit' / '20261031_build'
PKG = ROOT / 'skills' / 'short-drama-script-to-video'
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p, value):
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists(): raise FileExistsError(p)
    p.write_text(value, encoding='utf-8')
def snapshot(p):
    return {str(f.relative_to(p)): sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
if __name__ == '__main__':
    for d in ['references', 'assets', 'scripts', 'agents']: (PKG/d).mkdir(parents=True, exist_ok=True)
    entries=[]
    for f in SOURCE.iterdir():
        if f.suffix.lower() not in ('.txt','.docx'): continue
        dest = AUDIT/'originals'/f.name
        dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists(): raise FileExistsError(dest)
        shutil.copy2(f,dest)
        if f.name != '原始主剧本.docx':
            target=PKG/('assets' if f.suffix=='.docx' else 'references')/f.name
            shutil.copy2(f,target)
        entries.append({'name':f.name,'source':str(f),'sha256':sha(f),'bytes':f.stat().st_size})
        if f.suffix=='.docx':
            lines=[]; parts=[]
            with zipfile.ZipFile(f) as z:
                for name in z.namelist():
                    if name.startswith('word/') and name.endswith('.xml'):
                        tree=E.fromstring(z.read(name)); paras=tree.findall('.//'+W+'p')
                        if name=='word/document.xml': paras=tree.findall('.//'+W+'p')
                        visible=[]
                        for i,p in enumerate(paras):
                            ts=[]
                            for t in p.iter():
                                if t.tag not in (W+'t',W+'tab',W+'br'): continue
                                nearest=next((a for a in t.iterancestors() if a.tag==W+'p'),None)
                                if nearest is not p: continue
                                ts.append(t.text or '' if t.tag==W+'t' else ('\t' if t.tag==W+'tab' else '\n'))
                            text=''.join(ts)
                            if text: visible.append(f'[{name}#p{i:05d}] {text}')
                        if visible: lines+=visible; parts.append({'part':name,'paragraphs':len(paras),'nonempty':len(visible)})
            write(AUDIT/'extracted'/f'{f.stem}.txt','\n'.join(lines)+'\n')
            print(f.name, 'characters',sum(map(len,lines)),'records',len(lines),'parts',parts)
    write(AUDIT/'source-manifest.json',json.dumps(entries,ensure_ascii=False,indent=2))
    old={}
    for name in ['short-drama-voice-translate','short-drama-adapt-localize']:
        p=Path(r'C:\Users\Administrator\.codex\skills')/name
        old[name]=snapshot(p) if p.exists() else None
    write(AUDIT/'old-skills-before.json',json.dumps(old,ensure_ascii=False,indent=2))
    task=Path(r'C:\Users\Administrator\Documents\Codex\2026-09-10\gua\outputs\shju_workflow_implementation_20261031\E_shju_三阶段短剧工作流_完整建设方案与执行指令_v1.0.txt')
    shutil.copy2(task,AUDIT/task.name)
    print('Source manifest',entries)
