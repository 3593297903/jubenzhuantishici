from pathlib import Path
import runpy
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / 'skills/short-drama-script-to-video-5-30s/scripts'
PACKER = runpy.run_path(str(SCRIPTS / 'pack_shots.py'))


def order(*durations):
    return {'episodes': [{'id': 'E1', 'shots': [
        {'id': f'M{i}', 'duration': duration} for i, duration in enumerate(durations, 1)]}]}


class WholeShotPacking(unittest.TestCase):
    def test_packing_at_the_limit_and_legal_tail(self):
        for durations, expected in [((27, 3, 6), [30, 6]), ((27, 3, 2), [27, 5]),
                                    ((14, 15, 4, 6), [29, 10])]:
            with self.subTest(durations=durations):
                segments = PACKER['pack'](order(*durations))['episodes'][0]['segments']
                self.assertEqual([s['duration'] for s in segments], expected)

    def test_maximal_whole_shots_and_hard_story_boundary(self):
        data = order(15.1, 12.9, 2, 12, 8, 7)
        data['episodes'][0]['shots'][3]['break_after'] = '车门关上，留住她已作出的决定。'
        plan = PACKER['pack'](data)['episodes'][0]['segments']
        self.assertEqual([s['duration'] for s in plan], [30, 12, 15])
        self.assertEqual([s['end_reason'] for s in plan], ['next_over_30', 'story', 'episode_end'])

    def test_minimal_retreat_and_unsplittable_shot(self):
        plan = PACKER['pack'](order(20, 8, 2, 2.1))['episodes'][0]['segments']
        self.assertEqual([s['shots'] for s in plan], [['M1'], ['M2', 'M3', 'M4']])
        self.assertEqual(plan[0]['end_reason'], 'short_remainder')
        for values in [(30.001,), (30, 2)]:
            with self.subTest(values=values), self.assertRaisesRegex(ValueError, 'M1'):
                PACKER['pack'](order(*values))

    def test_check_uses_original_episode_boundaries_and_exact_authored_clock(self):
        data = order(10.1, 10.2, 9.7, 6)
        shots = data['episodes'][0]['shots']
        def part(name, items):
            elapsed, stamped = 0, []
            for s in items:
                start = elapsed
                elapsed += s['duration']
                stamped.append(dict(id=s['id'], start=start, end=elapsed))
            return dict(id=name, source_episode='E1', segments=[dict(id=name, episode_start=0, duration=elapsed, shots=stamped)])
        timeline = {'episodes': [part('E1A', shots[:3]), part('E1B', shots[3:])]}
        self.assertEqual(PACKER['verify_timeline'](timeline, data)['segments'], 2)
        with self.assertRaisesRegex(ValueError, 'boundaries'):
            PACKER['verify_timeline']({'episodes': [part('E1A', shots[:2]), part('E1B', shots[2:])]}, data)

    def test_continuous_voice_can_be_rewrapped_without_repeating_words(self):
        joined = runpy.run_path(str(SCRIPTS / 'verify_shot_groups.py'))['joined_voices']
        a = dict(id='V1', speaker='A', kind='对白', start=20, end=28, text='One last word.')
        parts = [dict(a, end=25, text='One last '), dict(a, start=25, text='word.')]
        self.assertEqual(joined([a]), joined(parts))
        self.assertNotEqual(joined([a]), joined([parts[0], dict(parts[1], text='last word.')]))
        self.assertNotEqual(joined([a]), joined([parts[0], dict(parts[1], start=25.1)]))
