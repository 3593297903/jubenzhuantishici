"""Read the printed episode, segment, shot and playback rows of a finished document."""

import argparse
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path
from runpy import run_path


CLOCK = r"\d+:[0-5]\d(?:\.\d+)?"
INTERVAL = re.compile(rf"({CLOCK})\s*[—–-]\s*({CLOCK})")
SEP = re.compile(r"\s*[|｜]\s*")
EPSILON = Decimal("0.000001")
EDITORIAL_NOTE = re.compile(r"^(?:制作笔记|导演手稿|导演备注|作者自评|审读依据|质检记录)(?:[\s：:|｜]|$)")
VIEW = run_path(str(Path(__file__).with_name("viewing.py")))


def seconds(clock):
    minutes, remainder = clock.split(":")
    return 60 * Decimal(minutes) + Decimal(remainder)


def clock_range(value):
    match = INTERVAL.fullmatch(value)
    if not match:
        raise ValueError(f"时码格式有误 {value!r}")
    return tuple(seconds(part) for part in match.groups())


def duration(value):
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*秒", value)
    if not match:
        raise ValueError(f"时长格式有误 {value!r}")
    return Decimal(match[1])


def same_time(actual, expected):
    return abs(actual - Decimal(str(expected))) <= EPSILON


def check_printed(body, timeline, stage, shot_lines=None, *, cut_phrasings=None):
    episodes = iter(timeline["episodes"])
    segments = iter(())
    shots = iter(())
    voices = iter(())
    episode = segment = shot = None
    names = ("动作", "镜末", "原声") if stage == 2 else ("主体动作", "切出画面", "实际播放")
    action, tail, playback = names
    field_line = re.compile(rf"^({action}|{tail})(?:[\s：:]+|$)(.*)$")
    printed_fields = set()
    counts = dict(episodes=0, segments=0, shot_rows=0, playback_rows=0)
    alternate = {}
    if cut_phrasings is not None:
        for row in _rows(cut_phrasings, "cut_phrasings"):
            key = _word(row, "shot")
            if key in alternate:
                raise ValueError(f"镜末等义表述重复 {key}")
            alternate[key] = (_word(row, "cut_on"), _word(row, "quote"))

    def fail(message):
        where = "/".join(item["id"] for item in (episode, segment, shot) if item)
        raise ValueError(f"阶段{stage} 正文第{line_number}行 {where} {message}")

    def finish_shot():
        if shot and printed_fields != {action, tail}:
            fail(f'镜头缺少 {", ".join(sorted({action, tail} - printed_fields))}')

    def exhausted(items, label):
        remaining = next(items, None)
        if remaining is not None:
            fail(f"正文缺少{label} {remaining['id']}")

    def take(items, identifier, label):
        item = next(items, None)
        if item is None or item["id"] != identifier:
            wanted = item["id"] if item else "已结束"
            fail(f"{label}顺序或次数有误，期望 {wanted}，成品为 {identifier}")
        return item

    line_number = 0
    for line_number, raw in enumerate(body.splitlines(), 1):
        line = raw.strip()
        columns = SEP.split(line, maxsplit=4)
        first = columns[0]
        title = re.fullmatch(r"(制作集|生成段|实际播放|原声)\s+(\S+)", first) if len(columns) > 1 else None
        label, identifier = title.groups() if title else (None, None)
        if label == "制作集":
            finish_shot()
            exhausted(shots, "镜头")
            exhausted(voices, "话音")
            exhausted(segments, "生成段")
            episode = take(episodes, identifier, "制作集")
            segments = iter(episode["segments"])
            segment = shot = None
            counts["episodes"] += 1
        elif label == "生成段":
            finish_shot()
            exhausted(shots, "镜头")
            exhausted(voices, "话音")
            segment = take(segments, identifier, "生成段")
            start = re.fullmatch(rf"({CLOCK})\s*起", columns[1])
            if len(columns) < 3 or not start or not same_time(seconds(start[1]), segment["episode_start"]):
                fail("生成段起点有误")
            if not same_time(duration(columns[2]), segment["duration"]):
                fail("生成段起点或时长有误")
            shots, voices = iter(segment["shots"]), iter(segment["voices"])
            shot = None
            counts["segments"] += 1
        elif len(columns) > 1 and re.match(r"^\d+:", columns[1]):
            finish_shot()
            shot = take(shots, first, "镜头")
            start, end = clock_range(columns[1])
            if not same_time(start, shot["start"]) or not same_time(end, shot["end"]):
                fail("镜头起止有误")
            if len(columns) < 3 or not same_time(duration(columns[2]), end - start):
                fail("镜头标注时长有误")
            printed_fields = set()
            counts["shot_rows"] += 1
        elif label in ("实际播放", "原声"):
            event = take(voices, identifier, "实际播放")
            if label != playback or len(columns) != 5:
                fail(f"{identifier} 播放行栏目有误")
            start, end = clock_range(columns[3])
            quote = columns[4]
            if not (quote.startswith("“") and quote.endswith("”") and len(quote) >= 2):
                fail(f"{identifier} 播放正文应置于双引号“”中")
            if [columns[1], columns[2], quote[1:-1]] != [event["speaker"], event["kind"], event["text"]]:
                fail(f"{identifier} 说话人、类别或英文与时间线不同")
            if not same_time(start, event["start"]) or not same_time(end, event["end"]):
                fail(f"{identifier} 发声时码有误")
            if not shot or not Decimal(str(shot["start"])) <= Decimal(str(event["start"])) < Decimal(str(shot["end"])):
                fail(f"{identifier} 的播放行放错镜头，应随起声镜打印")
            if shot_lines is not None:
                shot_lines.setdefault((episode["id"], segment["id"], shot["id"]), []).append(line)
            counts["playback_rows"] += 1
        else:
            field = field_line.fullmatch(line)
            if shot_lines is not None and shot and line and tail not in printed_fields:
                shot_lines.setdefault((episode["id"], segment["id"], shot["id"]), []).append(line)
            if field:
                if not shot or field[1] in printed_fields or not field[2].strip():
                    fail(f"{field[1]} 未归属、重复或为空")
                if field[1] == tail and cut_phrasings is not None:
                    original, wording = alternate.pop(shot["id"], (shot["cut_on"], shot["cut_on"]))
                    if original != shot["cut_on"] or wording not in field[2]:
                        fail("镜末须写出二排已定的切出时刻；等义改写时对照原句和本镜实际措辞")
                printed_fields.add(field[1])

    finish_shot()
    exhausted(shots, "镜头")
    exhausted(voices, "话音")
    exhausted(segments, "生成段")
    exhausted(episodes, "制作集")
    if alternate:
        raise ValueError(f"镜末改写引用了其他镜号 {sorted(alternate)}")
    return counts


def check_readback(review, timeline, stage, source_positions=()):
    """Validate the scope and traceable anchors of the author's review."""
    segments = [(ep["id"], seg) for ep in timeline["episodes"] for seg in ep["segments"]]
    field = "segment_reviews" if stage == 3 else "scene_reviews"
    rows = review.get(field, [])
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"{field} 应为逐条审读记录")
    if stage == 3:
        expected = {(episode, seg["id"]) for episode, seg in segments}
        seen = set()
        for row in rows:
            key = (row.get("episode"), row.get("segment"))
            evidence = row.get("evidence")
            if key not in expected or key in seen or not isinstance(evidence, str) or not evidence.strip():
                raise ValueError(f"成品逐段回读记录的段号重复、无效或缺少具体依据 {key}")
            seen.add(key)
        if missing := expected - seen:
            raise ValueError(f"成品缺少逐段回读记录 {sorted(missing)[:5]}")
        return {"reviewed_segments": len(seen)}

    ordered = list(dict.fromkeys(shot["id"] for _, seg in segments for shot in seg["shots"]))
    index = {identifier: i for i, identifier in enumerate(ordered)}
    reviewed = set()
    for row in rows:
        source, first, last = row.get("source"), row.get("first_shot"), row.get("last_shot")
        decision = row.get("decision")
        if source not in source_positions or not isinstance(decision, str) or not decision.strip():
            raise ValueError(f"逐场二读记录缺少有效原稿位置或具体取舍 {source}")
        if first not in index or last not in index or index[first] > index[last]:
            raise ValueError(f"逐场二读记录镜号区间无效 {first} 至 {last}")
        reviewed.update(ordered[index[first]:index[last]+1])
    if len(reviewed) != len(ordered):
        missing = [identifier for identifier in ordered if identifier not in reviewed]
        raise ValueError(f"逐场二读记录未覆盖镜头 {missing[:5]}")
    return {"scene_review_rows": len(rows), "covered_shots": len(reviewed)}


NUM = r"[0-9０-９零〇一二三四五六七八九十百千]+"
PICTURE = re.compile(rf"^(?:原)?(?:画面|分镜|镜头|场次)\s*{NUM}(?:\s*[：:、.．)）]|\s+|$)")
DIRECTION = re.compile(r"^(?:镜头安排|运镜与转场|拍摄要求|镜头要求|运镜要求)\s*[：:]")


ENDS = re.compile(r"^(?:开场镜头|首镜|第一镜|收尾镜头|结尾镜头|最后一镜|末镜)\s*[：:]")


def repeated_shot_fields(timeline):
    """Locate a single description copied into all three distinct production fields."""
    repeated = []
    for episode in timeline['episodes']:
        for segment in episode['segments']:
            for shot in segment['shots']:
                values = [re.sub(r'\s+', '', str(shot[name])).casefold().strip('。.!！?？')
                          for name in ('action', 'expression', 'visible')]
                if values[0] and values[0] == values[1] == values[2]:
                    repeated.append((episode['id'], segment['id'], shot['id']))
    return repeated


def check_repeated_shot_review(timeline, review, shot_lines):
    repeated = set(repeated_shot_fields(timeline))
    remaining = set(repeated)
    for row in review.get('repeated_field_reviews', []):
        key = (row.get('episode'), row.get('segment'), row.get('shot'))
        quote, reason = row.get('quote'), row.get('reason')
        if (key not in remaining or not isinstance(reason, str) or not reason.strip()
                or not isinstance(quote, str) or not quote.strip()
                or not any(quote.strip() in line for line in shot_lines.get(key, ()))):
            raise ValueError(f'重复栏目的留镜理由或镜内引文无效 {key}')
        remaining.remove(key)
    if remaining:
        raise ValueError(f'动作、表情、可见画面三栏同文。请回看分镜或记录留镜依据：{sorted(remaining)[:8]}')
    return {'repeated_shots_reviewed': len(repeated)}


def voice_rehearsal(timeline, voices, limit=5):
    """Locate the most compressed spoken lines for a human performance read."""
    spans = {}
    for episode in timeline["episodes"]:
        for segment in episode["segments"]:
            for event in segment["voices"]:
                info = spans.setdefault(event["id"], {"seconds": 0, "start": [episode["id"], segment["id"]]})
                info["seconds"] += event["end"] - event["start"]
    readings = []
    for voice in voices:
        info = spans.get(voice["id"])
        words = len(re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", voice["text"]))
        if info and info["seconds"] > 0 and words:
            readings.append((words / info["seconds"], {"id": voice["id"], "start": info["start"],
                "seconds": round(info["seconds"], 4), "words": words, "text": voice["text"]}))
    readings.sort(key=lambda row: row[0], reverse=True)
    return [row for _, row in readings[:limit]]


def source_anchors(records):
    anchors = []
    for record in records:
        line = record["text"].strip()
        if PICTURE.match(line):
            kind = "编号画面"
        elif DIRECTION.match(line):
            kind = "明示拍法"
        elif ENDS.match(line):
            kind = "首尾镜要求"
        else:
            continue
        anchors.append({"source": record["location"], "kind": kind, "text": line})
    return anchors


def check_source_anchors(anchors, rows, shot_lines):
    positions = {row["source"]: row for row in anchors}
    if not isinstance(rows, list):
        raise ValueError("原稿落镜记录应为数组")
    by_id = {}
    for (_, _, shot_id), lines in shot_lines.items():
        by_id.setdefault(shot_id, []).extend(lines)
    seen = set()
    context_only = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("原稿落镜条目应为对象")
        pos = row.get("source")
        if pos not in positions or pos in seen:
            raise ValueError(f"原稿落镜位置重复或不属于显式原文 {pos}")
        seen.add(pos)
        reason = row.get("decision")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"缺少逐条落实说明 {pos}")
        if row.get("context_only") is True:
            context_only.append({"source": pos, "reason": reason})
            continue
        shot, quote = row.get("evidence_shot"), row.get("quote")
        if not isinstance(quote, str) or not quote.strip() or not any(
                quote.strip() in line for line in by_id.get(shot, ())):
            raise ValueError(f"原稿落点缺少该镜中的成稿原句 {pos} {shot}")
    missing = positions.keys() - seen
    if missing:
        raise ValueError(f"仍缺少显式原画面或拍法的落点 {sorted(missing)[:6]}")
    return {"numbered_pictures": sum(x["kind"] == "编号画面" for x in anchors),
            "explicit_directions": sum(x["kind"] == "明示拍法" for x in anchors),
            "opening_closing": sum(x["kind"] == "首尾镜要求" for x in anchors),
            "printed_evidence": len(seen) - len(context_only), "context_only": context_only}


def check_scene_plan(scenes, timeline, source_positions):
    """A scene may share a shot with a neighbour, or return later under a separate id."""
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("首排缺少原场清单")
    ids = set()
    rows = []
    for scene in scenes:
        if not isinstance(scene, dict):
            raise ValueError("原场清单应为对象数组")
        identifier = scene.get("id")
        if not isinstance(identifier, str) or not identifier.strip() or identifier in ids:
            raise ValueError(f"原场编号为空或重复 {identifier}")
        ids.add(identifier)
        rows.append(dict(scene, decision=scene.get("intent")))
    return check_readback({"scene_reviews": rows}, timeline, 2, source_positions)


def check_director_evidence(review, timeline, stage, scenes, shot_lines):
    expected = {scene["id"]: scene["source"] for scene in scenes}
    ordered = list(dict.fromkeys(shot["id"] for ep in timeline["episodes"]
                                for seg in ep["segments"] for shot in seg["shots"]))
    index = {identifier: i for i, identifier in enumerate(ordered)}
    by_id = {}
    for (_, _, identifier), lines in shot_lines.items():
        by_id.setdefault(identifier, []).extend(lines)
    seen = set()
    rows = review["scene_reviews" if stage == 2 else "segment_reviews"]
    for row in rows:
        shot = row.get("evidence_shot")
        quote = row.get("quote")
        if stage == 2:
            key = row.get("scene_id")
            if key not in expected or row.get("source") != expected[key]:
                raise ValueError(f"定稿场次未对应首排原场 {key}")
            seen.add(key)
            if shot not in index or not index[row["first_shot"]] <= index[shot] <= index[row["last_shot"]]:
                raise ValueError(f"原场 {key} 的引文镜号不在该场范围内 {shot}")
            lines = by_id.get(shot, ())
        else:
            key = (row["episode"], row["segment"], shot)
            lines = shot_lines.get(key, ())
        if not isinstance(quote, str) or not quote.strip() or not any(quote.strip() in line for line in lines):
            raise ValueError(f"审读引文不在所指成稿镜头内 {key} {shot}")
    if stage == 2 and (missing := expected.keys() - seen):
        raise ValueError(f"二排漏读首排已列的原场 {sorted(missing)[:6]}")
    return {"source_scenes": len(seen), "printed_quotes": len(rows)} if stage == 2 else {"printed_quotes": len(rows)}


def _rows(value, name):
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise ValueError(f"{name} 应为对象数组")
    return value


def _word(item, field):
    value = item.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"字段 {field} 应为非空文字")
    return value


def _source_span(item, ranks):
    first = _word(item, "source")
    last = item.get("last_source", first)
    if first not in ranks or not isinstance(last, str) or last not in ranks or ranks[first] > ranks[last]:
        raise ValueError(f"原稿范围无效 {first} 至 {last}")
    return range(ranks[first], ranks[last] + 1)


def _source_basis(item, lines):
    basis = _rows(item.get("basis"), "basis")
    if not basis:
        raise ValueError("缺少原稿短引")
    locations = []
    for citation in basis:
        if citation.keys() - {"source", "quote"}:
            raise ValueError("原文依据只含 source 与 quote")
        source = _word(citation, "source")
        if source not in lines or _word(citation, "quote").strip() not in lines[source]:
            raise ValueError(f"引文不在指定原稿位置 {source}")
        locations.append(source)
    return locations


def _collect_points(items, scene_id, span, lines, ranks, points, *, directed=False):
    for item in _rows(items, "points"):
        identifier = _word(item, "id")
        allowed = {"id", "basis", "expect", "view", "trigger"} if directed else {"id", "basis", "expect"}
        if identifier in points or item.keys() - allowed:
            raise ValueError(f"剧情变化编号重复或混入镜头等未知字段 {identifier}")
        if "view" in item and item["view"] not in ("same_shot", "direct_cut"):
            raise ValueError(f"未知的原稿拍法 {identifier}")
        _word(item, "expect")
        locations = _source_basis(item, lines)
        if not any(ranks[source] in span for source in locations):
            raise ValueError(f"剧情变化的原文依据均在本场以外 {identifier}")
        points[identifier] = scene_id


def source_inventory(plan, records, added_scenes=(), *, directed=False):
    """Read only source evidence. Ordered nonempty source locations cover prose, tables and notes."""
    lines = {r["location"]: r["text"] for r in records if r["text"].strip()}
    ranks = {source: rank for rank, source in enumerate(lines)}
    if not isinstance(plan, dict) or plan.keys() - {"scenes", "context_ranges"}:
        raise ValueError("原稿登记只含 scenes 和可选的 context_ranges")
    original = _rows(plan.get("scenes"), "scenes")
    if not original:
        raise ValueError("原稿登记缺少场次")
    scenes, points, covered = {}, {}, set()
    for scene in [*original, *added_scenes]:
        name = _word(scene, "id")
        allowed = {"id", "source", "last_source", "points"}
        if directed:
            allowed.update(("episode", "staging", "groups", "shared_group"))
        if name in scenes or scene.keys() - allowed:
            raise ValueError(f"原场编号重复或混入非原稿字段 {name}")
        span = _source_span(scene, ranks)
        scenes[name] = span
        covered.update(span)
        _collect_points(scene.get("points"), name, span, lines, ranks, points, directed=directed)
    for item in _rows(plan.get("context_ranges", []), "context_ranges"):
        if item.keys() - {"source", "last_source", "reason"}:
            raise ValueError("资料区间只含原文位置和理由")
        _word(item, "reason")
        covered.update(_source_span(item, ranks))
    if len(covered) != len(lines):
        missing = [loc for loc, rank in ranks.items() if rank not in covered]
        raise ValueError(f"原稿仍有未归入场次或制作资料的位置 {missing[:5]}")
    return scenes, points, lines, ranks


def validate_facts(facts, records):
    spans, points, lines, ranks = source_inventory(facts, records, directed=True)
    cited = set()
    starts = [span.start for span in spans.values()]
    if starts != sorted(starts):
        raise ValueError("原稿事实按原文出场顺序登记；回到之前的场景可另记连续片段")
    for scene in facts["scenes"]:
        if scene.keys() - {"id", "episode", "source", "last_source", "points"} or not scene["points"]:
            raise ValueError(f"原稿事实只写本场原文和发生的变化，尚不编组或写镜头 {scene['id']}")
        _word(scene, "episode")
        for point in scene["points"]:
            _word(point, "trigger")
            for ref in point["basis"]:
                rank = ranks[ref["source"]]
                line = lines[ref["source"]].strip()
                header = PICTURE.match(line)
                if rank in spans[scene["id"]] and (not header or
                        (line[header.end():].strip() and ref["quote"].strip() not in header.group())):
                    cited.add(rank)
    ordered = list(lines.values())
    locations = list(lines)
    narrative = set().union(*spans.values())
    covered_pictures = 0
    for start, text in enumerate(ordered):
        if start not in narrative or not PICTURE.match(text.strip()):
            continue
        end = start + 1
        while end < len(ordered) and end in narrative and not PICTURE.match(ordered[end].strip()):
            end += 1
        # Stop at the end of the natural scene containing the numbered heading.
        stop = max(span.stop for span in spans.values() if start in span)
        if not any(pos in cited for pos in range(start, min(end, stop))):
            raise ValueError(f"编号画面缺少本处原文依据 {locations[start]} {text[:44]}")
        covered_pictures += 1
    return {"scenes": len(spans), "points": len(points), "numbered_pictures": covered_pictures}


def plan_with_facts(draft, facts, *, final=False):
    """Compose without retyping facts. Final revisions may add scenes and observations."""
    if not isinstance(draft, dict) or draft.keys() - {"scenes", "context_ranges"}:
        raise ValueError("组计划只含 scenes 与已登记的资料区间")
    originals = {s["id"]: s for s in facts["scenes"]}
    scenes = _rows(draft.get("scenes"), "scenes")
    ids = [_word(s, "id") for s in scenes]
    if [sid for sid in ids if sid in originals] != list(originals) or (not final and len(ids) != len(originals)):
        raise ValueError("组计划须依原序覆盖每个已封存的原场")
    result = []
    for scene in scenes:
        original = originals.get(scene["id"])
        if original is None:
            result.append(scene)
            continue
        for key in ("source", "last_source", "episode"):
            if key in scene and scene[key] != original.get(key):
                raise ValueError(f"组计划改变了原场的 {key}：{scene['id']}")
        if "points" in scene:
            old = {p["id"]: p for p in original["points"]}
            given = _rows(scene["points"], "points")
            if [p for p in given if p.get("id") in old] != original["points"] or (not final and given != original["points"]):
                raise ValueError(f"组计划遗漏或改写了封存的原稿事项 {scene['id']}")
        result.append({**original, **scene})
    if "context_ranges" in draft and draft["context_ranges"] != facts.get("context_ranges", []):
        raise ValueError("组计划的资料区间与独立登记不符")
    return {**facts, "scenes": result}


def directing_plan(plan, records, version=1, voices=()):
    """Validate the scene rehearsal and source-cited, pre-numbering group boundaries."""
    spans, _, lines, ranks = source_inventory(plan, records, directed=True)
    owners = {}
    shared = []
    for index, scene in enumerate(plan["scenes"]):
        sid = scene["id"]
        episode = _word(scene, "episode")
        _word(scene, "staging")
        groups = _rows(scene.get("groups"), "groups")
        if not groups or "shared_group" in scene:
            shared.append((index, episode, _word(scene, "shared_group")))
        for group in groups:
            gid = _word(group, "id")
            if gid in owners or group.keys() - {"id", "basis", "question", "trigger", "payoff", "attention", "point_ids"}:
                raise ValueError(f"剧情组重复或在首排定组时混入镜头字段 {gid}")
            if not any(ranks[p] in spans[sid] for p in _source_basis(group, lines)):
                raise ValueError(f"剧情组缺少本场原文依据 {gid}")
            for field in ("question", "trigger", "payoff"):
                _word(group, field)
            steps = group.get("attention")
            if version == 1 and (not isinstance(steps, list) or not steps or not all(isinstance(s, str) and s.strip() for s in steps)):
                raise ValueError(f"缺少组内观看顺序 {gid}")
            owners[gid] = (index, episode)
    for index, episode, gid in shared:
        owner = owners.get(gid)
        if not owner or owner[1] != episode or abs(owner[0] - index) != 1:
            raise ValueError(f"跨场共用镜组须属于本原集的相邻场 {gid}")
        adjacent = plan["scenes"][owner[0]]["groups"]
        boundary = adjacent[-1] if owner[0] < index else adjacent[0]
        if boundary["id"] != gid:
            raise ValueError(f"共用镜须在两场相接的组界 {gid}")
    assigned = group_points(plan)
    if version in (2, 3, 4):
        VIEW["moments"](plan, spans, lines, ranks, assigned, voices, _source_basis, version=version)
    return len(owners)


def group_points(plan):
    """Each registered source change may be shown by several groups and shots."""
    groups = {g["id"]: g for scene in plan["scenes"] for g in scene["groups"]}
    owners = {}
    points = {}
    for scene in plan["scenes"]:
        candidates = {g["id"] for g in scene["groups"]}
        if "shared_group" in scene:
            candidates.add(scene["shared_group"])
        for point in scene["points"]:
            owners[point["id"]] = candidates
            points[point["id"]] = point
    assigned = {pid: set() for pid in owners}
    for gid, group in groups.items():
        ids = group.get("point_ids", [])
        if not isinstance(ids, list) or any(not isinstance(pid, str) for pid in ids) or len(set(ids)) != len(ids):
            raise ValueError(f"剧情组的 point_ids 应列出本场互异的原文事项 {gid}")
        for pid in ids:
            if gid not in owners.get(pid, ()):
                raise ValueError(f"剧情组引用了其他场或不存在的原文事项 {gid}/{pid}")
            assigned[pid].add(gid)
    for pid, candidates in owners.items():
        if assigned[pid]:
            continue
        if len(candidates) == 1:
            assigned[pid] = candidates
            continue
        matches = {gid for gid in candidates if any(
            p["source"] == g["source"] and (p["quote"] in g["quote"] or g["quote"] in p["quote"])
            for p in points[pid]["basis"] for g in groups[gid]["basis"])}
        if len(matches) != 1:
            raise ValueError(f"同场有多个剧情组，请在承载这处变化的组用 point_ids 指向 {pid}")
        assigned[pid] = matches
    return assigned


def first_view(cut):
    """Only the actual first-pass picture and sound go to the reader."""
    lines = []
    for number, scene in enumerate(cut["scenes"], 1):
        lines.append(f"原场 {number:03d}  {scene['first_shot']}–{scene['last_shot']}")
    fields = (("framing", "景别"), ("position", "机位"), ("composition", "构图"), ("movement", "运镜"),
              ("action", "动作"), ("expression", "表演"), ("visible", "可见画面"), ("environment", "环境"),
              ("light", "光"), ("sound", "声音"), ("cut_on", "切出"))
    for ep in cut["timeline"]["episodes"]:
        lines.append(f"\n制作集 {ep['id']}")
        for seg in ep["segments"]:
            lines.append(f"\n生成段 {seg['id']}")
            for shot in seg["shots"]:
                lines.append(f"{shot['id']}  {shot['start']}–{shot['end']} 秒")
                lines.extend(f"{label}  {shot[key]}" for key, label in fields)
                for event in seg["voices"]:
                    if shot["start"] <= event["start"] < shot["end"]:
                        lines.append(f"段内 {event['start']}–{event['end']} 秒  {event['speaker']}（{event['kind']}）  {event['text']}")
                    elif event["start"] < shot["start"] < event["end"]:
                        lines.append(f"承接上镜话音  {event['speaker']}（{event['id']}），至段内 {event['end']} 秒")
    return "\n".join(lines) + "\n"


def singleton_scenes(cut):
    counts = {g["id"]: len(g["shots"]) for g in cut["manuscript"]["groups"]}
    return [s["id"] for s in cut["plan"]["scenes"] if any(
        counts[a["id"]] == counts[b["id"]] == 1 for a, b in zip(s["groups"], s["groups"][1:]))]


def first_readback(cut, review, records):
    if review.get("mode") not in ("independent", "self_read"):
        raise ValueError("请如实登记独立读者或作者隔稿自读")
    if cut.get("directing_version") in (2, 3, 4):
        raise ValueError("新版读评需要先封存原稿观察与首排观感")
    shots = {s["id"]: s for ep in cut["timeline"]["episodes"] for seg in ep["segments"] for s in seg["shots"]}
    playback = {s["id"]: [e["text"] for e in seg["voices"] if s["start"] <= e["start"] < s["end"]]
                for ep in cut["timeline"]["episodes"] for seg in ep["segments"] for s in seg["shots"]}
    ranks = {sid: i for i, sid in enumerate(shots)}
    scenes = {s["id"]: s for s in cut["scenes"]}
    spans, _, lines, source_ranks = source_inventory(cut["plan"], records, directed=True)
    flagged = set(singleton_scenes(cut))
    rows = _rows(review.get("scenes"), "scenes")
    if [r.get("scene") for r in rows] != list(scenes):
        raise ValueError("首排读评须按原场顺序覆盖全剧，每场一次")
    for row in rows:
        scene = row["scene"]
        _word(row, "readback")
        if not any(source_ranks[p] in spans[scene] for p in _source_basis(row, lines)):
            raise ValueError(f"读评的原文依据在本场以外 {scene}")
        if row.get("status") not in ("clear", "revise"):
            raise ValueError(f"逐场标明可看清或需回修 {scene}")
        if row["status"] == "revise":
            _word(row, "issue")
        if scene in flagged:
            _word(row, "boundary_read")
        sid = _word(row, "shot")
        span = scenes[scene]
        if sid not in ranks or not ranks[span["first_shot"]] <= ranks[sid] <= ranks[span["last_shot"]]:
            raise ValueError(f"首排读评引用本场以外的镜 {sid}")
        quote = _word(row, "quote").strip()
        fields = ("action", "expression", "visible", "sound", "framing", "position", "composition",
                  "movement", "environment", "light", "cut_on")
        if not any(quote in shots[sid][key] for key in fields) and not any(quote in text for text in playback[sid]):
            raise ValueError(f"首排读评引文不在实际镜内 {sid}")
    return {"mode": review["mode"], "scenes": len(rows), "reread_boundaries": sorted(flagged),
            "to_revise": [r["scene"] for r in rows if r["status"] == "revise"]}


def directed_delivery(cut, first_read, review, shot_lines, proofs, records=()):
    """Bind printed scene ranges, point evidence and first-reader findings to the final members."""
    ordered = [r["shot"] for r in cut["projection"]]
    ranks = {sid: i for i, sid in enumerate(ordered)}
    owner = {r["shot"]: r["group"] for r in cut["projection"]}
    assigned = group_points(cut["plan"])
    for pid, parts in proofs.items():
        if pid not in assigned or any(owner[key[2]] not in assigned[pid] for key in parts.values()):
            raise ValueError(f"成稿引文落在没有承载这处原文变化的剧情组 {pid}")
    ranges = {s["id"]: set(ordered[ranks[s["first_shot"]]:ranks[s["last_shot"]] + 1])
              for s in cut["scenes"]}
    rows = review["scene_reviews"]
    covered = {sid: set() for sid in ranges}
    for row in rows:
        scene = row["scene_id"]
        if scene not in ranges:
            raise ValueError(f"二排缺少封存的剧情组 {scene}")
        first, last = ranks[row["first_shot"]], ranks[row["last_shot"]]
        covered[scene].update(ordered[first:last + 1])
    if covered != ranges:
        raise ValueError("二排实际审读的镜号与定稿剧情组归属不符")
    if cut.get("directing_version") in (2, 3, 4):
        evidence = VIEW["printed"](cut, review, shot_lines)
        resolved = VIEW["resolutions"](cut, first_read, review, evidence, records)
        return {"printed_point_occurrences": sum(map(len, proofs.values())), "watch_occurrences": len(evidence),
                "first_read_resolutions": resolved}
    needed = {row["scene"] for row in first_read["scenes"] if row["status"] == "revise"}
    seen = set()
    for row in _rows(review.get("first_read_resolutions", []), "first_read_resolutions"):
        scene = _word(row, "scene")
        key = _printed_point(row, shot_lines)
        if scene not in needed or scene in seen or key[2] not in ranges[scene]:
            raise ValueError(f"首排问题的二排复核归属有误 {scene}")
        _word(row, "decision")
        seen.add(scene)
    if needed != seen:
        raise ValueError(f"首排读评指出的问题仍缺二排成稿复核 {sorted(needed-seen)}")
    return {"printed_point_occurrences": sum(map(len, proofs.values())), "first_read_resolutions": len(seen)}


def _printed_point(evidence, shot_lines):
    key = tuple(_word(evidence, name) for name in ("episode", "segment", "shot"))
    quote = _word(evidence, "quote").strip()
    if not any(quote in line and not EDITORIAL_NOTE.match(line) for line in shot_lines.get(key, ())):
        raise ValueError(f"引文不在所指成稿镜内 {key}")
    return key


def _cue_clocks(timeline):
    shots, voices = {}, {}
    clock = Decimal(0)
    for episode in timeline["episodes"]:
        source = episode.get("source_episode", episode["id"])
        for seg in episode["segments"]:
            for item in seg["shots"]:
                key = episode["id"], seg["id"], item["id"]
                shots[key] = (len(shots), source, clock + Decimal(str(item["start"])),
                              clock + Decimal(str(item["end"])))
            for item in seg["voices"]:
                key = source, item["id"]
                start = clock + Decimal(str(item["start"]))
                end = clock + Decimal(str(item["end"]))
                if key in voices:
                    start, end = min(start, voices[key][0]), max(end, voices[key][1])
                voices[key] = start, end
            clock += Decimal(str(seg["duration"]))
    return shots, voices


def _new_review(cut):
    version = cut.get("review_version", 1) if cut is not None else 1
    if type(version) is not int or version not in (1, 2):
        raise ValueError(f"未知审查版本 {version}")
    return version == 2


def _frozen_cue(row, key, actions, windows):
    """A cue cites the ending shot. Only the compiled action clock is authoritative."""
    aid, voice, kind = (_word(row, field) for field in ("action_id", "voice", "kind"))
    label = f"{key} {row['id']} / {aid} / {voice}"
    if row.keys() - {"id", "kind", "episode", "segment", "shot", "quote", "action_id", "voice", "basis"}:
        raise ValueError(f"{label} 请引用冻结动作，不另写动作时间或起镜")
    if aid not in actions or actions[aid]["end_shot"] != key[2]:
        raise ValueError(f"{label} 缺少本镜结束的冻结动作")
    start, end = (Decimal(str(actions[aid][k])) for k in ("start", "end"))
    if not windows:
        raise ValueError(f"{label} 本原集找不到话音")
    if kind == "action_before_voice" and end > windows[0][0]:
        raise ValueError(f"{label} 动作应在起声前完成")
    if kind == "action_after_voice" and start < windows[-1][1]:
        raise ValueError(f"{label} 动作早于话尾 {windows[-1][1]-start} 秒")
    if kind == "action_during_voice" and not any(start < b and end > a for a,b in windows):
        raise ValueError(f"{label} 动作与实际声窗未重叠")
    return kind, key, aid, voice, start, end


def cue_checks(timeline, shot_lines, review, previous=None, *, cut=None):
    """Check only declared timing promises against the locked shot and sound tracks."""
    shots, voices = _cue_clocks(timeline)
    modern = _new_review(cut)
    if modern:
        if timeline != cut["timeline"]:
            raise ValueError("时序核对必须使用冻结时间线")
        actions = {a["id"]:a for a in cut["actions"]}
        phrases = {(_word(item, "id"), _word(item, "shot")): _word(item, "quote")
                   for item in _rows(review.get("action_phrasings", []), "action_phrasings")}
        # Do not bridge silent gaps between approved fragments of one voice.
        windows = {}
        clock = Decimal(0)
        for episode in timeline["episodes"]:
            for seg in episode["segments"]:
                for event in seg["voices"]:
                    vk = episode.get("source_episode", episode["id"]), event["id"]
                    windows.setdefault(vk, []).append(tuple(clock + Decimal(str(event[k])) for k in ("start","end")))
                clock += Decimal(str(seg["duration"]))
    signatures, marked = {}, set()
    for row in _rows(review.get("cue_checks", []), "cue_checks"):
        identifier, kind = _word(row, "id"), _word(row, "kind")
        key = _printed_point(row, shot_lines)
        rank, source, start, end = shots[key]
        if identifier in signatures:
            raise ValueError(f"时序核对编号重复 {identifier}")
        if modern and kind in ("action_before_voice", "action_after_voice", "action_during_voice"):
            signatures[identifier] = _frozen_cue(row, key, actions, windows.get((source, _word(row, "voice"))))
            action = actions[row["action_id"]]
            proof = phrases.get((action["id"], key[2]), action.get("end_proof", action.get("proof")))
            if proof and not any(proof in line and row["quote"].strip() in line and not EDITORIAL_NOTE.match(line)
                                 for line in shot_lines[key]):
                raise ValueError(f"{identifier} 时序引文须与 {action['id']} 的动作依据位于同一行")
            continue
        if modern and "action_id" in row:
            raise ValueError(f"动作时序不能登记为切点 {identifier}")
        origin = key
        if "from" in row:
            ref = row["from"]
            if not isinstance(ref, dict):
                raise ValueError(f"时序起镜格式无效 {identifier}")
            origin = tuple(_word(ref, name) for name in ("episode", "segment", "shot"))
            if origin not in shots:
                raise ValueError(f"找不到时序起镜 {origin}")
        if kind == "direct_cut":
            if shots[origin][0] + 1 != rank:
                raise ValueError(f"要求直接切入的两镜之间另有镜头 {identifier}")
            signature = (kind, key, origin)
        elif kind in ("cut_after_voice", "action_before_voice", "action_after_voice"):
            voice = _word(row, "voice")
            if (source, voice) not in voices:
                raise ValueError(f"本原集找不到话音 {voice}")
            onset, finish = voices[source, voice]
            if kind == "cut_after_voice":
                edge = _word(row, "edge")
                if edge not in ("in", "out") or "from" in row:
                    raise ValueError(f"切点需指定本镜 in 或 out {identifier}")
                boundary = start if edge == "in" else end
                if finish > boundary + EPSILON:
                    raise ValueError(f"{identifier} 切点早于 {voice} 话尾 {finish-boundary} 秒")
                marked.add(key)
                signature = (kind, key, voice, edge)
            else:
                _word(row, "basis")
                value = str(row.get("seconds", ""))
                if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) or Decimal(value) <= 0:
                    raise ValueError(f"需给出正数的动作排演秒数 {identifier}")
                first, episode, begins, _ = shots[origin]
                if episode != source or first > rank:
                    raise ValueError(f"动作起镜应在同原集、结束镜以前或本镜 {identifier}")
                offset = str(row.get("from_offset", 0))
                if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", offset) or begins + Decimal(offset) >= shots[origin][3]:
                    raise ValueError(f"{identifier} 动作起点超出起镜")
                begins += Decimal(offset)
                if kind == "action_before_voice":
                    available = min(end, onset) - begins
                    if onset < start - EPSILON or Decimal(value) > available + EPSILON:
                        raise ValueError(f"{identifier} 先完成动作再发声，实际最多可用 {available} 秒")
                else:
                    if "from_offset" in row and begins < finish - EPSILON:
                        raise ValueError(f"{identifier} 动作早于话尾 {finish-begins} 秒")
                    available = end - max(begins, finish)
                    if Decimal(value) > available + EPSILON:
                        raise ValueError(f"{identifier} 话尾后动作实际最多可用 {available} 秒")
                signature = (kind, key, origin, voice, Decimal(value), Decimal(offset))
        else:
            raise ValueError(f"未知时序核对类型 {kind}")
        signatures[identifier] = signature
    for key, lines in shot_lines.items():
        for line in lines:
            if (not EDITORIAL_NOTE.match(line) and re.search(r"(?:说完|讲完|话音落完)[，、 ]*(?:才|再)切", line)
                    and key not in marked):
                raise ValueError(f"镜内明确说完才切，需登记该话音与切入或切出点 {key}")
    if previous is not None and signatures != previous:
        raise ValueError("成品与二排登记的动作、话音或切点不对应")
    return signatures


def storyboard_points(plan, records, review, timeline, shot_lines, *, directed=False):
    """Freeze the second pass as individual evidence occurrences, including both sides of cuts."""
    added = _rows(review.get("added_scenes", []), "added_scenes")
    scenes, expected, lines, ranks = source_inventory(plan, records, added, directed=directed)
    order = (shot["id"] for ep in timeline["episodes"] for seg in ep["segments"] for shot in seg["shots"])
    positions = {identifier: rank for rank, identifier in enumerate(order)}
    reviews = _rows(review.get("scene_reviews"), "scene_reviews")
    ranges = {}
    for row in reviews:
        scene = _word(row, "scene_id")
        if scene not in scenes:
            raise ValueError(f"二排引用了未登记原场 {scene}")
        first, last = positions[row["first_shot"]], positions[row["last_shot"]]
        ranges.setdefault(scene, []).append(range(first, last + 1))
        _collect_points(row.get("added_points", []), scene, scenes[scene], lines, ranks, expected, directed=directed)
    resolved, merged, proofs = set(), {}, {}
    for row in reviews:
        for point in _rows(row.get("points", []), "scene_reviews.points"):
            pid = _word(point, "point_id")
            if expected.get(pid) != row["scene_id"] or pid in resolved:
                raise ValueError(f"剧情变化重复或不属于本场 {pid}")
            resolved.add(pid)
            status = point.get("status", "filmed")
            if status in ("context", "merged"):
                _word(point, "reason")
                if not any(ranks[s] in scenes[row["scene_id"]] for s in _source_basis(point, lines)):
                    raise ValueError(f"处置理由的原稿依据不在本场 {pid}")
                if status == "merged":
                    merged[pid] = _word(point, "into")
                continue
            if status != "filmed":
                raise ValueError(f"未知剧情变化处置 {pid} {status}")
            evidence = _rows(point.get("evidence"), "points.evidence")
            if not evidence:
                raise ValueError(f"剧情变化缺少分镜落点 {pid}")
            parts = {}
            for number, item in enumerate(evidence, 1):
                key = _printed_point(item, shot_lines)
                part = _word(item, "part") if "part" in item else str(number)
                if part in parts or not any(positions[key[2]] in span for span in ranges[row["scene_id"]]):
                    raise ValueError(f"剧情变化的落点重复或不在本场镜号范围 {pid} {part}")
                parts[part] = list(key)
            proofs[pid] = parts
    if missing := expected.keys() - resolved:
        raise ValueError(f"二排仍有剧情变化未核对 {sorted(missing)[:8]}")
    for pid, target in merged.items():
        if target not in proofs:
            raise ValueError(f"合并的剧情变化应指向有镜内证据的事项 {pid} → {target}")
    if directed:
        requirements = [p for scene in [*plan["scenes"], *added] for p in scene["points"]]
        requirements.extend(p for row in reviews for p in row.get("added_points", []))
        cited = {p["point_id"]: p.get("evidence", []) for row in reviews for p in row.get("points", [])}
        for point in requirements:
            if "view" not in point:
                continue
            pid = merged.get(point["id"], point["id"])
            occurrences = cited.get(pid, [])
            if len({e["quote"].strip() for e in occurrences}) < 2:
                raise ValueError(f"原稿指定的拍法须分别指认两处可见事实 {pid}")
            ordered = list(dict.fromkeys(positions[e["shot"]] for e in occurrences))
            if point["view"] == "same_shot" and len(ordered) != 1:
                raise ValueError(f"原稿要求同框或连续，举证却跨了切点 {pid}")
            if point["view"] == "direct_cut" and (len(ordered) != 2 or ordered[1] != ordered[0] + 1):
                raise ValueError(f"原稿指定的直接切换不是相邻两镜 {pid}")
    return proofs


def prompt_points(proofs, review, shot_lines, *, distinct_points=()):
    remaining = {(pid, part) for pid, parts in proofs.items() for part in parts}
    quotes = set()
    for row in _rows(review.get("segment_reviews"), "segment_reviews"):
        for point in _rows(row.get("point_evidence", []), "segment_reviews.point_evidence"):
            pid = _word(point, "point_id")
            key = _printed_point(point, shot_lines)
            if key[:2] != (row["episode"], row["segment"]):
                raise ValueError(f"成品证据写在其他生成段 {pid} {key}")
            parts = proofs.get(pid, {})
            matches = [part for part, place in parts.items() if tuple(place) == key]
            part = point.get("part", matches[0] if len(matches) == 1 else None)
            if not isinstance(part, str) or part not in matches or (pid, part) not in remaining:
                raise ValueError(f"成品未对应二排的该项、分步和镜号，或重复举证 {pid} {key}")
            if pid in distinct_points:
                citation = pid, key, point["quote"].strip()
                if citation in quotes:
                    raise ValueError(f"同框中的不同事实应分别指认成品原句 {pid}")
                quotes.add(citation)
            remaining.remove((pid, part))
    if remaining:
        raise ValueError(f"成品仍缺二排确认的镜内变化 {sorted(remaining)[:8]}")
    return {"filmed_points": len(proofs), "printed_occurrences": sum(map(len, proofs.values()))}



# Hints are review questions, never a semantic verdict. Keep the actual source
# and the two exported texts independent of the author's declared action list.
_SCAN = (
    ("order", re.compile(r"(?:说完|听完|讲完|话音落|最后一[个字]|末字|关实|坐稳|握稳|接稳|松开后|收回后|才开口|才发送|才按下)")),
    ("state", re.compile(r"(?:仍在|还在|仍握|一直[放拿握挂]|再次[交递放]|已经[交递放]|换手|接过|递给|从.{0,6}取出|回忆起)")),
    ("edit", re.compile(r"(?:再切[回到至向]|随后切|突然切至|硬切[回到至向]|切回.{1,8}再切)")),
)


# Text interpretation stays with the reader. Keep every occurrence and the
# surrounding printable line, even for a clause after a valid action proof.
_PASSAGE_SCAN = _SCAN + (
    ("polarity", re.compile(r"并未|还没|没有|未曾|不曾|未发生")),
    ("scope", re.compile(r"全段|全程|始终|一直|从此|第\s*[\d一二三四五六七八九十]+\s*秒")),
    ("speech", re.compile(r"[“\"][A-Za-z][^”\"\n]*[”\"]")),
)
_IMAGE = re.compile(r"@图片[1-9][0-9]*(?![0-9A-Za-z_])")
_IMAGE_PREFIX = re.compile(r"[@＠]\s*图片")
_VOICE_ROW = re.compile(r"^(?:[【\[]\s*)?(?:实际播放|原声(?!接续)(?=[\s：:｜|】\]V]))")


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _body_passages(body):
    """Line indices are local so a rewrite in S001 need not invalidate S050."""
    key, shot = "global", None
    passages = {}
    for raw in body.splitlines():
        text = raw.strip()
        if not text:
            continue
        cols = SEP.split(text, maxsplit=2)
        title = re.fullmatch(r"(制作集|生成段)\s+(\S+)", cols[0]) if len(cols) > 1 else None
        field = re.split(r"[\s：:｜|]", text, 1)[0]
        if title:
            field, key, shot = title[1], title[2], None
        elif len(cols) > 1 and re.match(r"^\d+:", cols[1]):
            field, shot = "镜号", cols[0]
        elif field == "段尾承接":
            shot = None
        bucket = passages.setdefault(key, [])
        bucket.append(dict(line=len(bucket)+1, field=field, shot=shot, text=text))
    return passages


def _hits(text):
    return [dict(kind=kind, start=m.start(), text=m[0])
            for kind, pattern in _PASSAGE_SCAN for m in pattern.finditer(text)]


def _passage_flags(cut, records, body):
    flags = {}

    def scan(key, field, text, *, shot=None, always=False):
        hits = _hits(text)
        if hits or always:
            lines = flags.setdefault(key, {"lines":[]})["lines"]
            lines.append(dict(line=len(lines)+1, field=field, text=text, shot=shot, hits=hits))

    for r in records:
        scan("source/" + r["location"], "原文", r["text"])
    for i, warning in enumerate(cut["warnings"], 1):
        scan("time/" + str(i), "估演", warning, always=True)
    last = None
    belongs = {}
    for ep in cut["timeline"]["episodes"]:
        for seg in ep["segments"]:
            for shot in seg["shots"]:
                sid = shot["id"]
                belongs[sid] = seg["id"]
                for field in sorted(VIEW["FIELDS"]["picture"] | VIEW["FIELDS"]["sound"]):
                    scan(sid, field, shot.get(field, ""), shot=sid)
                if last and all(shot.get(f) == last.get(f) and len(shot.get(f, "")) >= 2
                                for f in ("framing", "composition", "position")):
                    scan(sid, "构图", last["id"] + " 与本镜同景别、机位及构图，复查有效变化",
                         shot=sid, always=True)
                last = shot

    passages = _body_passages(body)
    for key, lines in passages.items():
        flags[key] = dict(sha256=_digest(lines), lines=[dict(row, hits=_hits(row["text"])) for row in lines])
    # Tie the next use of a declared state to the preceding wording. Scope
    # distinguishes e.g. a historical photo from present-day clothes.
    previous = {}
    for action in cut["actions"]:
        first, last = (belongs[action[k]] for k in ("shot", "end_shot"))
        for change in action["changes"]:
            state = tuple(change[k] for k in ("scope", "entity", "field"))
            for a,b in ((previous.get(state), first), (first, last)):
                if a != b and a in passages and b in passages:
                    flags[b].setdefault("depends_on", {})[a] = flags[a]["sha256"]
            previous[state] = last
    return flags


def _validate_passages(passages, stage):
    """Check reserved markers outside, inside and after the regular shot columns."""
    expected = "实际播放" if stage == 3 else "原声"
    for key, lines in passages.items():
        for row in lines:
            line = row["text"]
            where = f"{key}/{row['shot'] or row['field']} 第{row['line']}行"
            if _VOICE_ROW.match(line):
                cols = SEP.split(line, maxsplit=4)
                if len(cols) != 5 or not re.fullmatch(expected + r"\s+\S+", cols[0]):
                    raise ValueError(f"{where} 疑似额外播放行，请核对起声镜、声音归属及标准格式")
            for m in _IMAGE_PREFIX.finditer(line):
                if not _IMAGE.match(line, m.start()):
                    raise ValueError(f"{where} 无法解析的参考图标记 {line[m.start():m.start()+24]}")
                if stage == 3 and lines[0]["field"] != "生成段":
                    raise ValueError(f"{where} 参考图必须落到实际适用段")



def review_flags(cut, records=(), body=""):
    """One question per location, with stable source / shot / segment keys."""
    if _new_review(cut):
        return _passage_flags(cut, records, body)
    flags = {}
    def note(key, kind, line):
        entry = flags.setdefault(key, {})
        entry.setdefault(kind, line.strip()[:160])
    def scan(key, line):
        for kind, pattern in _SCAN:
            match = pattern.search(line)
            if match:
                note(key, kind, line[max(0, match.start()-24):match.end()+48])
    for r in records:
        scan("source/" + r["location"], r["text"])
    for i, message in enumerate(cut["warnings"], 1):
        note("time/" + str(i), "estimate", message)
    last = None
    for ep in cut["timeline"]["episodes"]:
        for seg in ep["segments"]:
            for shot in seg["shots"]:
                key = shot["id"]
                for field in ("action", "visible", "expression", "sound", "composition", "movement", "cut_on"):
                    scan(key, shot.get(field, ""))
                if last and all(shot.get(f) == last.get(f) and len(shot.get(f,"")) >= 2
                                for f in ("framing", "composition", "position")):
                    note(key, "composition", last["id"] + " 与本镜同景别、机位及构图，复查有效变化")
                last = shot
    key = "global"
    segment = None
    for raw in body.splitlines():
        line = raw.strip()
        cols = SEP.split(line, maxsplit=2)
        if len(cols) > 1 and re.fullmatch(r"(?:制作集|生成段) \S+", cols[0]):
            key = cols[0].split()[-1]
            segment = key if cols[0].startswith("生成段") else None
        elif len(cols) > 1 and re.match(r"^\d+:", cols[1]):
            key = cols[0]
        elif line.startswith("段尾承接") and segment:
            key = segment
        scan(key, line)
    return flags


def _segment_text(body):
    """Retain the instructions a generator sees outside M rows too."""
    blocks, current = {}, None
    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue
        cols = SEP.split(line, maxsplit=2)
        if len(cols) > 1 and re.fullmatch(r"(制作集|生成段)\s+\S+", cols[0]):
            current = None
            if cols[0].startswith("生成段"):
                current = []
                blocks[cols[0].split()[-1]] = current
        elif current is not None:
            current.append(line)
    return blocks


def _check_continuations(cut, passages):
    """Only a voice already sounding at the cut needs a continuation."""
    for ep in cut["timeline"]["episodes"]:
        for seg in ep["segments"]:
            ids = {v["id"] for v in seg["voices"]}
            if not ids:
                continue
            token = re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(map(re.escape, sorted(ids))) + r")(?![A-Za-z0-9_])")
            clauses = {}
            for row in passages.get(seg["id"], ()):
                if row["shot"] and re.match(r"^(?:声音|现场声|声源|原声接续|声画接续|续声|接续)", row["text"]):
                    for part in re.split(r"[;；]", row["text"]):
                        codes = set(token.findall(part))
                        for code in codes:
                            clauses.setdefault((row["shot"], code), []).append((part, len(codes)))
            for shot in seg["shots"]:
                for event in seg["voices"]:
                    if not event["start"] < shot["start"] < event["end"]:
                        continue
                    vid, speaker = event["id"], event["speaker"]
                    where = f"{seg['id']}/{shot['id']} {vid}"
                    lines = clauses.get((shot["id"], vid), [])
                    if not any(speaker in line for line,_ in lines):
                        raise ValueError(f"{where} 请在续声行注明起声人 {speaker} 和话音号")
                    for line, count in lines:
                        # Multiple voices in one clause have no machine-readable
                        # time attribution. The reader gets the full clause.
                        if count != 1 or speaker not in line:
                            continue
                        if re.search(r'[“"]\s*' + re.escape(event["text"].strip()) + r'\s*[”"]', line):
                            raise ValueError(f"{where} 续声行不重复印出整句英文")
                        stop = re.findall(r"(?:至|到)段内\s*(\d+(?:\.\d+)?)\s*秒", line)
                        if len(stop) == 1 and not same_time(Decimal(stop[0]), event["end"]):
                            if (event["end"] > shot["end"] and same_time(Decimal(stop[0]), shot["end"])
                                    and re.search(r"下[一个]?镜|继续|未完", line)):
                                continue
                            raise ValueError(f"{where} 续声截止与冻结播放行不符")


def _review_assets(sid, lines, assets, shots, run, files):
    """A valid number refers to a verified image, not an arbitrary named path."""
    from docx.image.image import Image
    uses = {}
    for line in lines:
        for token in _IMAGE.findall(line["text"]):
            uses.setdefault(token, []).append(line)
    for row in _rows(assets, "assets"):
        token = _word(row, "id")
        where = f"{sid} 参考图 {token}"
        occurrences = uses.pop(token, [])
        quote = _word(row, "quote")
        if (not occurrences or token not in _IMAGE.findall(quote)
                or not any(quote in line["text"] for line in occurrences)):
            raise ValueError(f"{where} 重复或缺少完整图号的本段引文")
        _word(row, "role")
        scope = row.get("shots")
        if (not isinstance(scope, list) or not scope or any(not isinstance(k, str) or k not in shots for k in scope)
                or len(set(scope)) != len(scope)
                or any(line["shot"] and line["shot"] not in scope for line in occurrences)):
            raise ValueError(f"{where} 须逐一列出本段中实际适用的镜号")
        _word(row, "decision")
        path = _word(row, "path")
        if run is None or path.replace("\\", "/").startswith("//"):
            raise ValueError(f"{where} 缺少本次工作目录中的实际图片")
        root = Path(run).resolve()
        target = (root / path).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            raise ValueError(f"{where} 文件不存在或不在本批目录内")
        data = target.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if row.get("sha256") != digest or (token in files and files[token]["sha256"] != digest):
            raise ValueError(f"{where} 图片指纹不符或同一图号跨段换图")
        try:
            img = Image.from_blob(data)
            if not (img.px_width > 0 and img.px_height > 0):
                raise ValueError("尺寸无效")
        except Exception as exc:
            raise ValueError(f"{where} 无法读取图片，请换用可核对的实际图或取消引用") from exc
        files[token] = dict(path=target.relative_to(root).as_posix(), sha256=digest)
    if uses:
        raise ValueError(f"{sid} 请逐项核对实际使用的参考图 {sorted(uses)}")


def _visibility_index(cut, passages, records, run):
    ranks, pictures, history = {}, {}, {}
    for ep in cut["timeline"]["episodes"]:
        for seg in ep["segments"]:
            for shot in seg["shots"]:
                ranks[shot["id"]] = len(ranks)
            for row in passages[seg["id"]]:
                if row["shot"] and re.match(rf"^(?:{VIEW['LABELS']['picture']})[\s：:]+", row["text"]):
                    pictures.setdefault(row["shot"], set()).add(row["text"])
    for a in cut["actions"]:
        for c in a["changes"]:
            key = tuple(c[f] for f in ("scope","entity","field"))
            history.setdefault(key, []).append((ranks[a["shot"]], ranks[a["end_shot"]], c["before"], c["after"]))

    def hidden_basis(row):
        nonlocal records
        if not records and run is not None:
            io = run_path(str(Path(__file__).with_name("workflow_io.py")))
            state = io["load"](io["state_path"](run))
            src = io["run_file"](run, state["input"]["copy"])
            if io["sha"](src) != state["input"]["sha256"]:
                raise ValueError("原稿副本已变化")
            records = io["inspect"](src)["records"]
        source, quote = _word(row, "source"), _word(row, "source_quote")
        if not any(r["location"] == source and quote in r["text"] for r in records):
            raise ValueError(f"隐藏状态缺少原稿依据 {source}")

    def check(row, key, edge_text, boundary):
        edge, scope, entity, field = key
        value = _word(row, "value")
        label = f"首尾状态 {scope}/{entity}/{field} {edge}"
        start, end, index = (ranks[shot] for shot in boundary)

        def confirm(item, text):
            if _word(item,"quote") != text:
                raise ValueError(f"{label} 请引完整状态陈述，不能截取词语")
            if entity not in text or item["value"] not in text:
                _word(item,"equivalence")

        def picture(item):
            shot = _word(item, "shot")
            _word(item,"reason")
            text = _word(item, "quote")
            if text not in pictures.get(shot, ()):
                raise ValueError(f"{label} {shot} 缺少该镜可见栏完整原句")
            confirm(item, text)
            return ranks[shot]

        if "shot" in row:
            position = picture(row)
            if ((edge == "opening" and not start <= position <= index)
                    or (edge == "closing" and position < index)):
                raise ValueError(f"{label} 可见证据与变化时点相反")
        elif "source" in row or "source_quote" in row:
            _word(row,"reason")
            if "quote" in row or row.get("reappearances"):
                raise ValueError(f"{label} 有可见处请按镜号取证")
            hidden_basis(row)
            return
        else:
            confirm(row, edge_text)
            position = start if edge == "opening" else end
        chain = history[scope, entity, field]
        if position < index and any(position < b < index and after != value for _,b,_,after in chain):
            raise ValueError(f"{label} 起镜可见证据跨越已改变的状态")
        if position > index and any(index < b < position and after != value for _,b,_,after in chain):
            raise ValueError(f"{label} 再次可见之前已有其他变化，须按实际时点重核")
        for again in _rows(row.get("reappearances", []), "reappearances"):
            value = _word(again,"value")
            current = picture(again)
            if current <= position:
                raise ValueError(f"{label} 重现镜号应按真实顺序向后")
            # A change within the same shot admits both the before and after
            # image. The exact instant and any in-progress state need reading.
            prior = [a for a in chain if a[1] < current]
            allowed = {prior[-1][3] if prior else chain[0][2]}
            for start,end,before,after in chain:
                if start <= current <= end:
                    allowed.add(before)
                    if current == end:
                        allowed.add(after)
            if value not in allowed:
                raise ValueError(f"{label} {again['shot']} 重现状态与相应时点不符")
            position = current
    return check



def _review_edges(cut, body, review, *, passages=None, records=(), run=None):
    blocks = _segment_text(body)
    reviews = {r["segment"]:r for r in review["segment_reviews"]}
    expected = {seg["id"]:seg for ep in cut["timeline"]["episodes"] for seg in ep["segments"]}
    if set(blocks) != set(expected) or set(reviews) != set(expected):
        raise ValueError("段首段尾对照与时间线不一致")
    # Where a state changes in this segment, pin the first before/last after.
    # A spanning action has no implicit intermediate state.
    belongs = {shot["id"]:sid for sid, seg in expected.items() for shot in seg["shots"]}
    states = {sid:{} for sid in expected}
    modern = _new_review(cut)
    files, boundaries = {}, {}
    if modern:
        check_visibility = _visibility_index(cut, passages, records, run)
    for action in cut["actions"]:
        first, last = belongs[action["shot"]], belongs[action["end_shot"]]
        for change in action["changes"]:
            k = tuple(change[f] for f in ("scope", "entity", "field"))
            states[first].setdefault(("opening", *k), change["before"])
            states[last]["closing", *k] = change["after"]
            boundaries.setdefault((first, "opening", *k), action["shot"])
            boundaries[last, "closing", *k] = action["end_shot"]
    count = 0
    for sid, lines in blocks.items():
        row = reviews[sid]
        positions = [i for i,line in enumerate(lines) if re.match(r"^M\d+\s*[|｜]",line)]
        if not positions:
            raise ValueError(f"{sid} 缺少独立镜号")
        texts = {}
        for edge, name in (("opening","首帧"),("closing","段尾承接")):
            matches = [(i, m[1]) for i,line in enumerate(lines)
                       if (m := re.fullmatch(name + r"[\s：:]+(.+)", line))]
            if len(matches) != 1:
                raise ValueError(f"{sid} 须有一条独立的{name}说明")
            i, text = matches[0]
            if ((edge == "opening" and i >= positions[0]) or
                    (edge == "closing" and (i <= positions[-1] or any(
                        re.match(r"^(?:切出画面|主体动作|实际播放)[\s：:]", t) for t in lines[i+1:])))):
                raise ValueError(f"{sid} {name}位置有误")
            if _word(row, edge) not in text:
                raise ValueError(f"{sid} {name}短引不在实际正文")
            if modern and row[edge] != text:
                raise ValueError(f"{sid} {name}须核对完整陈述")
            texts[edge] = text
        pending = states[sid].copy()
        for r in _rows(row.get("states", []), "states"):
            key = tuple(_word(r,f) for f in ("edge","scope","entity","field"))
            if (pending.pop(key, None) != _word(r, "value")
                    or (not modern and _word(r,"quote") not in texts[key[0]])):
                raise ValueError(f"{sid} 首尾状态或短引与定稿不符 {key}")
            if modern:
                shots = expected[sid]["shots"]
                check_visibility(r, key, texts[key[0]],
                                 (shots[0]["id"], shots[-1]["id"], boundaries[(sid, *key)]))
            count += 1
        if pending:
            raise ValueError(f"{sid} 未核对已登记的首尾状态 {list(pending)}")
        # No invented reference assets. When present, check local key bindings.
        if modern:
            _review_assets(sid, passages[sid], row.get("assets", []),
                           {s["id"] for s in expected[sid]["shots"]}, run, files)
            continue
        needed = set(re.findall(r"@图片\d+", "\n".join(lines)))
        used = set()
        for asset in _rows(row.get("assets", []), "assets"):
            name = _word(asset, "id")
            quote = _word(asset, "quote")
            _word(asset, "role")
            if name in used or name not in quote or not any(quote in text for text in lines):
                raise ValueError(f"{sid} 图片引用重复或没有正文证据 {name}")
            used.add(name)
        if needed != used:
            raise ValueError(f"{sid} 请逐项核对实际使用的参考图 {sorted(needed ^ used)}")
    result = dict(segments=len(blocks), state_edges=count)
    if files:
        result["assets"] = files
    return result


def production_review(cut, records, body, stage, review, *, run=None):
    modern = _new_review(cut)
    passages = _body_passages(body) if modern else None
    if modern:
        _validate_passages(passages, stage)
        _check_continuations(cut, passages)
    hints = review_flags(cut, records if stage == 2 else (), body)
    if stage == 2 and review_flags(cut, records) != cut["review_flags"]:
        raise ValueError("原稿与定稿复读线索不一致")
    remaining = set(hints)
    for item in _rows(review.get("continuity_checks", []), "continuity_checks"):
        key = _word(item, "key")
        if key not in remaining:
            raise ValueError(f"复读位置重复或已变化 {key}")
        remaining.remove(key)
        _word(item, "decision")
        # New locations and wording must be reread after a revision.
        if item.get("evidence") != hints[key]:
            raise ValueError(f"{key} 复读依据发生变化，请按当前原文或成稿重新核对")
        if modern:
            _word(item, "issue")
            _word(item, "result")
            if _word(item, "quote") not in {row["text"] for row in hints[key]["lines"]}:
                raise ValueError(f"{key} 复读意见须对应本处完整陈述")
    if remaining:
        raise ValueError(f"请按 verify_delivery.py --flags 复读并填写 continuity_checks {sorted(remaining)[:8]}")
    result = dict(reviewed=len(hints), actions=len(cut["actions"]), estimates=cut["warnings"])
    if stage == 3:
        result.update(_review_edges(cut, body, review, passages=passages, records=records, run=run))
    return result


def main():
    workflow = run_path(str(Path(__file__).with_name("workflow_io.py")))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--stage", type=int, choices=(2, 3), required=True)
    parser.add_argument("--flags", action="store_true", help="列出当前成稿的复读位置与依据")
    args = parser.parse_args()
    base = args.run / "deliverables" / workflow["NAMES"][args.stage]
    body = workflow["plain"](base.with_suffix(".txt"))
    if workflow["plain"](base.with_suffix(".docx")) != body:
        raise ValueError(f"Word 和 TXT 正文不一致 {base.name}")
    timeline = workflow["load"](args.run / "work" / f"timeline-stage{args.stage}.json")
    checks = check_printed(body, timeline, args.stage)
    if args.flags:
        state = workflow["current"](args.run)
        if state.get("directing_version") != 4 or not state.get("final_cut"):
            raise ValueError("此入口须有契约 4 的 final-cut")
        cut = workflow["load"](args.run / state["final_cut"]["path"])
        if cut["timeline"] != timeline:
            raise ValueError("成稿与定稿的时间线不同")
        if _new_review(cut):
            passages = _body_passages(body)
            _validate_passages(passages, args.stage)
            _check_continuations(cut, passages)
        source = workflow["inspect"](args.run / state["input"]["copy"])["records"] if args.stage == 2 else ()
        checks["flags"] = review_flags(cut, source, body)
    print(json.dumps(checks, ensure_ascii=False))


if __name__ == "__main__":
    main()
