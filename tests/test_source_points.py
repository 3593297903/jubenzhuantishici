"""Behavioral contract for source-led directing, using ordinary unnumbered action."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from setup_project import ROOT

SCRIPTS = ROOT / 'skills/short-drama-script-to-video-5-30s/scripts'
VERIFIER = run_path(str(SCRIPTS / 'verify_delivery.py'))
SPEC = spec_from_file_location('source_point_workflow', SCRIPTS / 'workflow_io.py')
IO = module_from_spec(SPEC)
SPEC.loader.exec_module(IO)


class SceneEvidence(TestCase):
    def setUp(self):
        self.records = [{'location': 'p0', 'text': '站台'},
                        {'location': 'p1', 'text': '她扣住袖口，铃响才放开。'},
                        {'location': 'p2', 'text': '父亲留在原地。'}]
        self.point = {'id': 'hand', 'basis': [{'source': 'p1', 'quote': '铃响才放开'}],
                      'expect': '手在铃声前后改变'}
        self.plan = {'scenes': [{'id': 'A', 'source': 'p1', 'last_source': 'p2', 'points': [self.point]}],
                     'context_ranges': [{'source': 'p0', 'reason': '场景标题'}]}
        self.timeline = {'episodes': [{'id': 'E1', 'segments': [
            {'id': 'S1', 'shots': [{'id': 'M1'}]}, {'id': 'S2', 'shots': [{'id': 'M2'}]}]}]}
        self.before = dict(episode='E1', segment='S1', shot='M1', part='hold', quote='扣住衣袖')
        self.after = dict(episode='E1', segment='S2', shot='M2', part='release', quote='铃后松开')
        self.lines = {('E1', 'S1', 'M1'): ['动作 她扣住衣袖。', '导演备注 铃响即走。'],
                      ('E1', 'S2', 'M2'): ['镜末 铃后松开，他仍留在原处。']}
        self.scene = dict(scene_id='A', first_shot='M1', last_shot='M2', points=[
            dict(point_id='hand', evidence=[self.before, self.after])])
        self.review = {'scene_reviews': [self.scene]}

    def verify(self):
        return VERIFIER['storyboard_points'](self.plan, self.records, self.review, self.timeline, self.lines)

    def test_plain_and_shared_sources_require_exact_text_and_coverage(self):
        count = VERIFIER['source_inventory'](self.plan, self.records)
        self.assertEqual(count[1], {'hand': 'A'})
        for name in ('wrong_quote', 'shot_in_source', 'missing_text', 'bad_range'):
            invalid = deepcopy(self.plan)
            scene = invalid['scenes'][0]
            if name == 'wrong_quote': scene['points'][0]['basis'][0]['quote'] = '门响'
            if name == 'shot_in_source': scene['points'][0]['shot'] = 'M1'
            if name == 'missing_text': del invalid['context_ranges']
            if name == 'bad_range': scene['last_source'] = 'p0'
            with self.subTest(name=name), self.assertRaises(ValueError):
                VERIFIER['source_inventory'](invalid, self.records)

    def test_two_beats_one_shot_and_one_beat_across_segments(self):
        added = dict(id='stay', basis=[dict(source='p2', quote='留在原地')], expect='父亲没跟过去')
        self.scene['added_points'] = [added]
        self.scene['points'].append(dict(point_id='stay', evidence=[{**self.after, 'quote': '仍留在原处'}]))
        proofs = self.verify()
        final_lines = {('E1','S1','M1'): ['指尖还压着布。'], ('E1','S2','M2'): ['铃响后手离开，父亲没有挪步。']}
        segments = [dict(episode='E1', segment='S1', point_evidence=[dict(self.before, point_id='hand', quote='还压着布')]),
                    dict(episode='E1', segment='S2', point_evidence=[dict(self.after, point_id='hand', quote='铃响后手离开'),
                        dict(self.after, point_id='stay', quote='父亲没有挪步')])]
        self.assertEqual(VERIFIER['prompt_points'](proofs, {'segment_reviews':segments}, final_lines),
                         {'filmed_points': 2, 'printed_occurrences': 3})
        segments[1]['point_evidence'].pop(0)
        with self.assertRaisesRegex(ValueError,'仍缺'):
            VERIFIER['prompt_points'](proofs, {'segment_reviews':segments}, final_lines)

    def test_note_wrong_shot_and_missing_point_rejected(self):
        for name, changes in [('notes', {'quote':'铃响即走'}), ('wrong shot', {'segment':'S2'}),
                              ('wrong words', {'quote':'完全沉静'})]:
            self.scene['points'][0]['evidence'] = [{**self.before, **changes}]
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, '成稿镜内'):
                self.verify()
        self.scene['points'] = []
        with self.assertRaisesRegex(ValueError, '未核对'): self.verify()

    def test_two_parts_in_one_shot_cannot_be_answered_by_one_occurrence(self):
        self.scene['points'][0]['evidence'] = [self.after, {**self.after, 'part':'wait', 'quote':'仍留在原处'}]
        proofs = self.verify()
        row = dict(episode='E1', segment='S2', point_evidence=[dict(self.after, point_id='hand')])
        with self.assertRaisesRegex(ValueError, '仍缺'):
            VERIFIER['prompt_points'](proofs, {'segment_reviews':[row]}, self.lines)
        row['point_evidence'].append(dict(self.after, point_id='hand', part='wait', quote='仍留在原处'))
        self.assertEqual(VERIFIER['prompt_points'](proofs, {'segment_reviews':[row]}, self.lines)['printed_occurrences'], 2)

    def test_added_scene_and_reasoned_merge(self):
        another = dict(id='B', source='p2', points=[dict(id='stay', basis=[dict(source='p2', quote='留在原地')],expect='父亲没走')])
        self.review['added_scenes'] = [another]
        self.review['scene_reviews'].append(dict(scene_id='B', first_shot='M2', last_shot='M2', points=[
            dict(point_id='stay', evidence=[{**self.after, 'quote':'仍留在原处'}])]))
        self.scene['added_points'] = [{**self.point, 'id':'same'}]
        self.scene['points'].append(dict(point_id='same', status='merged', into='hand', reason='同一声铃触发的手部动作',
                                         basis=self.point['basis']))
        self.assertEqual(set(self.verify()), {'hand','stay'})
        self.scene['points'][-1]['into']='absent'
        with self.assertRaisesRegex(ValueError,'合并'): self.verify()


class TimingCues(TestCase):
    def setUp(self):
        segments = [
            {'id':'S1','duration':5,'shots':[dict(id='M1',start=0,end=5)],
             'voices':[dict(id='v',start=4,end=5)]},
            {'id':'S2','duration':8,'shots':[dict(id='M2',start=0,end=3),dict(id='M3',start=3,end=8)],
             'voices':[dict(id='v',start=0,end=0.3),dict(id='w',start=2,end=3)]}]
        self.timeline = {'episodes':[dict(id='E1',source_episode='原1',segments=[segments[0]]),
                                     dict(id='E2',source_episode='原1',segments=[segments[1]])]}
        self.first = dict(episode='E1',segment='S1',shot='M1')
        self.second = dict(episode='E2',segment='S2',shot='M2')
        self.third = dict(episode='E2',segment='S2',shot='M3')
        self.lines = {('E1','S1','M1'):['动作 手在抬。'], ('E2','S2','M2'):['动作 手松开。'],
                      ('E2','S2','M3'):['动作 转到眼睛。']}

    def check(self, rows, previous=None):
        return VERIFIER['cue_checks'](self.timeline,self.lines,{'cue_checks':rows},previous)

    def test_cut_after_full_voice_across_parts_and_unconstrained_overlap(self):
        self.assertEqual(self.check([]),{})
        key = ('E2','S2','M2')
        self.lines[key]=['动作 说完才切到手。']
        row=dict(self.second,id='cut',kind='cut_after_voice',edge='in',voice='v',quote='切到手')
        with self.assertRaisesRegex(ValueError,'需登记'): self.check([])
        with self.assertRaisesRegex(ValueError,'0.3 秒'): self.check([row])
        self.timeline['episodes'][1]['segments'][0]['voices'].pop(0)
        locked=self.check([row])
        self.lines[key]=['主体动作 话到末字才露出刚松开的手。']
        self.assertEqual(self.check([dict(row,quote='刚松开的手')],locked),locked)
        with self.assertRaisesRegex(ValueError,'不对应'): self.check([],locked)

    def test_action_time_and_direct_cut(self):
        action=dict(self.second,id='handle',kind='action_before_voice',voice='w',seconds=2,
                    basis='收拢手指然后松开，估计两秒',quote='手松开')
        self.check([action])
        with self.assertRaisesRegex(ValueError,'最多可用 2'): self.check([dict(action,seconds=2.1)])
        self.check([dict(action,seconds=6,**{'from':self.first})])
        cut=dict(self.third,id='eyes',kind='direct_cut',quote='转到眼睛',**{'from':self.second})
        self.check([cut])
        with self.assertRaisesRegex(ValueError,'另有镜头'): self.check([dict(cut,**{'from':self.first})])
        self.timeline['episodes'][1]['source_episode']='原2'
        with self.assertRaisesRegex(ValueError,'同原集'): self.check([dict(action,**{'from':self.first})])


class FrozenPlan(TestCase):
    """Existing v0.3.1 batches continue using their original source/flat-cut contract."""
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.run = self.root/'制作'
        source = self.root/'剧本.txt'
        source.write_text('纸张仍折着，名字朝里。\n次日铃响，纸才摊开。', encoding='utf8')
        save_state = IO.save_state
        def save_v031(run, state, **kwargs):
            if kwargs.get('operation') == 'init':
                state.pop('review_version')
                state.pop('directing_version')
                state['package_version'] = 'v0.3.1'
            return save_state(run, state, **kwargs)
        with patch.object(IO, 'save_state', side_effect=save_v031):
            IO.initialize(source, self.run)
        self.ack(1)
        self.save('translation-patch', {'source_sha256':IO.sha(source),'replacements':[]})
        self.save('voices', [])
        base=self.run/'deliverables'/IO.NAMES[1]
        IO.export(source, base.with_suffix('.docx'), base.with_suffix('.txt'))
        review={'complete_range':'全稿','semantic_review':True,'scope_review':True,'continuity_review':True,'issues':[]}
        IO.commit(self.run, 1, self.save('stage1-test-review',review))
        self.ack(2)
        self.draft = self.save('draft', {'scenes':[{'id':'A','source':'text#line00000','last_source':'text#line00001','points':[
            {'id':'fold','basis':[{'source':'text#line00000','quote':'仍折着'}],'expect':'纸未展开'}]}]})

    def save(self,name,value):
        path=self.run/'work'/f'{name}.json'
        IO.atomic_json(path, value)
        return path

    def ack(self,stage):
        chunk=IO.read_chunk(self.run,stage,1,100)
        IO.acknowledge(self.run,stage,1,chunk['end'],chunk['chunk_sha256'],'文件行为测试，系统对当前输入的完整读取记录。')

    def test_recovery_immutable_plan_and_upstream_revision(self):
        with IO._run_lock(self.run), ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(IO.source_plan, self.run, self.draft)
            with self.assertRaisesRegex(ValueError, 'busy'):
                pending.result()
        with patch.object(IO, '_finish_pending', side_effect=RuntimeError('power lost')):
            with self.assertRaises(RuntimeError):
                IO.source_plan(self.run, self.draft)
        first = IO.source_plan(self.run,self.draft)
        rev = IO.current(self.run)['revision']
        self.assertEqual(IO.source_plan(self.run,self.draft),first)
        equivalent = IO.load(self.draft)
        equivalent['scenes'][0] = dict(reversed(list(equivalent['scenes'][0].items())))
        self.assertEqual(IO.source_plan(self.run,self.save('reordered',equivalent)),first)
        self.assertEqual(IO.current(self.run)['revision'],rev)
        changed = IO.load(self.draft)
        changed['scenes'][0]['points']=[]
        with self.assertRaisesRegex(ValueError,'冻结'):
            IO.source_plan(self.run, self.save('different', changed))
        revised = IO.revise(self.run,2,'重排机位')
        self.assertIn('source_plan',revised)
        revised = IO.revise(self.run,1,'重新审读译稿')
        self.assertNotIn('source_plan',revised)
        self.assertTrue((self.run/revised['revisions'][-1]['backup']/first['snapshot']).is_file())

    def test_full_submission_and_targeted_revision(self):
        draft = IO.load(self.draft)
        draft['scenes'][0]['points'].append(dict(id='name', basis=[dict(source='text#line00000',quote='名字朝里')],
                                                 expect='纸在前夜合着，姓名仍看不见'))
        self.save('draft',draft)
        shot = dict(id='M1', start=0, end=5, framing='近景', position='侧面', composition='纸边入画',
                    movement='固定', action='对折的边朝内', expression='手没碰它', environment='桌上',
                    sound='室内静默', light='窗光', visible='纸仍然折好', voice_refs=[])
        seg = dict(id='S1', episode_start=0, duration=5, shots=[shot], voices=[])
        next_seg = dict(id='S2',episode_start=5,duration=5,voices=[],
                        shots=[dict(shot,id='M2',action='铃后摊开纸面',visible='第二天才揭开')])
        pause = '前一夜收住，下一段从次日铃声开始'
        timeline = {'episodes':[{'id':'E1','segments':[seg,next_seg]}], 'story_breaks':{'M1':pause}}
        timing = self.save('timeline-stage2',timeline)
        self.save('shot-order', {'episodes':[{'id':'E1','shots':[{'id':'M1','duration':5,'break_after':pause},
                                                                {'id':'M2','duration':5}]}]})
        scene = dict(id='A', source='text#line00000', first_shot='M1', last_shot='M2', intent='先留住折缝再打开')
        scenes = self.save('first-scenes',[scene])
        with self.assertRaisesRegex(ValueError,'source-plan'): IO.first_cut(self.run,timing,scenes)
        snapshot = IO.source_plan(self.run,self.draft)
        original = IO.first_cut(self.run,timing,scenes)
        self.assertEqual(IO.current(self.run)['package_version'], 'v0.3.1')
        self.assertEqual(IO.first_cut(self.run,timing,scenes)['snapshot'],original['snapshot'])
        key = dict(episode='E1',segment='S1',shot='M1')
        next_key = dict(episode='E1',segment='S2',shot='M2')
        general = dict(complete_range='全稿', semantic_review=True,scope_review=True,continuity_review=True,issues=[])
        passages = IO.load(SCRIPTS.parent/'references/reference-reading.json')
        for stage, fields in [(2, ('动作','镜末')), (3, ('主体动作','切出画面'))]:
            quote = '对折的边朝内' if stage==2 else '折边始终向内'
            opened = '铃后摊开纸面' if stage==2 else '铃响后才把纸摊开'
            printed = self.run/'work'/f'body-{stage}.txt'
            printed.write_text('\n'.join(['制作集 E1 ｜ 第一集','生成段 S1 ｜ 0:00 起 ｜ 5 秒','M1 ｜ 0:00–0:05 ｜ 5 秒',
                                          f'{fields[0]} {quote}',f'{fields[1]} 纸页没有打开，姓名未露。',
                                          '生成段 S2 ｜ 0:05 起 ｜ 5 秒','M2 ｜ 0:00–0:05 ｜ 5 秒',
                                          f'{fields[0]} {opened}',f'{fields[1]} 姓名朝上。']),encoding='utf8')
            dest=self.run/'deliverables'/IO.NAMES[stage]
            IO.export(printed,dest.with_suffix('.docx'),dest.with_suffix('.txt'))
            roles = ('stage2_reference_1','stage2_reference_2','stage2_reference_3') if stage==2 else ('stage3_reference',)
            refs = {role:dict(key,first=passages[role]['passage'][0],last=passages[role]['passage'][1],
                              quote=quote,decision='实际镜内始终能读到纸的折边') for role in roles}
            review=dict(general,reference_uses=refs,cue_checks=[dict(next_key,id='next-day',kind='direct_cut',
                         quote=opened,**{'from':key})])
            if stage==2:
                review['scene_reviews']=[dict(scene_id='A',source=scene['source'],first_shot='M1',last_shot='M2',
                    evidence_shot='M1',quote=quote,decision=scene['intent'],points=[
                        dict(point_id='fold',evidence=[dict(key,quote=quote),dict(next_key,quote=opened)]),
                        dict(point_id='name',evidence=[dict(key,quote='姓名未露')])])]
            else:
                self.ack(3)
                self.save('timeline-stage3',timeline)
                row=dict(episode='E1',segment='S1',evidence='观众看见纸还没打开',evidence_shot='M1',quote=quote)
                row['point_evidence']=[dict(key,point_id='fold',quote=quote),dict(key,point_id='name',quote='姓名未露')]
                end=dict(episode='E1',segment='S2',evidence='声音之后才展开',evidence_shot='M2',quote=opened)
                review['segment_reviews']=[row,end]
                with self.assertRaisesRegex(ValueError,'仍缺'):
                    IO.commit(self.run,3,self.save('bad-prompt-review',review))
                end['point_evidence']=[dict(next_key,point_id='fold',quote=opened)]
            committed=IO.commit(self.run,stage,self.save(f'review-{stage}',review))
            self.assertEqual(committed['checks']['source_points'],dict(filmed_points=2,printed_occurrences=3))
            self.assertEqual(committed['checks']['timing_cues'],1)
        current=IO.current(self.run)
        archived=current['stages']['2']['review_file']
        self.assertEqual(IO.sha(self.run/archived),current['stages']['2']['artifacts'][archived])
        after=IO.revise(self.run,3,'修第三阶段读法')
        self.assertEqual(after['stages']['2']['review_file'],archived)
        after=IO.revise(self.run,2,'重新选择机位')
        self.assertEqual(after['source_plan']['path'],snapshot['snapshot'])
        self.assertEqual(after['first_cut']['path'],original['snapshot'])

    def test_tamper_detected_after_directory_move(self):
        result = IO.source_plan(self.run,self.draft)
        dest = self.root/'另一位置'
        self.run.rename(dest)
        self.assertEqual(IO.current(dest)['source_plan']['path'],result['snapshot'])
        (dest/result['snapshot']).write_text('{}',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'source plan changed'): IO.current(dest)
