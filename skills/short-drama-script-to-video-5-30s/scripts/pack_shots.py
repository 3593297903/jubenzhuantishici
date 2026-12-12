"""Pack already timed, ordered shots into generation segments. Times are in seconds."""
import argparse
from bisect import bisect_right
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path


LIMIT = Decimal('30')
MINIMUM = Decimal('5')


def seconds(value):
    try:
        value = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f'Invalid shot duration: {value}') from exc
    if not value.is_finite() or value <= 0:
        raise ValueError(f'Invalid shot duration: {value}')
    return value


def pack_scene(shots, final_reason, minimum):
    # At each cut take the longest prefix that still admits a legal remainder.
    # With a zero minimum this is exactly "add the next whole shot if it fits".
    times = [Decimal(0)]
    for shot in shots:
        duration = seconds(shot['duration'])
        if duration > LIMIT:
            raise ValueError(f"{shot['id']} lasts {duration}s; return to the storyboard and design a cut within 30s")
        times.append(times[-1] + duration)
    count = len(shots)
    next_cut = [None] * (count + 1)
    next_cut[count] = count
    for start in range(count - 1, -1, -1):
        furthest = bisect_right(times, times[start] + LIMIT) - 1
        for end in range(furthest, start, -1):
            if times[end] - times[start] < minimum:
                break
            if next_cut[end] is not None:
                next_cut[start] = end
                break
    if next_cut[0] is None:
        raise ValueError(f"{shots[0]['id']}–{shots[-1]['id']}: no whole-shot partition within {minimum}–30s; review the timing or story boundary")
    start = 0
    while start < count:
        end = next_cut[start]
        duration = times[end] - times[start]
        if end == count:
            reason = final_reason
        elif times[end + 1] - times[start] > LIMIT:
            reason = 'next_over_30'
        else:
            reason = 'short_remainder'
        yield {'shots': [s['id'] for s in shots[start:end]], 'duration': float(duration), 'end_reason': reason}
        start = end


def pack(order, minimum=MINIMUM):
    episodes = []
    episode_ids, shot_ids = set(), set()
    for episode in order['episodes']:
        eid = episode['id']
        if eid in episode_ids or not episode.get('shots'):
            raise ValueError(f'Empty or repeated episode: {eid}')
        episode_ids.add(eid)
        segments, scene = [], []
        for shot in episode['shots']:
            identifier = shot['id']
            if not isinstance(identifier, str) or not identifier.strip() or identifier in shot_ids:
                raise ValueError(f'Empty or repeated shot: {identifier}')
            shot_ids.add(identifier)
            scene.append(shot)
            if 'break_after' in shot:
                note = shot['break_after']
                if not isinstance(note, str) or not note.strip():
                    raise ValueError(f'{identifier}: give the story reason for the cut')
                segments.extend(pack_scene(scene, 'story', minimum))
                segments[-1]['note'] = note
                scene = []
        if scene:
            segments.extend(pack_scene(scene, 'episode_end', minimum))
        episodes.append({'id': eid, 'segments': segments})
    if not episodes:
        raise ValueError('No episodes to pack')
    return {'episodes': episodes}


def verify_timeline(timeline, order=None):
    actual, inferred = [], []
    breaks = timeline.get('story_breaks', {})
    if not isinstance(breaks, dict):
        raise ValueError('story_breaks must map shot IDs to story reasons')
    locked = {s['id']: seconds(s['duration']) for ep in order['episodes'] for s in ep['shots']} if order is not None else {}
    # Float addition in a timeline can differ from the locked decimal clock by a few ulps.
    tolerance = Decimal('0.000000001')
    for episode in timeline['episodes']:
        source = episode.get('source_episode', episode['id'])
        if not actual or actual[-1]['id'] != source:
            actual.append({'id': source, 'segments': []})
            inferred.append({'id': source, 'shots': []})
        elapsed = Decimal(0)
        for segment in episode['segments']:
            ids = []
            cursor = Decimal(0)
            if abs(Decimal(str(segment['episode_start'])) - elapsed) > tolerance:
                raise ValueError(f"{segment['id']}: incorrect episode start")
            for shot in segment['shots']:
                sid = shot['id']
                start, end = Decimal(str(shot['start'])), Decimal(str(shot['end']))
                duration = locked.get(sid, end - start)
                if end <= start or abs(start - cursor) > tolerance or abs(end - cursor - duration) > tolerance:
                    raise ValueError(f'{sid}: timeline differs from the locked shot clock')
                cursor += duration
                entry = {'id': sid, 'duration': duration}
                if sid in breaks:
                    entry['break_after'] = breaks[sid]
                inferred[-1]['shots'].append(entry)
                ids.append(sid)
            if not ids or cursor > LIMIT or abs(Decimal(str(segment['duration'])) - cursor) > tolerance:
                raise ValueError(f"{segment['id']}: incorrect segment duration")
            elapsed += cursor
            actual[-1]['segments'].append(ids)
        if elapsed > 90:
            raise ValueError(f"{episode['id']}: production part exceeds 90s")
    inferred_ids = {s['id'] for ep in inferred for s in ep['shots']}
    if set(breaks) - inferred_ids:
        raise ValueError('A story break refers to an unknown shot')
    if order is not None:
        def signature(episodes):
            return [(ep['id'], [(s['id'], seconds(s['duration']), s.get('break_after')) for s in ep['shots']]) for ep in episodes]
        if signature(order['episodes']) != signature(inferred):
            raise ValueError('Source episodes, shot order, timing or story breaks differ from shot-order.json')
    expected = pack({'episodes': inferred})['episodes']
    for ep, planned in zip(actual, expected):
        if ep['segments'] != [seg['shots'] for seg in planned['segments']]:
            raise ValueError(f"{ep['id']}: segment boundaries differ from whole-shot packing")
    return {'source_episodes': len(actual), 'shots': len(inferred_ids),
            'segments': sum(len(ep['segments']) for ep in actual), 'story_breaks': len(breaks)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('order', type=Path, help='JSON of source episodes and ordered shots with durations')
    parser.add_argument('--out', type=Path, help='Save a new schedule JSON file')
    parser.add_argument('--check', type=Path, help='Verify an assembled timeline against the order')
    args = parser.parse_args()
    try:
        def read(path):
            return json.loads(path.read_text(encoding='utf-8-sig'))
        order = read(args.order)
        result = verify_timeline(read(args.check), order) if args.check else pack(order)
        data = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
        if args.out:
            with args.out.open('x', encoding='utf-8') as out:
                out.write(data)
        else:
            print(data, end='')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f'{exc}\n')
