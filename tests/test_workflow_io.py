"""Independent file-behavior checks; fixtures are isolated from all source material."""
from copy import deepcopy
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch as mock_patch
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('workflow_io', ROOT/'skills/short-drama-script-to-video/scripts/workflow_io.py')
io = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(io)
BASE = Path(os.environ.get('SHJU_TEST_OUTPUT_DIR', str(ROOT/'_local/test-runs')))


def jwrite(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def location(data, exact):
    return next(r['location'] for r in data['records'] if r['text'] == exact)


class FileBehavior(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from docx import Document
        from docx.shared import Pt
        cls.batch = BASE/('run-'+uuid.uuid4().hex[:12])
        cls.batch.mkdir(parents=True)
        cls.source = cls.batch/'中文 空格 (原稿).docx'
        d = Document()
        d.add_paragraph('微型测试稿 仅用于文件处理验证', style='Title')
        p = d.add_paragraph()
        p.add_run('莉娅（低声）： “').bold = True
        p.add_run('你能').italic = True
        p.add_run('看见').font.size = Pt(12)
        p.add_run('我吗？').underline = True
        p.add_run('” 她仍抱着书，没有移动。')
        d.add_paragraph('克莱尔：“Yes, I can.” 她没有提前回答下一问题。')
        d.add_paragraph('她看向窗外，轻声说：“请等一下。”随后停步。')
        table = d.add_table(rows=2, cols=2)
        table.cell(0, 0).text = '声音类别'
        table.cell(0, 1).text = '内容'
        table.cell(1, 0).text = '莉娅 内心独白'
        p = table.cell(1, 1).paragraphs[0]
        p.add_run('也许').bold = True
        p.add_run('我还有机会。').italic = True
        d.add_paragraph('第一人称写作备注：我想将下一场留在走廊。')
        d.add_paragraph('非话音文字：黑板写着“请勿奔跑”。')
        d.add_paragraph('制表与换行保护：A\tB\nC')
        d.sections[0].header.paragraphs[0].text = '微型测试专用页眉 保持不变'
        d.save(cls.source)
        cls.original_hash = io.sha(cls.source)
        cls.map = io.inspect(cls.source)

    def setUp(self):
        self.folder = self.batch/self._testMethodName
        self.folder.mkdir()

    def patch_set(self):
        pairs = [
            ('莉娅（低声）： “你能看见我吗？” 她仍抱着书，没有移动。', '你能看见我吗？', 'Can you see me?'),
            ('她看向窗外，轻声说：“请等一下。”随后停步。', '请等一下。', 'Please wait a moment.'),
            ('也许我还有机会。', '也许我还有机会。', 'Maybe I still have a chance.'),
        ]
        changes = []
        for i, (paragraph, before, after) in enumerate(pairs, 1):
            start = paragraph.index(before)
            changes.append({'id':f'V{i:03d}', 'location':location(self.map, paragraph),
                            'start':start, 'end':start+len(before), 'before':before, 'after':after})
        return {'source_sha256':self.original_hash, 'replacements':changes}

    def test_docx_multirun_table_and_scope(self):
        from docx import Document
        out = self.folder/'英文 结果 (副本).docx'
        result = io.patch(self.source, self.patch_set(), out)
        self.assertTrue(result['protected_text_preserved'])
        data = io.inspect(out)
        expected = {r['location']:r['text'] for r in self.map['records']}
        for c in self.patch_set()['replacements']:
            old = expected[c['location']]
            expected[c['location']] = old[:c['start']]+c['after']+old[c['end']:]
        self.assertEqual({r['location']:r['text'] for r in data['records']}, expected)
        doc = Document(out)
        self.assertEqual(doc.tables[0].cell(1,1).text, 'Maybe I still have a chance.')
        self.assertIn('Can you see me?', doc.paragraphs[1].text)
        self.assertEqual(doc.paragraphs[2].text, '克莱尔：“Yes, I can.” 她没有提前回答下一问题。')
        self.assertTrue(doc.paragraphs[1].runs[0].bold)
        self.assertTrue(doc.paragraphs[1].runs[1].italic)
        self.assertTrue(doc.paragraphs[1].runs[3].underline)
        self.assertEqual(io.sha(self.source), self.original_hash)
        with zipfile.ZipFile(self.source) as z1, zipfile.ZipFile(out) as z2:
            self.assertEqual(z1.namelist(),z2.namelist())
            for name in z1.namelist():
                if name != 'word/document.xml':
                    self.assertEqual(z1.read(name),z2.read(name),name)

    def test_source_hash_rejected_before_write(self):
        changes=self.patch_set(); changes['source_sha256']='0'*64
        target=self.folder/'should-not-exist.docx'
        with self.assertRaisesRegex(ValueError,'Source hash mismatch'):
            io.patch(self.source, changes, target)
        self.assertFalse(target.exists())
        self.assertEqual(io.sha(self.source), self.original_hash)

    def test_overwrite_source_and_existing_output_rejected(self):
        with self.assertRaisesRegex(ValueError,'Never overwrite source'):
            io.patch(self.source,self.patch_set(),self.source)
        target=self.folder/'existing.docx'; target.write_bytes(b'Keep prior work')
        with self.assertRaisesRegex(ValueError,'Output exists'):
            io.patch(self.source,self.patch_set(),target)
        self.assertEqual(target.read_bytes(),b'Keep prior work')

    def test_overlapping_and_wrong_selection_rejected(self):
        changes=self.patch_set(); changes['replacements'].append(deepcopy(changes['replacements'][0]))
        with self.assertRaisesRegex(ValueError,'Overlapping'):
            io.patch(self.source,changes,self.folder/'overlap.docx')
        changes=self.patch_set(); changes['replacements'][0]['before']='不存在的选区'
        with self.assertRaisesRegex(ValueError,'Selected text mismatch'):
            io.patch(self.source,changes,self.folder/'wrong.docx')

    def test_tab_break_range_is_rejected(self):
        s='制表与换行保护：A\tB\nC'
        changes={'source_sha256':self.original_hash,'replacements':[{'id':'T','location':location(self.map,s),
                  'start':s.index('A'),'end':len(s),'before':'A\tB\nC','after':'replacement'}]}
        with self.assertRaisesRegex(ValueError,'tab/break'):
            io.patch(self.source,changes,self.folder/'tab.docx')

    def test_export_plain_text_equivalence(self):
        body='完整分镜 测试\n\n第一段 English dialogue.\n 中文动作及状态  \n最后一句。\n'
        src=self.folder/'已完成正文.txt'; src.write_text(body,encoding='utf-8',newline='')
        doc=self.folder/'排版 成品.docx'; txt=self.folder/'完整 UTF8.txt'
        result=io.export(src,doc,txt)
        self.assertTrue(result['body_equal'])
        self.assertEqual(io.plain(doc),body)
        self.assertEqual(txt.read_text(encoding='utf-8'),body)
        with self.assertRaisesRegex(ValueError,'Export exists'):
            io.export(src,doc,txt)

    def create_txt_run(self):
        src=self.folder/'原稿 (中文).txt'; src.write_text('甲：“等我。”\n动作：抱书。\n乙：“Okay.”',encoding='utf-8')
        run=self.folder/'批次 1'; io.initialize(src,run)
        return src,run

    def test_checkpoint_recovery_and_immutable_history(self):
        src,run=self.create_txt_run()
        body=run/'work/累计正文.txt'; body.write_text('甲：“Wait for me.”\n动作：抱书。',encoding='utf-8')
        progress={'completed_ranges':['第1场前半'],'reviewed_ranges':['第1场前半'],
                  'next_start':'第1场 乙的回答','content_files':['work/累计正文.txt'],'issues':[]}
        pf=run/'work/progress-input.json'; jwrite(pf,progress)
        first=io.checkpoint(run,1,pf)
        frozen=(run/'work/history/state-00002.json').read_bytes()
        snapshot=next((run/first['snapshot']).iterdir())
        self.assertEqual(snapshot.read_bytes(),body.read_bytes())
        body.write_text(body.read_text(encoding='utf-8')+'\n乙：“Okay.”',encoding='utf-8')
        self.assertEqual(io.current(run)['checkpoint_changes'], ['work/累计正文.txt'])
        progress.update({'completed_ranges':['第1场完整'],'reviewed_ranges':['第1场完整'],'next_start':'阶段1全稿审读'})
        jwrite(pf,progress); second=io.checkpoint(run,1,pf)
        state=io.current(run)
        self.assertEqual(state['progress']['1']['next_start'],'阶段1全稿审读')
        self.assertEqual(state['progress']['1']['sha256']['work/累计正文.txt'],io.sha(body))
        self.assertEqual(state['checkpoint_changes'], [])
        self.assertEqual((run/'work/history/state-00002.json').read_bytes(),frozen)
        self.assertNotEqual(first['snapshot'],second['snapshot'])
        self.assertEqual(snapshot.read_text(encoding='utf-8'),'甲：“Wait for me.”\n动作：抱书。')
        self.assertEqual(src.read_bytes(),(run/'input'/src.name).read_bytes())
        with self.assertRaisesRegex(ValueError,'Run directory exists'):
            io.initialize(src,run)

    def test_read_receipt_and_upstream_gate(self):
        src,run=self.create_txt_run()
        chunk=io.read_chunk(run,1,1,2)
        with self.assertRaisesRegex(ValueError,'receipt mismatch'):
            io.acknowledge(run,1,1,2,'0'*64,'确认读过')
        io.acknowledge(run,1,1,2,chunk['chunk_sha256'],'第一组交流与动作已读')
        with self.assertRaisesRegex(ValueError,'Full upstream reading'):
            io.fully_read(run,io.current(run),1)
        chunk2=io.read_chunk(run,1,3,3)
        io.acknowledge(run,1,3,chunk2['end'],chunk2['chunk_sha256'],'已有英文答句已读')
        self.assertEqual(io.fully_read(run,io.current(run),1),io.sha(run/'input'/src.name))
        with self.assertRaisesRegex(ValueError,'Previous COMPLETE'):
            io.read_chunk(run,2,1,1)

    def test_revise_backs_up_artifacts_and_invalidates_dependents(self):
        # Seed only committed-file metadata: this test exercises revision I/O,
        # not a claim that a model reviewed the fixture as a real drama.
        import shutil
        src,run=self.create_txt_run()
        state=io.current(run)
        before={}
        for stage in (1,2,3):
            doc=run/'deliverables'/(io.NAMES[stage]+'.docx')
            shutil.copy2(self.source,doc)
            doc.with_suffix('.txt').write_text(io.plain(doc),encoding='utf-8')
            rels=[str(doc.relative_to(run)),str(doc.with_suffix('.txt').relative_to(run)),
                  f'work/voices-stage{stage}.json',f'work/reviews/{stage}-fixture.json']
            jwrite(run/rels[2],[{'id':'fixture','text':'Revision file mechanics only.'}])
            jwrite(run/rels[3],{'test_fixture':True,'scope':'revision mechanics only'})
            if stage==1:
                rels += ['work/translation-patch.json','work/stage1-scope-check.json']
                jwrite(run/rels[-2],{'source_sha256':io.sha(run/'input'/src.name),'replacements':[]})
                jwrite(run/rels[-1],{'test_fixture':True,'protected_text_preserved':True})
            else:
                rels += [f'work/timeline-stage{stage}.json']
                jwrite(run/rels[-1],{'test_fixture':True,'episodes':[]})
            before[stage]={rel:io.sha(run/rel) for rel in rels}
            state['stages'][str(stage)]={'status':'complete','artifacts':before[stage]}
        state['reads']={'1':[{'test_fixture':True}],'2':[{'test_fixture':True}],
                        '3':[{'test_fixture':True}]}
        state['stage']=3
        io.save_state(run,state)

        revised=io.revise(run,2,'独立验证：修改第二阶段一处制作安排')
        self.assertEqual(set(revised['stages']),{'1'})
        self.assertEqual(revised['stage'],2)
        self.assertEqual(revised['stages']['1']['artifacts'],before[1])
        self.assertNotIn('3',revised['reads'])
        backup=run/revised['revisions'][-1]['backup']
        for stage in (2,3):
            for rel,h in before[stage].items():
                stored=backup/Path(rel).name if Path(rel).parent==Path('deliverables') else backup/rel
                self.assertTrue(stored.is_file(),str(stored))
                self.assertEqual(io.sha(stored),h,rel)
                if stored.suffix=='.docx':
                    self.assertEqual(io.plain(stored),io.plain(self.source))
                elif stored.suffix=='.json':
                    self.assertIsNotNone(io.load(stored))
                else:
                    self.assertEqual(stored.read_text(encoding='utf-8'),io.plain(self.source))
            self.assertFalse((run/'deliverables'/(io.NAMES[stage]+'.docx')).exists())
            self.assertFalse((run/'deliverables'/(io.NAMES[stage]+'.txt')).exists())
        for rel,h in before[1].items():
            self.assertEqual(io.sha(run/rel),h,'stage1 preserved '+rel)
        self.assertEqual(io.current(run)['stages']['1']['status'],'complete')
        with self.assertRaisesRegex(ValueError,'Previous COMPLETE'):
            io.read_chunk(run,3,1,1)

        # A later translation correction also snapshots patch and scope proof.
        revised1=io.revise(run,1,'独立验证：返回第一阶段具体译文')
        backup1=run/revised1['revisions'][-1]['backup']
        self.assertNotEqual(backup,backup1)
        for rel,h in before[1].items():
            stored=backup1/Path(rel).name if Path(rel).parent==Path('deliverables') else backup1/rel
            self.assertTrue(stored.is_file(),str(stored))
            self.assertEqual(io.sha(stored),h,rel)
            if stored.suffix=='.json': self.assertIsNotNone(io.load(stored))
        self.assertEqual(revised1['stages'],{})
        self.assertEqual(io.sha(run/'input'/src.name),io.sha(src))


def scene(voices, events):
    return {'episodes':[{'id':'E01','segments':[{'id':'S01','duration':8,'episode_start':0,
        'setup':'人物位置已定','atmosphere':'日光','tail':'保持站位', 'voices':events,
        'shots':[{'id':'M001','start':0,'end':8,'framing':'双人中景','position':'同侧平视',
                  'composition':'甲左乙右','movement':'固定','action':'站立问答','expression':'认真',
                  'environment':'走廊','sound':'无','light':'日光','visible':'两人均可见',
                  'voice_refs':[v['id'] for v in voices]}]}]}]}


class TimelineBehavior(unittest.TestCase):
    def test_cross_segment_voice_keeps_spaces_and_plays_once(self):
        voices=[{'id':'V1','speaker':'甲','kind':'同期对白','text':'Please wait for me.'}]
        t=scene(voices,[{'id':'V1','speaker':'甲','kind':'同期对白','start':1,'end':4,'text':'Please wait '}])
        s2=deepcopy(t['episodes'][0]['segments'][0]); s2.update({'id':'S02','episode_start':8})
        s2['shots'][0]['id']='M002'; s2['voices']=[{'id':'V1','speaker':'甲','kind':'同期对白','start':0,'end':2,'text':'for me.'}]
        t['episodes'][0]['segments'].append(s2)
        result=io.check_timeline(t,voices)
        self.assertEqual(result['episode_seconds'],[16])
        s2['voices'][0]['text']='wait for me.'
        with self.assertRaisesRegex(ValueError,'lost/repeated/changed'):
            io.check_timeline(t,voices)

    def test_chronological_playback_order_rejects_array_order_disguise(self):
        voices=[{'id':'V1','speaker':'甲','kind':'同期对白','text':'First.'},
                {'id':'V2','speaker':'乙','kind':'同期对白','text':'Second.'}]
        events=[{'id':'V1','speaker':'甲','kind':'同期对白','start':4,'end':5,'text':'First.'},
                {'id':'V2','speaker':'乙','kind':'同期对白','start':1,'end':2,'text':'Second.'}]
        with self.assertRaises(ValueError):
            io.check_timeline(scene(voices,events),voices)


class StateRecoveryBehavior(unittest.TestCase):
    """Untimed file fixtures for revision and interrupted-save behavior only."""

    def setUp(self):
        self.folder=BASE/('s'+uuid.uuid4().hex[:8])
        self.folder.mkdir(parents=True)
        self.source=self.folder/'input.txt'
        self.source.write_text('甲：“等我。”\n动作：抱书。',encoding='utf-8',newline='')
        self.run=self.folder/'r'
        io.initialize(self.source,self.run)

    def seed_completed_progress(self):
        # Deliberately seed completed-file metadata, not a model-quality claim.
        state=io.current(self.run)
        for stage in (1,2,3):
            body=self.run/f'work/stage{stage}-body.txt'
            body.write_text(f'Stage {stage} complete file fixture.\n动作：保持位置。',encoding='utf-8',newline='')
            doc=self.run/'deliverables'/(io.NAMES[stage]+'.docx')
            io.export(body,doc,doc.with_suffix('.txt'))
            review=self.run/f'work/review-stage{stage}.json'
            jwrite(review,{'test_fixture':True,'stage':stage,'scope':'file recovery only'})
            voices=self.run/f'work/voices-stage{stage}.json'
            jwrite(voices,[{'id':f'fixture-{stage}','text':f'Stage {stage}.'}])
            artifact_files=[doc,doc.with_suffix('.txt'),review,voices]
            if stage==1:
                patch_file=self.run/'work/translation-patch.json'
                jwrite(patch_file,{'source_sha256':io.sha(self.run/'input'/self.source.name),'replacements':[]})
                artifact_files.append(patch_file)
            else:
                timeline=self.run/f'work/timeline-stage{stage}.json'
                jwrite(timeline,{'test_fixture':True,'stage':stage})
                artifact_files.append(timeline)
            state['stages'][str(stage)]={'status':'complete','artifacts':{
                p.relative_to(self.run).as_posix():io.sha(p) for p in artifact_files}}
        state['stage']=3
        io.save_state(self.run,state)
        for stage in (1,2,3):
            chunk=io.read_chunk(self.run,stage,1,100)
            io.acknowledge(self.run,stage,1,chunk['end'],chunk['chunk_sha256'],f'阶段{stage}完整输入已读，仅测试文件机制')
            progress={'completed_ranges':[f'阶段{stage}全部正文'],
                      'reviewed_ranges':[f'阶段{stage}文件范围已核'],
                      'next_start':'无；全稿已完成',
                      'content_files':[f'work/stage{stage}-body.txt'],'issues':[]}
            progress_file=self.run/f'work/progress-{stage}.json';jwrite(progress_file,progress)
            io.checkpoint(self.run,stage,progress_file)
        return io.current(self.run)

    def test_revise_removes_stale_progress_and_archives_its_real_content(self):
        before=self.seed_completed_progress()
        old_progress=deepcopy(before['progress'])
        untouched_artifacts=deepcopy(before['stages']['1'])
        untouched_reads=deepcopy(before['reads']['1'])
        valid_second_reads=deepcopy(before['reads']['2'])
        first_hashes={rel:io.sha(io.run_file(self.run,rel))
                      for rel in untouched_artifacts['artifacts']}

        revised=io.revise(self.run,2,'仅修正第二阶段指定位置')

        self.assertEqual(set(revised['stages']),{'1'})
        self.assertEqual(revised['stages']['1'],untouched_artifacts)
        self.assertEqual(revised['progress'].get('1'),old_progress['1'])
        self.assertNotIn('2',revised['progress'])
        self.assertNotIn('3',revised['progress'])
        self.assertEqual(revised['reads']['1'],untouched_reads)
        self.assertEqual(revised['reads']['2'],valid_second_reads)
        self.assertNotIn('3',revised['reads'])
        for rel,expected in first_hashes.items():
            self.assertEqual(io.sha(io.run_file(self.run,rel)),expected)
        archive=io.run_file(self.run,revised['revisions'][-1]['backup'])
        archived_files=[p for p in archive.rglob('*') if p.is_file()]
        archived_hashes={io.sha(p) for p in archived_files}
        for stage in ('2','3'):
            for expected in old_progress[stage]['sha256'].values():
                self.assertIn(expected,archived_hashes,'Progress body/snapshot must survive revision')
        old_states=[]
        for path in archived_files:
            if path.suffix=='.json':
                value=io.load(path)
                if isinstance(value,dict) and value.get('progress')==old_progress:
                    old_states.append(value)
        self.assertTrue(old_states,'Archive must retain complete old progress metadata with its content')
        self.assertEqual(revised['stage'],2)
        self.assertEqual(revised['revisions'][-1]['reason'],'仅修正第二阶段指定位置')
        with self.assertRaisesRegex(ValueError,'Previous COMPLETE'):
            io.read_chunk(self.run,3,1,1)

    def test_interrupted_current_replace_recovers_fixed_history_candidate_once(self):
        before=io.current(self.run)
        old_revision=before['revision']
        intended='保存中断后应恢复的明确问题记录'
        before['issues']=[intended]
        real_atomic=io.atomic_json

        def interrupt_current(path,value):
            if Path(path).resolve()==io.state_path(self.run).resolve():
                raise OSError('injected interruption before current state replacement')
            return real_atomic(path,value)

        with mock_patch.object(io,'atomic_json',side_effect=interrupt_current):
            with self.assertRaisesRegex(OSError,'injected interruption'):
                io.save_state(self.run,before)
        self.assertEqual(io.load(io.state_path(self.run))['revision'],old_revision)
        history=self.run/f'work/history/state-{old_revision+1:05d}.json'
        self.assertTrue(history.is_file(),'Candidate history must exist at this failure point')
        fixed_candidate=io.load(history);history_hash=io.sha(history)

        recovered=io.current(self.run)

        self.assertEqual(recovered['issues'],[intended])
        self.assertEqual(recovered['revision'],old_revision+1)
        self.assertEqual(io.load(io.state_path(self.run)),fixed_candidate)
        current_hash=io.sha(io.state_path(self.run))
        history_names=sorted(p.name for p in (self.run/'work/history').glob('state-*.json'))
        again=io.current(self.run)
        self.assertEqual(again['revision'],old_revision+1)
        self.assertEqual(io.sha(io.state_path(self.run)),current_hash)
        self.assertEqual(io.sha(history),history_hash)
        self.assertEqual(sorted(p.name for p in (self.run/'work/history').glob('state-*.json')),history_names)

    def fail_save_at(self, point, *, state=None, action=None):
        """Inject one crash at a persistence boundary, retaining real disk data."""
        state=io.current(self.run) if state is None else state
        if action is None:
            state['issues']=['fixed-candidate-'+point]
            action=lambda:io.save_state(self.run,state)
        memory=deepcopy(dict(state)); old=io.load(io.state_path(self.run))
        old_hash=io.sha(io.state_path(self.run)); real_atomic=io.atomic_json
        real_history=io._write_history; real_unlink=Path.unlink
        injected=[]

        def atomic_boundary(path,value):
            matches=(point=='before-pending' and Path(path)==self.run/'work/pending-state.json') or \
                    (point=='before-current' and Path(path)==io.state_path(self.run))
            if matches:
                injected.append(point);raise OSError('injected '+point)
            return real_atomic(path,value)

        def history_boundary(path,value):
            if point=='before-history' and Path(path).parent==self.run/'work/history':
                injected.append(point);raise OSError('injected '+point)
            return real_history(path,value)

        def cleanup_boundary(path,*args,**kwargs):
            if point=='before-cleanup' and path==self.run/'work/pending-state.json':
                injected.append(point);raise OSError('injected '+point)
            return real_unlink(path,*args,**kwargs)

        with mock_patch.object(io,'atomic_json',side_effect=atomic_boundary), \
             mock_patch.object(io,'_write_history',side_effect=history_boundary), \
             mock_patch.object(Path,'unlink',new=cleanup_boundary):
            with self.assertRaisesRegex(OSError,'injected '+point): action()
        self.assertTrue(injected,'Fault must actually reach the requested persistence boundary')
        self.assertEqual(dict(state),memory,'A failed save must not mutate caller revision/time')
        pending=self.run/'work/pending-state.json'
        return {'state':state,'old':old,'old_hash':old_hash,
                'pending':io.load(pending) if pending.exists() else None}

    def assert_recovered_once(self, pending):
        candidate=pending['candidate']; target_revision=candidate['revision']
        history=io.run_file(self.run,pending['history'])
        restored=io.current(self.run)
        self.assertEqual(io.load(io.state_path(self.run)),candidate)
        self.assertEqual(restored['revision'],target_revision)
        self.assertEqual(io.load(history),candidate)
        self.assertFalse((self.run/'work/pending-state.json').exists())
        frozen_current=io.sha(io.state_path(self.run)); frozen_history=io.sha(history)
        history_names=sorted(p.name for p in (self.run/'work/history').glob('state-*.json'))
        repeated=io.current(self.run)
        self.assertEqual(repeated['revision'],target_revision)
        self.assertEqual(io.sha(io.state_path(self.run)),frozen_current)
        self.assertEqual(io.sha(history),frozen_history)
        self.assertEqual(sorted(p.name for p in (self.run/'work/history').glob('state-*.json')),history_names)
        return restored

    def test_save_crash_boundaries_keep_memory_and_fixed_candidate(self):
        for point in ('before-pending','before-history','before-current','before-cleanup'):
            with self.subTest(point=point):
                history_before={p.name:io.sha(p) for p in (self.run/'work/history').glob('state-*.json')}
                failure=self.fail_save_at(point)
                if point=='before-pending':
                    self.assertIsNone(failure['pending'])
                    self.assertEqual(io.sha(io.state_path(self.run)),failure['old_hash'])
                    self.assertEqual({p.name:io.sha(p) for p in (self.run/'work/history').glob('state-*.json')},history_before)
                    self.assertEqual(io.current(self.run)['issues'],failure['old']['issues'])
                    io.save_state(self.run,failure['state'])
                    self.assertEqual(io.current(self.run)['issues'],['fixed-candidate-'+point])
                else:
                    pending=failure['pending']; self.assertIsNotNone(pending)
                    self.assertEqual(pending['before']['sha256'],failure['old_hash'])
                    history=io.run_file(self.run,pending['history'])
                    self.assertEqual(history.exists(),point!='before-history')
                    if point=='before-cleanup':
                        self.assertEqual(io.load(io.state_path(self.run)),pending['candidate'])
                    else:
                        self.assertEqual(io.sha(io.state_path(self.run)),failure['old_hash'])
                    fixed=deepcopy(pending['candidate'])
                    restored=self.assert_recovered_once(pending)
                    self.assertEqual(restored['issues'],fixed['issues'])
                    self.assertEqual(restored['updated_at'],fixed['updated_at'])
                for name,expected in history_before.items():
                    self.assertEqual(io.sha(self.run/'work/history'/name),expected)

    def test_retry_save_finishes_the_same_transaction_without_new_revision(self):
        failure=self.fail_save_at('before-current')
        candidate=failure['pending']['candidate']
        io.save_state(self.run,failure['state'])
        self.assertEqual(io.load(io.state_path(self.run)),candidate)
        self.assertEqual(failure['state']['revision'],candidate['revision'])
        self.assertEqual(len(list((self.run/'work/history').glob('state-*.json'))),candidate['revision'])
        self.assertFalse((self.run/'work/pending-state.json').exists())

    def test_pending_dependency_missing_or_changed_preserves_evidence(self):
        for mode in ('missing','changed'):
            with self.subTest(mode=mode):
                failure=self.fail_save_at('before-current')
                pending_path=self.run/'work/pending-state.json'; pending_hash=io.sha(pending_path)
                input_copy=io.run_file(self.run,failure['pending']['candidate']['input']['copy'])
                original=input_copy.read_bytes()
                if mode=='missing': input_copy.unlink()
                else: input_copy.write_bytes(b'Different input bytes')
                history=io.run_file(self.run,failure['pending']['history']); history_hash=io.sha(history)
                with self.assertRaisesRegex(ValueError,'dependency missing or changed'):
                    io.current(self.run)
                self.assertEqual(io.sha(io.state_path(self.run)),failure['old_hash'])
                self.assertEqual(io.sha(pending_path),pending_hash)
                self.assertEqual(io.sha(history),history_hash)
                input_copy.write_bytes(original)
                self.assert_recovered_once(failure['pending'])

    def test_pending_history_name_conflict_is_never_overwritten(self):
        failure=self.fail_save_at('before-history')
        pending=failure['pending'];history=io.run_file(self.run,pending['history'])
        jwrite(history,{'revision':pending['candidate']['revision'],'issues':['different historical record']})
        history_hash=io.sha(history); pending_hash=io.sha(self.run/'work/pending-state.json')
        with self.assertRaisesRegex(ValueError,'History conflict'): io.current(self.run)
        self.assertEqual(io.sha(history),history_hash)
        self.assertEqual(io.sha(self.run/'work/pending-state.json'),pending_hash)
        self.assertEqual(io.sha(io.state_path(self.run)),failure['old_hash'])

    def test_pending_current_state_conflict_preserves_other_update(self):
        failure=self.fail_save_at('before-current')
        other=deepcopy(failure['old']);other['revision']+=5;other['issues']=['another valid update']
        jwrite(io.state_path(self.run),other)
        jwrite(self.run/f"work/history/state-{other['revision']:05d}.json",other)
        current_hash=io.sha(io.state_path(self.run));pending_hash=io.sha(self.run/'work/pending-state.json')
        with self.assertRaisesRegex(ValueError,'Pending state conflict'): io.current(self.run)
        self.assertEqual(io.sha(io.state_path(self.run)),current_hash)
        self.assertEqual(io.load(io.state_path(self.run))['issues'],['another valid update'])
        self.assertEqual(io.sha(self.run/'work/pending-state.json'),pending_hash)

    def test_stale_in_memory_state_cannot_overwrite_a_new_commit(self):
        stale=io.current(self.run);fresh=io.current(self.run)
        fresh['issues']=['newer state'];io.save_state(self.run,fresh)
        protected_hash=io.sha(io.state_path(self.run))
        stale['issues']=['stale caller']
        with self.assertRaisesRegex(ValueError,'Stale state'): io.save_state(self.run,stale)
        self.assertEqual(io.sha(io.state_path(self.run)),protected_hash)
        self.assertEqual(io.current(self.run)['issues'],['newer state'])

    def test_revise_first_and_third_boundaries_keep_unaffected_ranges(self):
        for start in (1,3):
            with self.subTest(start=start):
                self.run=self.folder/f'r{start}';io.initialize(self.source,self.run)
                before=self.seed_completed_progress();old=deepcopy(dict(before))
                result=io.revise(self.run,start,f'仅回修阶段{start}')
                self.assertEqual(set(result['stages']),{str(s) for s in range(1,start)})
                self.assertEqual(set(result['progress']),{str(s) for s in range(1,start)})
                for s in range(1,start):
                    self.assertEqual(result['stages'][str(s)],old['stages'][str(s)])
                    self.assertEqual(result['progress'][str(s)],old['progress'][str(s)])
                    for rel,expected in old['stages'][str(s)]['artifacts'].items():
                        self.assertEqual(io.sha(io.run_file(self.run,rel)),expected)
                for s in range(1,start+1):
                    self.assertEqual(result['reads'][str(s)],old['reads'][str(s)])
                for s in range(start+1,4): self.assertNotIn(str(s),result['reads'])
                queried=io.current(self.run)
                self.assertTrue(queried['recovery_status']['needs_relocation'])
                self.assertIsNone(queried['recovery_status']['next_start'])
                self.assertIn('重新定位',queried['recovery_status']['message'])
                self.assertEqual(queried['recovery_status']['reason'],f'仅回修阶段{start}')
                archive=io.run_file(self.run,result['revisions'][-1]['backup'])
                manifest=io.load(archive/'manifest.json')
                self.assertEqual(manifest['stage'],start)
                for operation in manifest['files']:
                    self.assertEqual(io.sha(io.run_file(self.run,operation['target'])),operation['sha256'])

    def test_revise_archive_copy_interruption_resumes_one_archive(self):
        before=self.seed_completed_progress();before_hash=io.sha(io.state_path(self.run))
        original=io._archive_file;copies=[]
        def interrupted_copy(run,operation):
            if len(copies)==1: raise OSError('injected archive copy interruption')
            result=original(run,operation);copies.append(operation['target']);return result
        with mock_patch.object(io,'_archive_file',side_effect=interrupted_copy):
            with self.assertRaisesRegex(OSError,'archive copy interruption'):
                io.revise(self.run,2,'单次回修复制中断')
        self.assertEqual(io.sha(io.state_path(self.run)),before_hash)
        pending=io.load(self.run/'work/pending-state.json')
        self.assertEqual(len(copies),1)
        self.assertTrue(io.run_file(self.run,copies[0]).is_file())
        for stage in (2,3):
            self.assertTrue((self.run/'deliverables'/(io.NAMES[stage]+'.docx')).is_file())
        archive_id=pending['archive']['directory']
        recovered=self.assert_recovered_once(pending)
        self.assertEqual(set(recovered['progress']),{'1'})
        self.assertEqual(recovered['progress']['1'],before['progress']['1'])
        self.assertEqual(recovered['revisions'][-1]['backup'],archive_id)
        self.assertEqual(len(list((self.run/'work/versions').iterdir())),1)

    def test_revise_partial_cleanup_recovers_before_old_artifact_checks(self):
        self.seed_completed_progress();old_hash=io.sha(io.state_path(self.run))
        real_unlink=Path.unlink;removed=[]
        def interrupt_cleanup(path,*args,**kwargs):
            if path.parent==self.run/'deliverables':
                if removed: raise OSError('injected partial archive cleanup')
                result=real_unlink(path,*args,**kwargs);removed.append(path);return result
            return real_unlink(path,*args,**kwargs)
        with mock_patch.object(Path,'unlink',new=interrupt_cleanup):
            with self.assertRaisesRegex(OSError,'partial archive cleanup'):
                io.revise(self.run,2,'单次回修清理中断')
        self.assertEqual(len(removed),1)
        self.assertFalse(removed[0].exists())
        self.assertEqual(io.sha(io.state_path(self.run)),old_hash)
        pending=io.load(self.run/'work/pending-state.json')
        recovered=self.assert_recovered_once(pending)
        self.assertEqual(set(recovered['stages']),{'1'})
        self.assertEqual(set(recovered['progress']),{'1'})
        for stage in (2,3):
            for suffix in ('.docx','.txt'):
                self.assertFalse((self.run/'deliverables'/(io.NAMES[stage]+suffix)).exists())

    def test_published_revision_cleanup_keeps_a_later_draft(self):
        before=self.seed_completed_progress()
        failure=self.fail_save_at('before-cleanup',state=before,
                                  action=lambda:io.revise(self.run,2,'已提交回修留存新草稿'))
        pending=failure['pending'];candidate=pending['candidate']
        self.assertEqual(io.load(io.state_path(self.run)),candidate)
        new_draft=self.run/'deliverables'/(io.NAMES[2]+'.txt')
        new_draft.write_bytes(b'A later, intentionally new draft.')
        restored=self.assert_recovered_once(pending)
        self.assertEqual(new_draft.read_bytes(),b'A later, intentionally new draft.')
        self.assertEqual(restored['revision'],candidate['revision'])
        self.assertEqual(len(list((self.run/'work/versions').iterdir())),1)

    def test_revision_archive_tampering_blocks_recovery_and_keeps_journal(self):
        before=self.seed_completed_progress()
        failure=self.fail_save_at('before-current',state=before,
                                  action=lambda:io.revise(self.run,2,'核验备份冲突'))
        pending=failure['pending'];operation=pending['file_ops'][0]
        target=io.run_file(self.run,operation['target']);target.write_bytes(b'Changed archived bytes')
        target_hash=io.sha(target);journal_hash=io.sha(self.run/'work/pending-state.json')
        with self.assertRaisesRegex(ValueError,'Archive.*changed|Archive conflict'):
            io.current(self.run)
        self.assertEqual(io.sha(target),target_hash)
        self.assertEqual(io.sha(self.run/'work/pending-state.json'),journal_hash)
        self.assertEqual(io.sha(io.state_path(self.run)),failure['old_hash'])

    def test_old_progress_body_is_preserved_via_checkpoint_when_live_draft_changed(self):
        before=self.seed_completed_progress()
        old=before['progress']['3'];expected=list(old['sha256'].values())[0]
        body=io.run_file(self.run,old['content_files'][0]);body.write_bytes(b'New draft after the last checkpoint.')
        new_hash=io.sha(body)
        result=io.revise(self.run,3,'保留旧快照与新底稿')
        archive=io.run_file(self.run,result['revisions'][-1]['backup'])
        hashes={io.sha(p) for p in archive.rglob('*') if p.is_file()}
        self.assertIn(expected,hashes);self.assertIn(new_hash,hashes)
        self.assertEqual(io.sha(body),new_hash)
        self.assertNotIn('3',result['progress'])

    def test_initialization_pending_is_recovered_only_with_its_input_copy(self):
        for entry in ('current','init'):
            with self.subTest(entry=entry):
                run=self.folder/('initial-'+entry);real_history=io._write_history
                def stop_history(path,candidate):
                    if Path(path).parent==run/'work/history': raise OSError('injected initial history interruption')
                    return real_history(path,candidate)
                with mock_patch.object(io,'_write_history',side_effect=stop_history):
                    with self.assertRaisesRegex(OSError,'initial history interruption'): io.initialize(self.source,run)
                self.assertFalse(io.state_path(run).exists())
                pending=io.load(run/'work/pending-state.json')
                self.assertIsNone(pending['before'])
                result=io.current(run) if entry=='current' else io.initialize(self.source,run)
                self.assertEqual(result['revision'],1)
                self.assertEqual(result['stages'],{})
                self.assertFalse((run/'work/pending-state.json').exists())
                self.assertEqual(io.sha(io.run_file(run,result['input']['copy'])),io.sha(self.source))
                self.assertEqual(io.current(run)['revision'],1)

    def test_initialization_missing_dependency_or_missing_journal_is_not_invented(self):
        for failure_type in ('input','journal'):
            with self.subTest(failure_type=failure_type):
                run=self.folder/('bad-init-'+failure_type);real_atomic=io.atomic_json
                def stop_current(path,candidate):
                    if Path(path)==io.state_path(run): raise OSError('injected init state interruption')
                    return real_atomic(path,candidate)
                with mock_patch.object(io,'atomic_json',side_effect=stop_current):
                    with self.assertRaisesRegex(OSError,'init state interruption'):io.initialize(self.source,run)
                pending=io.load(run/'work/pending-state.json')
                if failure_type=='input':io.run_file(run,pending['candidate']['input']['copy']).unlink()
                else:(run/'work/pending-state.json').unlink()
                history=io.run_file(run,pending['history']);history_hash=io.sha(history)
                with self.assertRaises(ValueError):io.current(run)
                self.assertFalse(io.state_path(run).exists())
                self.assertEqual(io.sha(history),history_hash)
                if failure_type=='input':self.assertTrue((run/'work/pending-state.json').is_file())

    def write_legacy_state(self, name):
        run=self.folder/name
        for relative in ('input','work/history','deliverables'): (run/relative).mkdir(parents=True)
        copied=run/'input'/self.source.name;copied.write_bytes(self.source.read_bytes())
        state={'schema':1,'created_at':'2026-10-31T00:00:00+00:00','updated_at':'2026-10-31T00:00:00+00:00',
               'revision':1,'input':{'source':'unavailable-original-location.txt','copy':'input/input.txt','sha256':io.sha(copied)},
               'resources':io.resources(),'stage':1,'reads':{},'progress':{},'stages':{},'issues':[]}
        jwrite(io.state_path(run),state);jwrite(run/'work/history/state-00001.json',state)
        return run,state

    def test_legacy_normal_task_and_provable_orphan_read_receipt(self):
        run,old=self.write_legacy_state('legacy-read')
        self.assertEqual(io.current(run)['revision'],1)
        original_history=(run/'work/history/state-00001.json').read_bytes()
        source=io.inspect(run/'input/input.txt');records=source['records']
        candidate=deepcopy(old);candidate['revision']=2;candidate['updated_at']='2026-10-31T00:01:00+00:00'
        candidate['reads']={'1':[{'source_sha256':source['sha256'],'start':1,'end':len(records),'total':len(records),
                                  'chunk_sha256':io.digest(records),'note':'实际读取的旧版回执','acknowledged_at':'2026-10-31T00:01:00+00:00'}]}
        orphan=run/'work/history/state-00002.json';jwrite(orphan,candidate);frozen=orphan.read_bytes()
        restored=io.current(run)
        self.assertEqual(io.load(io.state_path(run)),candidate)
        self.assertEqual(restored['reads'],candidate['reads'])
        self.assertEqual(orphan.read_bytes(),frozen)
        self.assertEqual((run/'work/history/state-00001.json').read_bytes(),original_history)
        self.assertEqual(io.current(run)['revision'],2)

    def test_legacy_orphan_checkpoint_requires_verifiable_body_and_snapshot(self):
        run,old=self.write_legacy_state('legacy-checkpoint')
        body=run/'work/draft.txt';body.write_text('Old saved complete scene fixture.',encoding='utf-8')
        snapshot=run/'work/checkpoints/legacy';snapshot.mkdir(parents=True)
        (snapshot/'000-draft.txt').write_bytes(body.read_bytes())
        candidate=deepcopy(old);candidate['revision']=2;candidate['updated_at']='2026-10-31T00:01:00+00:00'
        candidate['progress']={'1':{'completed_ranges':['完整场景'],'reviewed_ranges':['完整场景'],
            'next_start':'下一场','content_files':['work/draft.txt'],'issues':[],'sha256':{'work/draft.txt':io.sha(body)},'snapshot':'work/checkpoints/legacy'}}
        orphan=run/'work/history/state-00002.json';jwrite(orphan,candidate);old_orphan=orphan.read_bytes()
        self.assertEqual(io.current(run)['progress'],candidate['progress'])
        self.assertEqual(orphan.read_bytes(),old_orphan)
        self.assertEqual(io.current(run)['revision'],2)

    def test_legacy_orphan_with_missing_or_ambiguous_evidence_is_preserved(self):
        for mode in ('predecessor','revision-gap','input-identity','unproved-completion','bad-receipt'):
            with self.subTest(mode=mode):
                run,old=self.write_legacy_state('legacy-'+mode)
                candidate=deepcopy(old);candidate['revision']=2;candidate['issues']=['orphan metadata']
                if mode=='predecessor': (run/'work/history/state-00001.json').unlink()
                elif mode=='revision-gap':candidate['revision']=3
                elif mode=='input-identity':candidate['input']['source']='different input provenance'
                elif mode=='unproved-completion':candidate['stages']={'1':{'status':'complete','artifacts':{}}}
                else:
                    candidate['issues']=[];candidate['reads']={'1':[{'source_sha256':old['input']['sha256'],
                        'start':1,'end':1,'chunk_sha256':'0'*64,'note':'corrupted receipt'}]}
                orphan=run/f"work/history/state-{candidate['revision']:05d}.json";jwrite(orphan,candidate)
                orphan_hash=io.sha(orphan);state_hash=io.sha(io.state_path(run))
                with self.assertRaises(ValueError):io.current(run)
                self.assertEqual(io.sha(orphan),orphan_hash)
                self.assertEqual(io.sha(io.state_path(run)),state_hash)
                self.assertFalse((run/'work/pending-state.json').exists())

    def test_process_lock_prevents_same_task_overlap_but_not_another_task(self):
        other=self.folder/'other-run';io.initialize(self.source,other)
        code="""import importlib.util,sys
from pathlib import Path
s=importlib.util.spec_from_file_location('locked_io',sys.argv[1]);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
try:m.current(Path(sys.argv[2]))
except ValueError as e:
 print(str(e));sys.exit(3)
sys.exit(0)
"""
        before=io.sha(io.state_path(self.run))
        with io._run_lock(self.run):
            self.assertEqual(io.current(other)['revision'],1)
            process=subprocess.run([sys.executable,'-X','utf8','-c',code,str(ROOT/'skills/short-drama-script-to-video/scripts/workflow_io.py'),str(self.run)],
                                   capture_output=True,text=True,encoding='utf-8',timeout=20,
                                   env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','PYTHONUTF8':'1'})
            self.assertEqual(process.returncode,3,process.stdout+process.stderr)
            self.assertIn('busy',process.stdout)
        self.assertEqual(io.sha(io.state_path(self.run)),before)
        self.assertEqual(io.current(self.run)['revision'],1)

    def test_read_and_acknowledge_entries_recover_before_processing(self):
        failed=self.fail_save_at('before-current')
        candidate=failed['pending']['candidate']
        chunk=io.read_chunk(self.run,1,1,100)
        self.assertEqual(io.load(io.state_path(self.run)),candidate)
        self.assertEqual(chunk['source_sha256'],candidate['input']['sha256'])
        self.assertFalse((self.run/'work/pending-state.json').exists())

        failed=self.fail_save_at('before-current')
        candidate=failed['pending']['candidate']
        io.acknowledge(self.run,1,1,chunk['end'],chunk['chunk_sha256'],'恢复后继续确认完整输入')
        saved=io.current(self.run)
        self.assertEqual(saved['issues'],candidate['issues'])
        self.assertEqual(saved['revision'],candidate['revision']+1)
        self.assertEqual(len(saved['reads']['1']),1)
        self.assertEqual(saved['reads']['1'][0]['chunk_sha256'],chunk['chunk_sha256'])

    def test_checkpoint_entry_recovers_prior_pending_before_new_progress(self):
        body=self.run/'work/new-body.txt';body.write_text('One complete untimed scene fixture.',encoding='utf-8')
        progress={'completed_ranges':['第一场'],'reviewed_ranges':['第一场'],
                  'next_start':'第二场起点','content_files':['work/new-body.txt'],'issues':[]}
        path=self.run/'work/new-progress.json';jwrite(path,progress)
        failed=self.fail_save_at('before-current');candidate=failed['pending']['candidate']
        saved=io.checkpoint(self.run,1,path);current=io.current(self.run)
        self.assertEqual(current['issues'],candidate['issues'])
        self.assertEqual(current['revision'],candidate['revision']+1)
        self.assertEqual(current['progress']['1'],saved)
        self.assertEqual(saved['next_start'],'第二场起点')
        self.assertEqual(saved['sha256']['work/new-body.txt'],io.sha(body))
        self.assertEqual((io.run_file(self.run,saved['snapshot'])/'000-new-body.txt').read_bytes(),body.read_bytes())

    def test_commit_entry_recovers_then_keeps_complete_body_gate(self):
        chunk=io.read_chunk(self.run,1,1,100)
        io.acknowledge(self.run,1,1,chunk['end'],chunk['chunk_sha256'],'文件机制测试，输入完整已读')
        review=self.run/'work/review.json'
        jwrite(review,{'complete_range':'两条无时码测试记录','semantic_review':True,
                      'scope_review':True,'continuity_review':True,'issues':[],'test_fixture':True})
        failed=self.fail_save_at('before-current');candidate=failed['pending']['candidate']
        with self.assertRaisesRegex(ValueError,'Missing complete body'):
            io.commit(self.run,1,review)
        restored=io.current(self.run)
        self.assertEqual(restored['revision'],candidate['revision'])
        self.assertEqual(restored['issues'],candidate['issues'])
        self.assertEqual(restored['stages'],{})
        self.assertFalse((self.run/'work/pending-state.json').exists())

    def test_retry_revise_finishes_existing_operation_without_second_archive(self):
        state=self.seed_completed_progress()
        failure=self.fail_save_at('before-current',state=state,
                                  action=lambda:io.revise(self.run,2,'重试同一次定点回修'))
        pending=failure['pending'];candidate=pending['candidate']
        retried=io.revise(self.run,2,'重试同一次定点回修')
        self.assertEqual(io.load(io.state_path(self.run)),candidate)
        self.assertEqual(retried['revision'],candidate['revision'])
        self.assertEqual(len(retried['revisions']),1)
        self.assertEqual(len(list((self.run/'work/versions').iterdir())),1)
        self.assertEqual(set(retried['progress']),{'1'})
        self.assertFalse((self.run/'work/pending-state.json').exists())

    def test_revision_without_progress_reports_relocation_until_a_new_checkpoint(self):
        original_input=io.sha(self.run/'input/input.txt')
        revised=io.revise(self.run,2,'无旧checkpoint的具体回修')
        queried=io.current(self.run)
        self.assertEqual(revised['progress'],{})
        self.assertTrue(queried['recovery_status']['needs_relocation'])
        self.assertIsNone(queried['recovery_status']['next_start'])
        self.assertEqual(io.sha(self.run/'input/input.txt'),original_input)
        body=self.run/'work/revised-body.txt';body.write_text('Locally corrected scene fixture.',encoding='utf-8')
        progress={'completed_ranges':['修正位置所在完整场景'],'reviewed_ranges':['该完整场景'],
                  'next_start':'下一处明确起点','content_files':['work/revised-body.txt'],'issues':[]}
        pf=self.run/'work/revised-progress.json';jwrite(pf,progress)
        io.checkpoint(self.run,2,pf)
        current=io.current(self.run)
        self.assertFalse(current['recovery_status']['needs_relocation'])
        self.assertEqual(current['recovery_status']['next_start'],'下一处明确起点')
        self.assertEqual(set(current['progress']),{'2'})

    def test_unverifiable_old_progress_blocks_revision_before_mutation(self):
        body=self.run/'work/lost-body.txt';body.write_text('Saved old draft fixture.',encoding='utf-8')
        progress={'completed_ranges':['第一场'],'reviewed_ranges':['第一场'],'next_start':'下一场',
                  'content_files':['work/lost-body.txt'],'issues':[]}
        pf=self.run/'work/progress.json';jwrite(pf,progress)
        saved=io.checkpoint(self.run,2,pf)
        frozen_state=io.sha(io.state_path(self.run))
        body.unlink();(io.run_file(self.run,saved['snapshot'])/'000-lost-body.txt').unlink()
        with self.assertRaisesRegex(ValueError,'Progress content/snapshot missing or changed'):
            io.revise(self.run,2,'不能丢失旧正文')
        self.assertEqual(io.sha(io.state_path(self.run)),frozen_state)
        self.assertFalse((self.run/'work/pending-state.json').exists())
        self.assertIn('2',io.load(io.state_path(self.run))['progress'])

    def test_late_initialization_cannot_overwrite_another_initializers_input(self):
        # Both calls may observe no run before doing their resource preflight.
        # The late caller must still acquire the directory without replacing input.
        first_source=self.folder/'first/same.txt';late_source=self.folder/'late/same.txt'
        first_source.parent.mkdir();late_source.parent.mkdir()
        first_source.write_bytes(b'First input must remain intact.')
        late_source.write_bytes(b'Late input must not replace the first one.')
        run=self.folder/'init-race';reached=threading.Event();release=threading.Event()
        errors=[];real_resources=io.resources;delayed=[]
        def resource_preflight(*args,**kwargs):
            if threading.current_thread().name=='late-initializer' and not delayed:
                delayed.append(True);reached.set()
                if not release.wait(15):raise TimeoutError('Initialization race test was not released')
            return real_resources(*args,**kwargs)
        def initialize_late():
            try:io.initialize(late_source,run)
            except Exception as error:errors.append(error)
        with mock_patch.object(io,'resources',side_effect=resource_preflight):
            worker=threading.Thread(target=initialize_late,name='late-initializer')
            worker.start()
            try:
                self.assertTrue(reached.wait(15),'Late caller did not reach real resource preflight')
                first=io.initialize(first_source,run)
            finally:
                release.set();worker.join(20)
        self.assertFalse(worker.is_alive(),'Initialization worker did not terminate')
        self.assertEqual(len(errors),1,'Second initializer must report a conflict')
        self.assertIsInstance(errors[0],(ValueError,FileExistsError))
        self.assertEqual((run/'input/same.txt').read_bytes(),first_source.read_bytes())
        restored=io.current(run)
        self.assertEqual(restored['input']['source'],str(first_source.resolve()))
        self.assertEqual(restored['input']['sha256'],io.sha(first_source))
        self.assertEqual(restored['revision'],first['revision'])

    def test_current_rejects_missing_task_without_creating_a_directory(self):
        run=self.folder/'missing-run'
        self.assertFalse(run.exists())
        with self.assertRaises(ValueError):io.current(run)
        self.assertFalse(run.exists(),'A read-only resume request must not initialize a task')

    def test_legacy_state_without_progress_field_reads_without_rewrite_and_can_continue(self):
        for entry in ('revise','checkpoint'):
            with self.subTest(entry=entry):
                run=self.run if entry=='revise' else self.folder/'old-checkpoint'
                if entry=='checkpoint':io.initialize(self.source,run)
                legacy=io.load(io.state_path(run));legacy.pop('progress')
                io.atomic_json(io.state_path(run),legacy)
                frozen=io.state_path(run).read_bytes()
                history={p.name:io.sha(p) for p in (run/'work/history').glob('state-*.json')}
                read=io.current(run)
                self.assertEqual(read['revision'],legacy['revision'])
                self.assertEqual(read['input'],legacy['input'])
                self.assertEqual(read['checkpoint_changes'],[])
                self.assertEqual(io.state_path(run).read_bytes(),frozen)
                self.assertEqual({p.name:io.sha(p) for p in (run/'work/history').glob('state-*.json')},history)
                self.assertFalse((run/'work/pending-state.json').exists())
                stage=2 if entry=='revise' else 1
                if entry=='revise':
                    revised=io.revise(run,stage,'兼容没有progress字段的旧任务')
                    self.assertEqual(revised.get('progress',{}),{})
                    self.assertTrue(io.current(run)['recovery_status']['needs_relocation'])
                body=run/'work/continued-body.txt';body.write_text('Continued untimed scene fixture.',encoding='utf-8')
                pf=run/'work/continued-progress.json'
                jwrite(pf,{'completed_ranges':['第一场'],'reviewed_ranges':['第一场'],
                          'next_start':'第二场明确起点','content_files':['work/continued-body.txt'],'issues':[]})
                checkpoint=io.checkpoint(run,stage,pf)
                continued=io.current(run)
                self.assertEqual(continued['progress'][str(stage)],checkpoint)
                self.assertEqual(checkpoint['sha256']['work/continued-body.txt'],io.sha(body))
                self.assertEqual(checkpoint['next_start'],'第二场明确起点')


if __name__=='__main__':
    unittest.main(verbosity=2)
