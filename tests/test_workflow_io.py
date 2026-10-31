"""Independent file-behavior checks; fixtures are isolated from all source material."""
from copy import deepcopy
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import unittest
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


if __name__=='__main__':
    unittest.main(verbosity=2)
