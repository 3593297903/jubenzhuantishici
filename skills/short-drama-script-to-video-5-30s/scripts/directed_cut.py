"""Number authored members in narrative order, then pack their existing performances."""
from decimal import Decimal
from itertools import groupby
from pathlib import Path
import re
from runpy import run_path


PACK = run_path(str(Path(__file__).with_name("pack_shots.py")))
VIEW = run_path(str(Path(__file__).with_name("viewing.py")))
FIELDS = ("framing", "position", "composition", "movement", "action", "expression",
          "environment", "sound", "light", "visible")


def word(row, key):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"组内手稿缺少 {key}")
    return value


def group_sequence(plan):
    return [(scene, group) for scene in plan["scenes"] for group in scene["groups"]]


def membership(plan, manuscript, version=1):
    """The planned viewing steps may span several shots or play together in one shot."""
    sequence = group_sequence(plan)
    authored = manuscript.get("groups")
    if not isinstance(authored, list) or [g["id"] for g in authored] != [g["id"] for _, g in sequence]:
        raise ValueError("手稿的组号、组界或次序与预先登记的剧情组不符")
    projection = []
    for (scene, planned), group in zip(sequence, authored):
        if group.keys() != {"id", "shots"} or not isinstance(group["shots"], list) or not group["shots"]:
            raise ValueError(f"剧情组缺少按顺序写下的成员镜 {group['id']}")
        proofs = VIEW["match_members"](planned, group["shots"]) if version in (2, 3) else None
        keys = set()
        last = 0
        for index, member in enumerate(group["shots"]):
            key = word(member, "key")
            if key in keys or re.fullmatch(r"M\d+", key, re.I):
                raise ValueError(f"组内镜头代号重复或占用了全剧镜号 {group['id']}/{key}")
            keys.add(key)
            step = proofs[index]["through"] if proofs is not None else member.get("through")
            if type(step) is not int or not max(1, last) <= step <= len(planned["attention"]):
                raise ValueError(f"组内镜头的观看顺序有误 {group['id']}/{key}")
            last = step
            word(member, "cut_on")
            projection.append({"scene": scene["id"], "group": group["id"], "member": key,
                               "shot": f"M{len(projection) + 1:03d}"})
            if proofs is not None:
                projection[-1].update(proofs[index])
        if last != len(planned["attention"]):
            raise ValueError(f"剧情组尚未演到预定的结果 {group['id']}")
    return projection


def change_history(old_plan, new_plan, changes, old_members=None, new_members=None):
    """A deliberate regroup/split/merge is traceable even when global shot numbers move."""
    def signatures(plan, members):
        result = {}
        if members is not None:
            keys = {g["id"]: [s["key"] for s in g["shots"]] for g in members["groups"]}
        for scene, group in group_sequence(plan):
            result[group["id"]] = (scene["id"], scene["episode"], group,
                                    keys[group["id"]] if members is not None else None)
        return result
    old = signatures(old_plan, old_members)
    new = signatures(new_plan, new_members)
    # Inserting a new group must not count as moving every group that follows it.
    old_common = [key for key in old if key in new]
    new_common = [key for key in new if key in old]
    reordered = {key for before, after in zip(old_common, new_common) if before != after for key in (before, after)}
    changed = {key for key in old.keys() | new.keys() if old.get(key) != new.get(key)} | reordered
    seen_before, seen_after = set(), set()
    if not isinstance(changes, list):
        raise ValueError("组界改动应逐项登记")
    for row in changes:
        before, after = row.get("before"), row.get("after")
        word(row, "reason")
        for ids, catalog, seen in ((before, old, seen_before), (after, new, seen_after)):
            if not isinstance(ids, list) or any(not isinstance(g, str) or g not in catalog or g in seen for g in ids) or len(set(ids)) != len(ids):
                raise ValueError("组界改动引用未知或重复的组号")
            seen.update(ids)
        if not before and not after:
            raise ValueError("组界改动缺少前后对应")
    if (changed & old.keys()) - seen_before or (changed & new.keys()) - seen_after:
        raise ValueError("重划组界、拆合成员镜或改变组序须记录前后组号和理由")


def voice_clock(value):
    if type(value) not in (int, float):
        raise ValueError(f"发声位置须为有限秒数 {value}")
    clock = Decimal(str(value))
    if not clock.is_finite():
        raise ValueError("发声位置不是有限秒数")
    return clock


def shot_events(member, start, length, ledger):
    for cue in member.get("playback", []):
        voice = ledger.get(cue.get("id"))
        if voice is None or cue.keys() - {"id", "start", "end", "text"}:
            raise ValueError(f"未知话音或播放字段 {cue}")
        a, b = voice_clock(cue["start"]), voice_clock(cue["end"])
        if not 0 <= a < length or b <= a:
            raise ValueError(f"话音起点须在本镜内，结束须晚于起点 {voice['id']}")
        text = cue.get("text", voice["text"])
        if not isinstance(text, str) or not text:
            raise ValueError(f"播放片段为空 {voice['id']}")
        yield {"id": voice["id"], "speaker": voice["speaker"], "kind": voice["kind"],
               "text": text, "start": start + a, "end": start + b}


def compile_cut(plan, manuscript, voices, version=1):
    if version not in (1, 2, 3):
        raise ValueError("未知的导演契约版本")
    projection = membership(plan, manuscript, version)
    if version == 3:
        VIEW["check_edits"](plan, projection)
    ids = iter(row["shot"] for row in projection)
    order, groups, performances, clocks, events = [], [], {}, {}, []
    offset = Decimal(0)
    ledger = {v["id"]: v for v in voices}
    for (scene, expected), group in zip(group_sequence(plan), manuscript["groups"]):
        if not order or order[-1]["id"] != scene["episode"]:
            order.append({"id": scene["episode"], "shots": []})
        start = offset
        shots = []
        for member in group["shots"]:
            sid = next(ids)
            progress_field = "shows" if version in (2, 3) else "through"
            if member.keys() - {*FIELDS, "key", "duration", progress_field, "cut_on", "playback", "break_after"}:
                raise ValueError(f"{expected['id']} 请从组内手稿编镜，不能传入已有镜号、时码或未知字段")
            length = PACK["seconds"](member["duration"])
            fields = {field: word(member, field) for field in FIELDS}
            shot = dict(fields, id=sid, cut_on=member["cut_on"], start=float(offset - start),
                        end=float(offset + length - start), voice_refs=[])
            performances[sid] = shot
            clocks[sid] = (offset, length)
            events.extend(shot_events(member, offset, length, ledger))
            shots.append(shot)
            item = {"id": sid, "duration": float(length)}
            if "break_after" in member:
                item["break_after"] = word(member, "break_after")
            order[-1]["shots"].append(item)
            offset += length
        groups.append({"id": expected["id"], "members": [m["key"] for m in group["shots"]],
                       "duration": float(offset - start), "shots": shots})
    if any(e["end"] > offset for e in events) or [e["start"] for e in events] != sorted(e["start"] for e in events):
        raise ValueError("声轨超出全剧或播放次序与手稿不符")
    if version in (2, 3):
        VIEW["voice_landings"](plan, projection, clocks, events, mark=version == 3)
    order = {"episodes": order}
    schedule = PACK["pack"](order)
    episodes = []
    segment_count = event_index = 0
    breaks = {s["id"]: s["break_after"] for ep in order["episodes"] for s in ep["shots"] if "break_after" in s}
    for source in schedule["episodes"]:
        elapsed = Decimal(0)
        part = None
        for block in source["segments"]:
            length = Decimal(str(block["duration"]))
            if part is None or elapsed + length > 90:
                part = {"id": f"P{len(episodes) + 1:03d}", "source_episode": source["id"], "segments": []}
                episodes.append(part)
                elapsed = Decimal(0)
            segment_count += 1
            first = clocks[block["shots"][0]][0]
            playback = []
            while event_index < len(events) and events[event_index]["start"] < first + length:
                event = events[event_index]
                if event["end"] > first + length:
                    raise ValueError(f"{event['id']} 跨生成段：按实际说到的英文在全剧第 {first + length} 秒分写两段，保留拼接空格")
                playback.append(dict(event, start=float(event["start"] - first), end=float(event["end"] - first)))
                event_index += 1
            shots = []
            for sid in block["shots"]:
                onset, duration = clocks[sid]
                a, b = onset - first, onset + duration - first
                shot = performances[sid]
                shot["voice_refs"] = list(dict.fromkeys(e["id"] for e in playback
                                               if Decimal(str(e["start"])) < b and Decimal(str(e["end"])) > a))
                shots.append(dict(shot, start=float(a), end=float(b)))
            part["segments"].append({"id": f"S{segment_count:03d}", "episode_start": float(elapsed),
                                     "duration": float(length), "shots": shots, "voices": playback})
            elapsed += length
    timeline = {"episodes": episodes, "story_breaks": breaks}
    director = {"membership_version": version, "groups": groups,
                "voices": [dict(e, start=float(e["start"]), end=float(e["end"])) for e in events]}
    by_group = {gid: list(rows) for gid, rows in groupby(projection, key=lambda row: row["group"])}
    scenes = []
    rank = {r["shot"]: i for i, r in enumerate(projection)}
    owner_index = {g["id"]: i for i, scene in enumerate(plan["scenes"]) for g in scene["groups"]}
    for i, scene in enumerate(plan["scenes"]):
        gids = [g["id"] for g in scene["groups"]]
        scene_shots = [r["shot"] for gid in gids for r in by_group[gid]]
        if "shared_group" in scene:
            gid = scene["shared_group"]
            boundary = -1 if owner_index[gid] < i else 0
            scene_shots.append(by_group[gid][boundary]["shot"])
        scenes.append({"id": scene["id"], "source": scene["source"], "intent": scene["staging"],
                       "first_shot": min(scene_shots, key=rank.get), "last_shot": max(scene_shots, key=rank.get)})
    return {"projection": projection, "scenes": scenes, "timeline": timeline, "order": order, "director": director}
