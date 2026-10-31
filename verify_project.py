"""Portable project verification; never requires the original computer's paths."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
AUDIT=ROOT/'audit/20261031_build'
PACKAGE=ROOT/'skills/short-drama-script-to-video'

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def require(value,message):
    if not value: raise ValueError(message)
def load(path): return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def verify(*,run_tests=True,original_machine=False):
    spec=importlib.util.spec_from_file_location('shju_io',PACKAGE/'scripts/workflow_io.py')
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    bound=helper.resources()
    frontmatter=(PACKAGE/'SKILL.md').read_text(encoding='utf-8').split('---',2)
    require(len(frontmatter)==3 and 'name: short-drama-script-to-video' in frontmatter[1]
            and 'description:' in frontmatter[1],'Invalid skill entrypoint')
    require('$short-drama-script-to-video' in (PACKAGE/'agents/openai.yaml').read_text(encoding='utf-8'), 'UI prompt missing skill invocation')
    manifest=load(ROOT/'release-manifest.json')
    expected={e['path']:e['sha256'] for e in manifest['files']}
    actual={p.relative_to(PACKAGE).as_posix():sha(p) for p in PACKAGE.rglob('*')
            if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}
    require(actual==expected,'Skill package differs from release-manifest.json')
    for path in PACKAGE.rglob('*.md'):
        text=path.read_text(encoding='utf-8')
        require(not re.search(r'\[TODO:|MockLLM',text),'Unfinished skill scaffold')
        for relative in re.findall(r'\]\(([^)]+)\)',text):
            require((path.parent/relative).resolve().is_file(),'Missing skill reference '+relative)
    originals=load(AUDIT/'source-manifest.json')
    for entry in originals:
        require(sha(AUDIT/'originals'/entry['name'])==entry['sha256'],'Archived original changed: '+entry['name'])
        if original_machine:
            require(sha(Path(entry['source']))==entry['sha256'],'Original-machine source changed: '+entry['name'])
    if original_machine:
        old=load(AUDIT/'old-skills-before.json')
        for name,before in old.items():
            path=Path.home()/'.codex/skills'/name
            after={str(f.relative_to(path)):sha(f) for f in sorted(path.rglob('*')) if f.is_file()} if path.exists() else None
            require(before==after,'Old skill changed: '+name)
    sample=ROOT/'examples/test-run';state=helper.current(sample)
    require(set(state['stages'])=={'1','2','3'},'Expected completed three-stage sample')
    for stage in (1,2,3):
        require(state['stages'][str(stage)]['status']=='complete','Sample stage incomplete')
        doc=sample/'deliverables'/(helper.NAMES[stage]+'.docx')
        require(helper.plain(doc)==helper.plain(doc.with_suffix('.txt')),'Sample DOCX/TXT differs')
    voices=load(sample/'work/voices.json')
    timeline2=load(sample/'work/timeline-stage2.json'); timeline3=load(sample/'work/timeline-stage3.json')
    require(timeline2==timeline3,'Sample stage3 changed production data')
    timeline_check=helper.check_timeline(timeline2,voices)
    # Validate copied work-in-progress runs without continuing their generation.
    transferred=[]
    for state_file in sorted((ROOT/'outputs').glob('*/work/state.json')):
        run=state_file.parents[1]; copied=helper.current(run)
        transferred.append({'run':run.relative_to(ROOT).as_posix(),'stage':copied['stage'],
                            'completed_stages':list(copied['stages']),'state_readable':True})
    result={'python':sys.version.split()[0],'skill_files':len(actual),'seven_resources_readable':len(bound)==7,
            'release_hashes_equal':True,'archived_original_count':len(originals),'archived_originals_equal':True,
            'original_machine_checks':original_machine,'sample_stages_complete':[1,2,3],
            'sample_docx_txt_equal':True,'sample_timeline':timeline_check,'transferred_runs':transferred}
    if run_tests:
        env={**os.environ,'PYTHONUTF8':'1','PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1'}
        p=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],cwd=ROOT,
                         capture_output=True,text=True,encoding='utf-8',env=env)
        local=ROOT/'_local';local.mkdir(exist_ok=True)
        (local/'tests.log').write_text(p.stdout+p.stderr,encoding='utf-8')
        require(p.returncode==0,'Behavior tests failed; see _local/tests.log')
        result['behavior_tests']='passed'
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skip-tests',action='store_true')
    parser.add_argument('--original-machine',action='store_true',help='Also check original desktop paths and old skills; only meaningful on the build machine')
    parser.add_argument('--report',type=Path,default=ROOT/'_local/verification.json')
    args=parser.parse_args()
    result=verify(run_tests=not args.skip_tests,original_machine=args.original_machine)
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try: main()
    except (ValueError,OSError,ImportError,KeyError) as error:
        print('ERROR: '+str(error),file=sys.stderr);sys.exit(2)
