"""Device migration and installation behavior, isolated from the real global skill."""
from pathlib import Path
import importlib.util
import json
import os
import shutil
import unittest
from unittest.mock import patch
import uuid

ROOT=Path(__file__).resolve().parents[1]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result
setup=module('setup_project',ROOT/'setup_project.py')
io=module('portable_io',ROOT/'skills/short-drama-script-to-video/scripts/workflow_io.py')

class Portability(unittest.TestCase):
    def setUp(self):
        self.root=ROOT/'_local/portability-tests'/uuid.uuid4().hex
        self.root.mkdir(parents=True)

    def test_installer_uses_current_codex_home(self):
        with patch.dict(os.environ,{'CODEX_HOME':str(self.root/'new-home')},clear=False):
            self.assertEqual(setup.default_skills_dir(),self.root/'new-home/skills')
        with patch.dict(os.environ,{},clear=False):
            os.environ.pop('CODEX_HOME',None)
            self.assertEqual(setup.default_skills_dir(),Path.home()/'.codex/skills')

    def test_install_verify_backup_update_and_preserve_unknown_files(self):
        target=self.root/'skills'; records=self.root/'records'
        first=setup.install(target,audit_dir=records)
        installed=Path(first['target'])
        self.assertTrue(first['all_hashes_equal'])
        for item in first['files']:
            self.assertEqual(setup.sha(installed/item['path']),item['sha256'])
        unknown=installed/'user-notes.txt';unknown.write_text('Keep user notes.',encoding='utf-8')
        entry=installed/'SKILL.md';entry.write_text('Local user change.',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'Existing skill differs'):
            setup.install(target,audit_dir=records)
        result=setup.install(target,update=True,audit_dir=records)
        self.assertEqual((Path(result['backup'])/'SKILL.md').read_text(encoding='utf-8'),'Local user change.')
        self.assertEqual(unknown.read_text(encoding='utf-8'),'Keep user notes.')
        self.assertEqual(setup.sha(entry),setup.sha(setup.PACKAGE/'SKILL.md'))

    def test_legacy_windows_paths_and_escape_rejection(self):
        self.assertEqual(io.run_file(self.root,r'work\voices.json'),self.root/'work/voices.json')
        self.assertEqual(io.run_file(self.root,'work/voices.json'),self.root/'work/voices.json')
        for bad in (r'C:\old\file.json',r'..\outside.json','/tmp/outside.json'):
            with self.assertRaises(ValueError): io.run_file(self.root,bad)

    def test_completed_sample_recovers_after_directory_move(self):
        dest=self.root/'different device (副本)'/'saved-run'
        shutil.copytree(ROOT/'examples/test-run',dest,ignore=shutil.ignore_patterns('__pycache__','drama-scope-*'))
        # Keep the historical source path unavailable: recovery must use input/copy.
        state=io.current(dest)
        self.assertEqual(set(state['stages']),{'1','2','3'})
        self.assertTrue(all(item['status']=='complete' for item in state['stages'].values()))
        chunk=io.read_chunk(dest,3,1,5)
        self.assertEqual(chunk['records'][0]['text'],'魔法学院走廊交谈完整分镜剧本')
        self.assertEqual(chunk['source_sha256'],io.sha(dest/'deliverables/02_完整分镜剧本.txt'))

if __name__=='__main__': unittest.main()
