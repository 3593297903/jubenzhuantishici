"""Portable, offline-capable skill installer. Does not generate drama content."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT / 'skills' / 'short-drama-script-to-video'
SKILL_NAME = 'short-drama-script-to-video'
VARIANTS = {
    '4-15s': (SKILL_NAME, 'release-manifest.json'),
    '5-30s': (SKILL_NAME+'-5-30s', 'release-manifest-5-30s.json'),
}

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def default_skills_dir():
    codex_home = os.environ.get('CODEX_HOME')
    return (Path(codex_home).expanduser() if codex_home else Path.home()/'.codex')/'skills'

def package_files(package=PACKAGE):
    return [p for p in sorted(package.rglob('*')) if p.is_file()
            and '__pycache__' not in p.parts and p.suffix != '.pyc']

def check_release(variant):
    name, filename = VARIANTS[variant]
    package = ROOT/'skills'/name
    release = json.loads((ROOT/filename).read_text(encoding='utf-8'))
    actual = {p.relative_to(package).as_posix(): (p.stat().st_size, sha(p))
              for p in package_files(package)}
    expected = {f['path']: (f['bytes'], f['sha256']) for f in release['files']}
    if (release.get('schema') != 1 or not re.fullmatch(r'v\d+\.\d+\.\d+', str(release.get('version', '')))
            or release['skill'] != name or 'SKILL.md' not in actual or actual != expected
            or len(expected) != len(release['files'])):
        raise ValueError(f'{name} differs from {filename}')
    return package, release

def _check_environment(variant,package,release):
    if sys.version_info < (3,10): raise ValueError('Python 3.10 or later is required')
    missing=[]
    for module in ('docx','lxml'):
        if importlib.util.find_spec(module) is None: missing.append(module)
    if missing:
        raise ValueError('Missing document dependencies. Run this interpreter with: '
                         'python -m pip install -r requirements.txt (or use the Codex bundled runtime). Missing: '+', '.join(missing))
    spec=importlib.util.spec_from_file_location('shju_io',package/'scripts/workflow_io.py')
    helper=importlib.util.module_from_spec(spec); spec.loader.exec_module(helper)
    resources=helper.resources()
    return {'variant':variant, 'version':release['version'],
            'python':sys.version.split()[0], 'python_executable':sys.executable,
            'python_docx':importlib.metadata.version('python-docx'),
            'lxml':importlib.metadata.version('lxml'), 'resource_count':len(resources),
            'skill_files':len(release['files']),'resources_verified':True}

def check_environment(variant='4-15s'):
    return _check_environment(variant,*check_release(variant))

def install(skills_dir=None, *, update=False, audit_dir=None, variant='4-15s'):
    package,release=check_release(variant)
    environment=_check_environment(variant,package,release)
    parent=(Path(skills_dir) if skills_dir is not None else default_skills_dir()).expanduser().resolve()
    target=parent/package.name
    if target.resolve()==package.resolve(): raise ValueError('Install target is the source package')
    if target.is_symlink(): raise ValueError('Install target is a symlink; inspect it before installation')
    audit_root=(Path(audit_dir) if audit_dir is not None else ROOT/'_local/installations').resolve()
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    audit=audit_root/stamp
    manifest=release['files']
    changed=[]
    for entry in manifest:
        dest=target/entry['path']
        if not dest.resolve().is_relative_to(target.resolve()): raise ValueError('Installed file escapes target directory')
        if dest.exists() and not dest.is_file():
            raise ValueError('Expected a file in the installation: '+entry['path'])
        if target.is_dir() and (not dest.is_file() or sha(dest)!=entry['sha256']):
            changed.append(entry['path'])
    if changed and not update:
        raise ValueError('Existing skill differs; compare the listed files first, then use --update to back up and replace only package files: '+', '.join(changed))
    audit.mkdir(parents=True)
    if changed: shutil.copytree(target,audit/'global-before',symlinks=True)
    target.mkdir(parents=True,exist_ok=True)
    for entry in manifest:
        source=package/entry['path']
        dest=target/entry['path']; dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists() or sha(dest)!=entry['sha256']: shutil.copy2(source,dest)
        if sha(dest)!=entry['sha256']: raise ValueError('Installed hash mismatch: '+entry['path'])
    record={'installed_at':datetime.now(timezone.utc).isoformat(), 'source':str(package),
            'target':str(target),'files':manifest,'replaced_files':changed,'backup':str(audit/'global-before') if changed else None,
            'all_hashes_equal':True,'environment':environment,'app_ui_invocation_verified':False}
    (audit/'installation.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return record

def main():
    p=argparse.ArgumentParser(description=__doc__)
    # A standalone distribution contains one variant. Full checkouts keep the historical default.
    available=[key for key,(name,manifest) in VARIANTS.items()
               if (ROOT/manifest).is_file() and (ROOT/'skills'/name).is_dir()]
    default_variant=available[0] if len(available)==1 else '4-15s'
    p.add_argument('--variant',choices=VARIANTS,default=default_variant,
                   help='Generation segment range (default: %(default)s)')
    p.add_argument('--check',action='store_true',help='Check runtime and all seven resources without installing')
    p.add_argument('--skills-dir',type=Path,help='Skills parent directory; defaults to CODEX_HOME/skills or ~/.codex/skills')
    p.add_argument('--audit-dir',type=Path,help='Installation record directory; defaults to project _local/installations')
    p.add_argument('--update',action='store_true',help='Back up existing skill and replace only differing package files')
    a=p.parse_args()
    result=check_environment(a.variant) if a.check else install(a.skills_dir,update=a.update,audit_dir=a.audit_dir,variant=a.variant)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try: main()
    except (ValueError,OSError,ImportError) as error:
        print('ERROR: '+str(error),file=sys.stderr); sys.exit(2)
