"""Pack already timed, ordered shots into generation segments. Times are in seconds."""
import argparse
from bisect import bisect_left, bisect_right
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


def policy(data):
    """Only explicitly versioned batches may use the v4 cut policy."""
    if 'packing' not in data:
        return None
    p = data['packing']
    names = ('forbidden', 'preferred', 'selected', 'voice_exceptions')
    if (not isinstance(p, dict) or type(p.get('version')) is not int
            or p['version'] != 4 or set(p) - {'version', *names}):
        raise ValueError('Unknown packing contract')
    for name in names:
        mapping = p.get(name, {})
        if not isinstance(mapping, dict):
            raise ValueError(f'packing.{name} must be a mapping')
        for key, value in mapping.items():
            reasons = value if name == 'forbidden' else [value]
            if (not isinstance(key, str) or not key.strip() or not isinstance(reasons, list)
                    or not reasons or not all(isinstance(r, str) and r.strip() for r in reasons)):
                raise ValueError(f'packing.{name} {key}: missing constraint ID or reason')
    return p


def blocked_cut(episode, shots, times, minimum, forbidden):
    """Locate the first impassable run, not just the first shot in the episode."""
    reachable = [Decimal(0)]
    last = 0
    for end, shot in enumerate(shots, 1):
        if shot['id'] in forbidden:
            continue
        i = bisect_right(reachable, times[end] - minimum)
        if i and times[end] - reachable[i - 1] <= LIMIT:
            reachable.append(times[end])
            last = end
    nearby = []
    for j in range(last, len(shots)):
        sid = shots[j]['id']
        length = times[j + 1] - times[last]
        if sid in forbidden:
            nearby.append(f"{sid} 禁断 {'/'.join(forbidden[sid])}")
        elif length < minimum or length > LIMIT:
            nearby.append(f"{sid} 合计 {length}s")
        if length > LIMIT or len(nearby) == 4:
            break
    raise ValueError(f"{episode} {shots[last]['id']}–{shots[-1]['id']} 无法按整镜排成 "
                     f"{minimum}–30s（{'，'.join(nearby)}），请回到分镜复核相邻切点和时长")


def balance(cuts, times, blocked, preferred, minimum):
    """Compare windows of up to three segments. Never trade a chosen story beat for a fuller segment."""
    def score(boundaries):
        lengths = [times[b] - times[a] for a, b in zip(boundaries, boundaries[1:])]
        near = sum(d >= 28 for d in lengths)
        return sum(max(0, 28 - d) ** 2 for d in lengths), -near

    def legal_inner(start, finish, remaining):
        # Depth <= 2. Limit each candidate to what the other segments can absorb.
        if remaining == 0:
            yield ()
            return
        lo = max(times[start] + minimum, times[finish] - remaining * LIMIT)
        hi = min(times[start] + LIMIT, times[finish] - remaining * minimum)
        for index in range(bisect_left(times, lo), bisect_right(times, hi)):
            if index not in blocked:
                for suffix in legal_inner(index, finish, remaining - 1):
                    yield (index, *suffix)

    for left in range(len(cuts) - 2):
        right = min(left + 3, len(cuts) - 1)
        start, finish = cuts[left], cuts[right]
        old = cuts[left + 1:right]
        anchors = preferred.intersection(old)
        if len(anchors) == len(old):
            continue
        best = score(cuts[left:right + 1]) + (0,)
        if best[0] == 0:
            continue
        max_negative_near = best[1]
        for inner in legal_inner(start, finish, len(old)):
            if not anchors.issubset(inner):
                continue
            result = score([start, *inner, finish])
            if result[1] > max_negative_near:
                continue
            rank = result + (sum(x not in old for x in inner),)
            if rank < best:
                cuts[left + 1:right] = inner
                best = rank


def pack_scene(shots, final_reason, minimum, packing=None, episode=None):
    times = [Decimal(0)]
    for shot in shots:
        duration = seconds(shot['duration'])
        if duration > LIMIT:
            raise ValueError(f"{shot['id']} lasts {duration}s; return to the storyboard and design a cut within 30s")
        times.append(times[-1] + duration)
    count = len(shots)
    forbidden = (packing or {}).get('forbidden', {})
    preferences = (packing or {}).get('preferred', {})
    blocked = {i for i, shot in enumerate(shots, 1) if shot['id'] in forbidden}
    preferred = {i for i, shot in enumerate(shots, 1) if shot['id'] in preferences}
    if count in blocked:
        sid = shots[-1]['id']
        raise ValueError(f"{episode} {sid}: {final_reason} 必断与禁断冲突 {'/'.join(forbidden[sid])}")

    # Reverse DP. Legacy batches still take the first (furthest feasible) end.
    # For v4 retain that tie-break after segment count and preferred endings.
    next_cut = [None] * (count + 1)
    best = [None] * (count + 1)
    best[count] = (0, 0)
    for start in range(count - 1, -1, -1):
        if start in blocked:
            continue
        furthest = bisect_right(times, times[start] + LIMIT) - 1
        for end in range(furthest, start, -1):
            if times[end] - times[start] < minimum:
                break
            if best[end] is None:
                continue
            parts, minus_preferred = best[end]
            rank = parts + 1, minus_preferred - int(end in preferred)
            if best[start] is None or rank < best[start]:
                next_cut[start], best[start] = end, rank
                if packing is None:
                    break
    if next_cut[0] is None:
        if packing is not None:
            blocked_cut(episode, shots, times, minimum, forbidden)
        raise ValueError(f"{shots[0]['id']}–{shots[-1]['id']}: no whole-shot partition within {minimum}–30s; review the timing or story boundary")
    cuts = [0]
    while cuts[-1] < count:
        cuts.append(next_cut[cuts[-1]])
    baseline = set(cuts)
    if packing is not None:
        balance(cuts, times, blocked, preferred, minimum)

    for start, end in zip(cuts, cuts[1:]):
        duration = times[end] - times[start]
        sid = shots[end - 1]['id']
        note = None
        if end == count:
            reason = final_reason
        elif end in preferred:
            reason, note = 'preferred', preferences[sid]
        elif end not in baseline:
            reason = 'balanced_tail'
        elif times[end + 1] - times[start] > LIMIT:
            reason = 'next_over_30'
        elif end + 1 in blocked:
            reason, note = 'protected', '/'.join(forbidden[shots[end]['id']])
        elif packing is not None and any(best[j] is not None for j in range(
                end + 1, bisect_right(times, times[start] + LIMIT))):
            reason = 'preferred_path' if preferred else 'fewer_segments'
        else:
            reason = 'short_remainder'
        block = {'shots': [s['id'] for s in shots[start:end]], 'duration': float(duration), 'end_reason': reason}
        if note:
            block['note'] = note
        yield block


def pack(order, minimum=MINIMUM):
    packing = policy(order)
    if packing is not None and minimum != MINIMUM:
        raise ValueError('v4 independent segments require a 5s minimum')
    selected = (packing or {}).get('selected', {})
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
            if 'break_after' in shot or identifier in selected:
                final_reason = 'story' if 'break_after' in shot else 'selected'
                note = shot.get('break_after', selected.get(identifier))
                if not isinstance(note, str) or not note.strip():
                    raise ValueError(f'{identifier}: give the story reason for the cut')
                segments.extend(pack_scene(scene, final_reason, minimum, packing, eid))
                segments[-1]['note'] = note
                scene = []
        if scene:
            segments.extend(pack_scene(scene, 'episode_end', minimum, packing, eid))
        episodes.append({'id': eid, 'segments': segments})
    if not episodes:
        raise ValueError('No episodes to pack')
    if packing is not None:
        for name in ('forbidden', 'preferred', 'selected'):
            unknown = set(packing.get(name, {})) - shot_ids
            if unknown:
                raise ValueError(f'packing.{name} refers to unknown shot IDs: {sorted(unknown)}')
    return {'episodes': episodes}


def verify_voices(timeline, packing):
    """Reject split or incompletely marked independent utterances, even for a hand-built timeline."""
    exceptions = packing.get('voice_exceptions', {})
    forbidden = packing.get('forbidden', {})
    seen, crossed = {}, set()
    index = 0
    for ep in timeline['episodes']:
        source = ep.get('source_episode', ep['id'])
        for seg in ep['segments']:
            index += 1
            duration = Decimal(str(seg['duration']))
            utterances = {}
            for item in seg.get('voices', []):
                vid = item['id']
                a, b = Decimal(str(item['start'])), Decimal(str(item['end']))
                if not a.is_finite() or not b.is_finite() or not 0 <= a < b <= duration:
                    raise ValueError(f"{seg['id']} {vid}: voice outside segment")
                identity = (source, item.get('speaker'), item.get('kind'))
                if vid in seen:
                    previous, original, prev_shot, remaining = seen[vid]
                    if original != identity:
                        raise ValueError(f'{vid}: voice changes source episode, speaker or kind')
                    if previous != index:
                        if previous + 1 != index or vid not in exceptions:
                            raise ValueError(f"{seg['id']} {vid}: 未经许可的跨生成段话音")
                        mode = exceptions[vid].partition(':')[0]
                        if mode in ('external_track', 'semantic_pause'):
                            if prev_shot not in packing.get('selected', {}) and prev_shot not in timeline.get('story_breaks', {}):
                                raise ValueError(f'{vid}: 未锁定实际例外切点 {prev_shot}')
                            if mode == 'external_track' and (remaining or a):
                                raise ValueError(f'{vid}: 外部连续音轨在镜末有间断')
                        crossed.add(vid)
                seen[vid] = index, identity, seg['shots'][-1]['id'], duration-b
                # Same-ID fragments on either side of a shot cut still form one utterance.
                if vid in utterances:
                    first, last = utterances[vid]
                    if a < last:
                        raise ValueError(f'{vid}: overlapping or reordered fragments')
                    a = first
                utterances[vid] = a, b
            for shot in seg['shots'][:-1]:
                edge = Decimal(str(shot['end']))
                for vid, (a, b) in utterances.items():
                    if a < edge < b and vid not in forbidden.get(shot['id'], []):
                        raise ValueError(f"{shot['id']} {vid}: 话音禁断位置缺失")
    if set(exceptions) != crossed:
        raise ValueError(f'未使用的跨段话音例外 {sorted(set(exceptions) - crossed)}')


def verify_timeline(timeline, order=None):
    packing = policy(timeline)
    if order is not None and packing != policy(order):
        raise ValueError('packing constraints differ from shot-order.json')
    actual, inferred = [], []
    breaks = timeline.get('story_breaks', {})
    if not isinstance(breaks, dict):
        raise ValueError('story_breaks must map shot IDs to story reasons')
    locked = {s['id']: seconds(s['duration']) for ep in order['episodes'] for s in ep['shots']} if order is not None else {}
    # Float addition in a timeline can differ from the locked decimal clock by a few ulps.
    tolerance = Decimal('0.000000001')
    for episode in timeline['episodes']:
        source = episode.get('source_episode', episode['id'])
        if packing is not None and not episode['segments']:
            raise ValueError(f"{episode['id']}: empty production part")
        if not actual or actual[-1]['id'] != source:
            actual.append({'id': source, 'segments': []})
            inferred.append({'id': source, 'shots': []})
        elif packing is not None and elapsed + seconds(episode['segments'][0]['duration']) <= 90:
            raise ValueError(f"{episode['id']}: premature production split before 90s limit")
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
            if packing is not None and not MINIMUM <= seconds(segment['duration']) <= LIMIT:
                raise ValueError(f"{segment['id']}: independent segment outside 5–30s")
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
    replay = {'episodes': inferred}
    if packing is not None:
        verify_voices(timeline, packing)
        replay['packing'] = packing
    expected = pack(replay)['episodes']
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
