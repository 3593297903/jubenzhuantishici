from copy import deepcopy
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


def directed(*durations, **constraints):
    data = order(*durations)
    data['packing'] = {'version': 4, **constraints}
    return data


def segments(data):
    return PACKER['pack'](data)['episodes'][0]['segments']


def stamped(data):
    shots = {s['id']: s['duration'] for s in data['episodes'][0]['shots']}
    result, elapsed = [], 0
    for block in segments(data):
        cursor, timed = 0, []
        for key in block['shots']:
            length = shots[key]
            timed.append(dict(id=key, start=cursor, end=cursor + length))
            cursor += length
        result.append(dict(id=f'S{len(result) + 1}', episode_start=elapsed,
                           duration=cursor, shots=timed, voices=[]))
        elapsed += cursor
    return {'packing': deepcopy(data['packing']),
            'episodes': [dict(id='P1', source_episode='E1', segments=result)]}


class DirectedPacking(unittest.TestCase):
    def test_forbidden_cut_holds_the_whole_line(self):
        data = directed(18.1, 5, 7.1, 8, forbidden={'M2': ['V0050', 'A4']})
        first, last = segments(data)
        self.assertEqual(first['duration'], 18.1)
        self.assertEqual(first['end_reason'], 'protected')
        self.assertIn('V0050', first['note'])
        self.assertIn('A4', first['note'])
        self.assertEqual(last['shots'], ['M2', 'M3', 'M4'])

    def test_preferences_rebalance_retreat_and_director_selected_cuts(self):
        self.assertEqual([s['duration'] for s in segments(order(20, 7, 4, 5))], [27, 9])
        balanced = segments(directed(20, 7, 4, 5))
        self.assertEqual([s['duration'] for s in balanced], [20, 16])
        self.assertEqual(balanced[0]['end_reason'], 'balanced_tail')
        rationale = '留住两人握手收束，下段跟随来客'
        self.assertEqual(segments(directed(28.3, 1.6, 27.1))[0]['duration'], 28.3)
        pick = segments(directed(28.3, 1.6, 27.1, preferred={'M2': rationale}))
        self.assertEqual((pick[0]['duration'], pick[0]['note']), (29.9, rationale))
        self.assertEqual(len(segments(directed(10, 13, preferred={'M1': rationale}))), 1)
        self.assertEqual([s['duration'] for s in segments(directed(
            10, 13, selected={'M1': rationale}))], [10, 13])
        impossible = directed(10, 13, forbidden={'M1': ['A2']}, preferred={'M1': rationale})
        self.assertEqual(len(segments(impossible)), 1)
        impossible['packing']['selected'] = {'M1': rationale}
        with self.assertRaisesRegex(ValueError, 'E1.*M1.*A2'):
            segments(impossible)
        impossible['packing'].pop('selected')
        impossible['episodes'][0]['shots'][0]['break_after'] = rationale
        with self.assertRaisesRegex(ValueError, 'E1.*M1.*A2'):
            segments(impossible)

    def test_bad_constraints_or_unplaceable_runs_are_explained(self):
        for options in [dict(version=5), dict(forbidden={'M1': []}), dict(typo={}),
                        dict(forbidden={'M1': 'V1'}), dict(selected={'M1': '  '}),
                        dict(preferred={'M8': 'outside'}), dict(voice_exceptions={'V1': ''})]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                segments(directed(10, 13, **options))
        with self.assertRaisesRegex(ValueError, 'E1.*M1.*V1'):
            segments(directed(18, 15, forbidden={'M1': ['V1']}))
        with self.assertRaisesRegex(ValueError, 'E1.*M2.*A3'):
            segments(directed(18, 15, forbidden={'M2': ['A3']}))
        with self.assertRaisesRegex(ValueError, 'M2'):
            segments(directed(10, 4.9, selected={'M1': '场景锁定'}))
        with self.assertRaisesRegex(ValueError, 'M1'):
            segments(directed(30.01))
        self.assertEqual([s['duration'] for s in segments(directed(27, 3, 5))], [30, 5])

    def test_timeline_replays_constraints_and_requires_voice_protection(self):
        check = PACKER['verify_timeline']
        data = directed(20, 6, 15, forbidden={'M2': ['V1']})
        timeline = stamped(data)
        timeline['episodes'][0]['segments'][1]['voices'] = [
            dict(id='V1', start=1, end=10, kind='电话', speaker='Y')]
        self.assertEqual(check(timeline, data)['segments'], 2)
        self.assertEqual(check(timeline)['segments'], 2)
        no_metadata = deepcopy(timeline)
        del no_metadata['packing']
        with self.assertRaisesRegex(ValueError, 'packing'):
            check(no_metadata, data)
        timeline['packing']['forbidden'] = {'M2': ['A1']}
        with self.assertRaisesRegex(ValueError, 'packing'):
            check(timeline, data)
        with self.assertRaisesRegex(ValueError, 'M2.*V1'):
            check(timeline)

    def test_only_justified_adjacent_voice_fragments_may_cross(self):
        check = PACKER['verify_timeline']
        data = directed(19, 17, 18)
        t = stamped(data)
        blocks = t['episodes'][0]['segments']
        blocks[0]['voices'] = [dict(id='V1', speaker='T', kind='电话', start=15, end=19)]
        blocks[1]['voices'] = [dict(id='V1', speaker='T', kind='电话', start=0, end=8)]
        with self.assertRaisesRegex(ValueError, 'V1'):
            check(t)
        t['packing']['voice_exceptions'] = {'V1': '全剧已录连续音轨，经确认在此处续接'}
        self.assertEqual(check(t)['segments'], 3)
        blocks[1]['voices'][0]['speaker'] = 'U'
        with self.assertRaisesRegex(ValueError, 'V1'):
            check(t)
        blocks[1]['voices'][0]['speaker'] = 'T'
        blocks[1]['voices'], blocks[2]['voices'] = [], blocks[1]['voices']
        with self.assertRaisesRegex(ValueError, 'V1'):
            check(t)
        blocks[2]['voices'] = []
        with self.assertRaisesRegex(ValueError, 'V1'):
            check(t)

    def test_production_parts_replay_the_ninety_second_limit(self):
        data = directed(30, 30, 30, 5)
        t = stamped(data)
        check = PACKER['verify_timeline']
        with self.assertRaisesRegex(ValueError, 'exceeds 90s'):
            check(t, data)
        parts = t['episodes']
        tail = parts[0]['segments'].pop()
        tail['episode_start'] = 0
        parts.append(dict(id='P2', source_episode='E1', segments=[tail]))
        self.assertEqual(check(t, data)['segments'], 4)
        extra = parts[0]['segments'].pop()
        extra['episode_start'] = 0
        tail['episode_start'] = 30
        parts[1]['segments'].insert(0, extra)
        with self.assertRaisesRegex(ValueError, 'premature'):
            check(t, data)

    def test_small_oracle_minimum_segment_count_then_story_preferences(self):
        from random import Random
        rng = Random(5)
        for _ in range(80):
            lengths = [rng.randint(1, 23) for _ in range(8)]
            banned = {i for i in range(1, 8) if rng.random() < .25}
            preferred = {i for i in range(1, 8) if rng.random() < .25}
            data = directed(*lengths, forbidden={f'M{i}': ['A1'] for i in banned},
                            preferred={f'M{i}': '自然收束' for i in preferred})
            possible = []
            for mask in range(128):
                edges = [0] + [i for i in range(1, 8) if mask & (1 << (i - 1))] + [8]
                if banned.intersection(edges):
                    continue
                if all(5 <= sum(lengths[a:b]) <= 30 for a, b in zip(edges, edges[1:])):
                    possible.append((len(edges) - 1, -len(preferred.intersection(edges))))
            if not possible:
                with self.assertRaises(ValueError):
                    segments(data)
                continue
            result = segments(data)
            actual = [int(s['shots'][-1][1:]) for s in result]
            self.assertEqual((len(result), -len(preferred.intersection(actual))), min(possible))
            self.assertFalse(banned.intersection(actual))
            self.assertEqual(result, segments(data))
