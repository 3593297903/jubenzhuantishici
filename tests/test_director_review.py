"""Cross-device checks for the 5–30s directing and reference workflow."""
import copy
import json
from pathlib import Path
from runpy import run_path
import shutil
from tempfile import TemporaryDirectory
import unittest

from setup_project import ROOT


SKILL = ROOT / 'skills' / 'short-drama-script-to-video-5-30s'
IO = run_path(str(SKILL / 'scripts/workflow_io.py'))
GROUPS = run_path(str(SKILL / 'scripts/verify_shot_groups.py'))
PRINTED = run_path(str(SKILL / 'scripts/verify_delivery.py'))


class DirectorReview(unittest.TestCase):
    def test_references_come_from_relocated_originals_in_order(self):
        with TemporaryDirectory() as folder:
            skill = Path(folder) / '不同用户' / 'skills' / SKILL.name
            shutil.copytree(SKILL, skill)
            passages = IO['study_references'](2, package=skill) + IO['study_references'](3, package=skill)
            self.assertEqual([p['ordered_records'] for p in passages], [7903, 2029, 4608, 9866])
            for p in passages:
                records = IO['inspect'](skill / p['file'])['records']
                self.assertEqual(records[p['first']:p['last'] + 1], p['passage'])
            index = skill / 'references/reference-reading.json'
            data = json.loads(index.read_text(encoding='utf-8'))
            data['stage3_reference']['ordered_sha256'] = '0' * 64
            index.write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'index differs'):
                IO['study_references'](3, package=skill)

    def test_reference_use_points_at_a_real_passage_and_its_printed_shot(self):
        line = '袖口贴着玻璃停下来。'
        lines = {('E1', 'S1', 'M1'): [line]}
        use = dict(first=168, last=201, episode='E1', segment='S1',
                   shot='M1', quote='贴着玻璃', decision='镜末留住接触状态。')
        review = {'reference_uses': {'stage3_reference': use}}
        self.assertEqual(IO['check_reference_uses'](3, review, lines)['printed_evidence'], 1)
        for change in [dict(last=100000), dict(quote='他已离开'), dict(shot='M2'), dict(decision='')]:
            invalid = {'reference_uses': {'stage3_reference': {**use, **change}}}
            with self.subTest(change=change), self.assertRaises(ValueError):
                IO['check_reference_uses'](3, invalid, lines)
        with self.assertRaises(ValueError):
            IO['check_reference_uses'](2, review, lines)

    def test_missing_scene_and_wrong_printed_evidence_are_rejected(self):
        timeline = {'episodes': [{'id': 'E1', 'segments': [{'id': 'S1', 'shots': [{'id': 'M1'}]}]}]}
        scenes = [{'id': 'A', 'source': 'p1'}, {'id': 'B', 'source': 'p2'}]
        lines = {('E1', 'S1', 'M1'): ['她捏住折角。']}
        row = dict(scene_id='A', source='p1', first_shot='M1', last_shot='M1',
                   evidence_shot='M1', quote='捏住折角')
        with self.assertRaisesRegex(ValueError, '漏读'):
            PRINTED['check_director_evidence']({'scene_reviews': [row]}, timeline, 2, scenes, lines)
        with self.assertRaisesRegex(ValueError, '引文'):
            PRINTED['check_director_evidence']({'scene_reviews': [{**row, 'quote': '已经签完'}]}, timeline, 2, scenes, lines)
        result = PRINTED['check_director_evidence']({'scene_reviews': [row, {**row, 'scene_id': 'B', 'source': 'p2'}]},
                                                    timeline, 2, scenes, lines)
        self.assertEqual(result['source_scenes'], 2)

    def test_copied_fields_go_back_to_the_shot_or_have_a_visible_reason(self):
        shot = dict(id='M1', action='手停在纸边。', expression='手停在纸边', visible=' 手停在纸边。')
        timeline = {'episodes': [{'id': 'E1', 'segments': [{'id': 'S1', 'shots': [shot]}]}]}
        key = ('E1', 'S1', 'M1')
        self.assertEqual(PRINTED['repeated_shot_fields'](timeline), [key])
        lines = {key: ['她的拇指一直压住折角。']}
        with self.assertRaisesRegex(ValueError, '三栏同文'):
            PRINTED['check_repeated_shot_review'](timeline, {}, lines)
        decision = dict(episode='E1', segment='S1', shot='M1', reason='整镜有意只看这只手。',
                        quote='拇指一直压住折角')
        check = PRINTED['check_repeated_shot_review'](timeline, {'repeated_field_reviews':[decision]}, lines)
        self.assertEqual(check['repeated_shots_reviewed'], 1)
        shot['expression'] = '手以外的人物始终在画外。'
        self.assertEqual(PRINTED['repeated_shot_fields'](timeline), [])

    def test_completed_revised_run_has_no_more_work_to_resume(self):
        with TemporaryDirectory() as folder:
            run = Path(folder)/'completed'
            example = ROOT/'examples/test-run'
            shutil.copytree(example, run, ignore=shutil.ignore_patterns('state.json'))
            state = json.loads((example/'work/state.json').read_text(encoding='utf-8-sig'))
            state['resources'] = IO['resources']()
            state['revisions'] = [{'reason': '已核对镜末', 'backup': 'work/history'}]
            state['progress'].setdefault('3', {})['next_start'] = '旧的起点'
            pointer = IO['state_path'](run)
            IO['atomic_json'](pointer, state)
            original = pointer.read_bytes()
            result = IO['current'](run)['recovery_status']
            self.assertIn('三阶段已完成', result['message'])
            self.assertIsNone(result['next_start'])
            self.assertFalse(result['needs_relocation'])
            self.assertEqual(pointer.read_bytes(), original)

    def test_one_continuous_shot_can_cross_two_segments(self):
        first = {'id': 'M01', 'start': 0, 'end': 35, 'action': '雨沿窗沿流下'}
        director = {'groups': [{'id': 'G1', 'duration': 35, 'shots': [first]}]}
        parts = [{'id': name, 'duration': d, 'shots': [{**first, 'end': d}], 'voices': []}
                 for name, d in [('S1', 20), ('S2', 15)]]
        timeline = {'episodes': [{'id': 'E1', 'segments': parts}]}
        checked = GROUPS['verify'](director, timeline)
        self.assertEqual((checked['shots'], checked['shot_phases'], checked['segments']), (1, 2, 2))
        changed = copy.deepcopy(timeline)
        changed['episodes'][0]['segments'][1]['shots'][0]['action'] = '人已关窗'
        with self.assertRaises(ValueError):
            GROUPS['verify'](director, changed)
