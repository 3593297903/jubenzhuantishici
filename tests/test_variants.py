"""Exercise the two released packages without touching any user installation."""
from pathlib import Path
import unittest
from unittest.mock import patch
import uuid

import setup_project as setup
from verify_project import verify_package


def timeline(*durations):
    segments = []
    for i, duration in enumerate(durations):
        shot = dict(id=f'M{i}', start=0, end=duration, framing='近景', position='侧面',
                    composition='纸船居中', movement='固定', action='纸船漂过',
                    expression='无', environment='河岸', sound='水声', light='日光',
                    visible='纸船', voice_refs=[])
        segments.append(dict(id=f'S{i}', episode_start=sum(durations[:i]),
                             duration=duration, shots=[shot], voices=[]))
    return {'episodes': [{'id': 'E1', 'segments': segments}]}


class Variants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.short = verify_package('4-15s')[0]
        cls.long = verify_package('5-30s')[0]

    def setUp(self):
        self.folder = setup.ROOT / '_local' / ('v-' + uuid.uuid4().hex[:12])
        self.folder.mkdir(parents=True)

    def test_segment_boundaries_and_episode_limit(self):
        for io, low, high in [(self.short, 4, 15), (self.long, 5, 30)]:
            for d in (3.999, 4, 4.999, 5, 15, 15.001, 20, 30, 30.001):
                with self.subTest(low=low, duration=d):
                    if low <= d <= high:
                        self.assertEqual(io.check_timeline(timeline(d), [])['episode_seconds'], [d])
                    else:
                        with self.assertRaisesRegex(ValueError, 'Segment'):
                            io.check_timeline(timeline(d), [])
            self.assertEqual(io.check_timeline(timeline(*([high] * (90 // high))), [])
                             ['episode_seconds'], [90])
            with self.assertRaisesRegex(ValueError, 'Episode'):
                io.check_timeline(timeline(*([high] * (90 // high - 1)), high-low+.001, low), [])

    def test_short_shot_and_continuation_over_two_segments(self):
        t = timeline(5, 30)
        first, second = t['episodes'][0]['segments']
        first['shots'][0]['end'] = 1
        first['shots'].append(dict(second['shots'][0], start=1, end=5))
        voice = dict(id='V1', speaker='许棠', kind='同期对白', text='Look. It floats.')
        for seg, start, end, fragment in [(first, 4, 5, 'Look. '), (second, 0, 2, 'It floats.')]:
            seg['shots'][-1]['voice_refs'] = ['V1']
            seg['voices'] = [dict(voice, text=fragment, start=start, end=end)]
        result = self.long.check_timeline(t, [voice])
        self.assertEqual((result['shots'], result['shot_phases']), (2, 3))
        self.assertEqual(result['episode_seconds'], [35])

    def test_install_both_and_update_long_only(self):
        parent = self.folder / 'skills'
        audit = self.folder / 'audit'
        first = setup.install(parent, audit_dir=audit)
        second = setup.install(parent, variant='5-30s', audit_dir=audit)
        self.assertNotEqual(first['target'], second['target'])
        entry = Path(second['target']) / 'SKILL.md'
        entry.write_text('Local edit', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Existing skill differs'):
            setup.install(parent, variant='5-30s', audit_dir=audit)
        updated = setup.install(parent, variant='5-30s', audit_dir=audit, update=True)
        self.assertEqual((Path(updated['backup']) / 'SKILL.md').read_text('utf-8'), 'Local edit')
        for record in (first, updated):
            for f in record['files']:
                self.assertEqual(setup.sha(Path(record['target'])/f['path']), f['sha256'])

    def test_partial_existing_install_is_backed_up_on_update(self):
        parent, audit = self.folder/'skills', self.folder/'audit'
        source, manifest = setup.check_release('5-30s')
        partial = parent/source.name
        partial.mkdir(parents=True)
        (partial/'SKILL.md').write_bytes((source/'SKILL.md').read_bytes())
        (partial/'my-note.txt').write_text('Keep this file.', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Existing skill differs'):
            setup.install(parent, audit_dir=audit, variant='5-30s')
        record = setup.install(parent, audit_dir=audit, variant='5-30s', update=True)
        self.assertEqual((Path(record['backup'])/'my-note.txt').read_text(), 'Keep this file.')
        self.assertEqual(len(record['replaced_files']), len(manifest['files']) - 1)
        self.assertEqual((partial/'my-note.txt').read_text(), 'Keep this file.')

    def test_checkpoint_recovery_and_wrong_variant(self):
        source = self.folder / '纸船.txt'
        source.write_text('日光照着纸船。', encoding='utf-8')
        short, long = self.folder / 'short', self.folder / 'long'
        self.short.initialize(source, short)
        with patch.object(self.long, '_finish_pending', side_effect=RuntimeError('interrupted')):
            with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                self.long.initialize(source, long)
        with self.assertRaises(ValueError):
            self.short.current(long)
        self.assertEqual(self.long.current(long)['stage'], 1)
        for run, correct, wrong in [(short, self.short, self.long), (long, self.long, self.short)]:
            before = correct.state_path(run).read_bytes()
            with self.assertRaises(ValueError):
                wrong.current(run)
            with self.assertRaises(ValueError):
                wrong.revise(run, 1, 'Wrong variant')
            self.assertEqual(correct.state_path(run).read_bytes(), before)
