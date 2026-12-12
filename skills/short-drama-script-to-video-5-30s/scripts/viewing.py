"""Validate the authored viewing moments and the two readings of a first cut."""
from collections import defaultdict
import re


PICTURE = {"framing", "position", "composition", "movement", "action", "expression",
           "environment", "light", "visible", "cut_on"}
FIELDS = {"picture": PICTURE, "sound": {"sound"}}
# These labels belong to the printed shot, never to the segment setup or director's notes.
LABELS = {
    "picture": r"景别|机位|构图(?:与环境)?|运镜|摄影|动作|主体动作|表情(?:与(?:身体)?反应)?|表演|身体反应|可见(?:画面|信息)|画内变化|环境(?:细节)?|光影(?:与特效)?|光效|镜末|切出画面",
    "sound": r"声音(?:及接续)?|现场声|声源|原声接续|声画接续|实际播放|原声",
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def word(row, key):
    value = row.get(key)
    require(isinstance(value, str) and value.strip(), f"观看记录缺少 {key}")
    return value


def rows(obj, key):
    items = obj.get(key)
    require(isinstance(items, list) and all(isinstance(r, dict) for r in items),
            f"{key} 应为记录数组")
    return items


def moments(plan, spans, lines, ranks, assigned, voices, cite, *, version=2):
    """Group ids and points have already been checked against the full original."""
    ledger = {v["id"]: v for v in voices}
    seen = set()
    carried = defaultdict(set)
    editorial = {"edit", "reason"} if version == 3 else set()
    for scene in plan["scenes"]:
        if version == 3:
            for point in scene["points"]:
                word(point, "trigger")
        for group in scene["groups"]:
            steps = rows(group, "attention")
            require(steps, f"{group['id']} 缺少观看时刻")
            for index, item in enumerate(steps):
                mid = word(item, "id")
                require(mid not in seen and not item.keys() - editorial - {
                    "id", "point", "basis", "trigger", "subject", "change", "channel", "voice"
                }, f"观看时刻重复或字段无效 {mid}")
                seen.add(mid)
                if version == 3:
                    choices = {"start"} if index == 0 else {"cut", "hold", "shift"}
                    require(word(item, "edit") in choices, f"首个时刻写 start，后续明确切、留或镜内交接 {mid}")
                    word(item, "reason")
                for key in ("trigger", "subject", "change"):
                    word(item, key)
                require(word(item, "channel") in FIELDS, f"观看证据类别无效 {mid}")
                require(("point" in item) != ("basis" in item), f"{mid} 须引用原文事项或原文短引")
                if "point" in item:
                    require(group["id"] in assigned.get(word(item, "point"), ()), f"原文事项未归入本组 {mid}")
                    carried[item["point"]].add(group["id"])
                else:
                    require(any(ranks[s] in spans[scene["id"]] for s in cite(item, lines)), f"原文引文不属于本场 {mid}")
                if "voice" in item:
                    v = item["voice"]
                    require(isinstance(v, dict) and not v.keys() - {"id", "phrase", "relation"}, f"话音锚点格式无效 {mid}")
                    require(word(v, "id") in ledger and word(v, "phrase") in ledger[v["id"]]["text"],
                            f"触发词不在已核准的英文话音中 {mid}")
                    require(v.get("relation", "during") in ("during", "before", "after"), f"话音先后无效 {mid}")
    if version == 3:
        missing = [pid for pid, groups in assigned.items() if groups != carried[pid]]
        require(not missing, f"原稿事项未在承载它的组里落到观看时刻 {missing[:8]}")


def match_members(group, members):
    """Return individual member proofs and the progress derived from their first appearances."""
    steps = {step["id"]: step for step in group["attention"]}
    order = list(steps)
    seen = set()
    projection = []
    for member in members:
        require("through" not in member, "新批次的 through 由 shows 推得")
        shown = rows(member, "shows")
        require(shown, f"{member['key']} 缺少镜内观看依据")
        local = set()
        cited_changes = {}
        for proof in shown:
            mid = word(proof, "moment")
            require(set(proof) == {"moment", "field", "quote"} and mid in steps and mid not in local,
                    f"镜内观看时刻重复或不属于本组 {mid}")
            local.add(mid)
            field = word(proof, "field")
            step, quote = steps[mid], word(proof, "quote")
            require(field in FIELDS[step["channel"]] and quote in word(member, field),
                    f"{mid} 须引用本镜对应的画面或声音字段")
            change = (step["subject"], step["change"])
            require(cited_changes.setdefault((step["channel"], quote), change) == change,
                    f"{member['key']} 的不同观看变化须分别指认镜内文字 {mid}")
        # Several simultaneous discoveries can share a frame in either written order.
        seen.update(local)
        require(seen == set(order[:len(seen)]), f"{group['id']} 提前跳过了尚未呈现的组内时刻")
        projection.append({"through": len(seen), "shows": shown})
    require(len(seen) == len(steps), f"{group['id']} 仍有观看时刻没有落镜")
    return projection


def check_edits(plan, projection):
    at = defaultdict(list)
    for i, row in enumerate(projection):
        for proof in row["shows"]:
            at[proof["moment"]].append(i)
    pictures = defaultdict(list)
    for scene in plan["scenes"]:
        for group in scene["groups"]:
            steps = group["attention"]
            for i, step in enumerate(steps):
                mid = step["id"]
                if step.get("point") and step["channel"] == "picture":
                    pictures[step["point"]].append(mid)
                if i == 0:
                    continue
                previous = at[steps[i-1]["id"]]
                first = at[mid][0]
                if step["edit"] == "cut":
                    require(first - 1 in previous, f"计划的切点须在相邻两镜实际发生 {mid}")
                else:
                    require(first in previous, f"计划留镜或镜内交接的两个时刻须在同一镜 {mid}")
    for scene in plan["scenes"]:
        for point in scene["points"]:
            view = point.get("view")
            if not view:
                continue
            ids = pictures[point["id"]]
            require(len(ids) >= 2, f"原稿指定拍法的两端需要分别可见 {point['id']}")
            if view == "same_shot":
                require(set.intersection(*(set(at[mid]) for mid in ids)),
                        f"原稿指定同时看清的变化须在同一镜 {point['id']}")
            else:
                # Each side may contain several simultaneous details.
                for boundary in range(1, len(ids)):
                    arrival = at[ids[boundary]][0]
                    if (all(arrival - 1 in at[mid] for mid in ids[:boundary]) and
                            all(at[mid][0] == arrival for mid in ids[boundary:])):
                        break
                else:
                    raise ValueError(f"原稿指定的直接切换须在相邻两镜 {point['id']}")


def voice_landings(plan, projection, clocks, events, *, mark=False):
    """Only align to the authored speech fragment. No word-level timestamps are invented."""
    windows = defaultdict(list)
    eligible = defaultdict(set)
    for row in projection:
        start, duration = clocks[row["shot"]]
        for proof in row["shows"]:
            windows[proof["moment"]].append((row["shot"], start, start + duration))
    by_voice = defaultdict(list)
    for event in events:
        by_voice[event["id"]].append(event)
    for scene in plan["scenes"]:
        for group in scene["groups"]:
            for step in group["attention"]:
                if "voice" not in step:
                    continue
                v = step["voice"]
                parts = by_voice[v["id"]]
                text = "".join(e["text"] for e in parts)
                phrase = v["phrase"]
                intervals, offset = [], 0
                for e in parts:
                    intervals.append((offset, offset + len(e["text"]), e))
                    offset += len(e["text"])
                valid = set()
                for match in re.finditer(re.escape(phrase), text):
                    hit = [e for a, b, e in intervals if a < match.end() and b > match.start()]
                    begin, end = hit[0]["start"], hit[-1]["end"]
                    spans = windows[step["id"]]
                    relation = v.get("relation", "during")
                    if relation == "before":
                        valid.update(sid for sid, a, b in spans if a < begin)
                    elif relation == "after":
                        valid.update(sid for sid, a, b in spans if b > end)
                    else:
                        valid.update(sid for sid, a, b in spans if a < end and b > begin)
                require(valid, f"{step['id']} 的观看镜与英文触发片段的声窗不相符")
                if mark:
                    for sid in valid:
                        eligible[sid].add(step["id"])
    if mark:
        for row in projection:
            row["voice_cues"] = sorted(eligible[row["shot"]])


def source_notes(notes, records, inventory):
    require(set(notes) <= {"scenes", "context_ranges"}, "原稿观察只含原场、原文位置与观察")
    inventory(notes, records)
    require(all(s["points"] for s in notes["scenes"]), "每个原场写出观察，过场可只写一次交接")


def shot_index(cut):
    result = {}
    for ep in cut["timeline"]["episodes"]:
        for seg in ep["segments"]:
            for shot in seg["shots"]:
                audio = [e["text"] for e in seg["voices"] if shot["start"] <= e["start"] < shot["end"]]
                result[shot["id"]] = dict(shot, playback=audio)
    return result


def in_scene(sid, scene, ranks):
    return sid in ranks and ranks[scene["first_shot"]] <= ranks[sid] <= ranks[scene["last_shot"]]


def first_proof(row, shots, channel=None):
    sid, field, quote = (word(row, k) for k in ("shot", "field", "quote"))
    if field == "playback":
        require(channel in (None, "sound") and sid in shots and any(quote in text for text in shots[sid][field]),
                f"首排原声短引不在起声镜 {sid}")
        return sid
    allowed = FIELDS[channel] if channel else PICTURE | {"sound"}
    require(sid in shots and field in allowed and quote in shots[sid][field],
            f"首排依据不在指定镜内的声画字段 {sid}")
    return sid


def screen_notes(notes, cut):
    require(set(notes) == {"scenes"}, "首排观感只含读者稿的逐场记录")
    items = rows(notes, "scenes")
    shots = shot_index(cut)
    ranks = {sid: i for i, sid in enumerate(shots)}
    require(len(items) == len(cut["scenes"]), "首排观感须覆盖读者稿的每个场次")
    for i, (row, scene) in enumerate(zip(items, cut["scenes"]), 1):
        require(set(row) == {"scene", "readback", "shot", "field", "quote"} and type(row["scene"]) is int
                and row["scene"] == i, f"请按读者稿的场序写观感 {i}")
        word(row, "readback")
        require(in_scene(first_proof(row, shots), scene, ranks), f"观感引用本场以外的镜 {i}")


def same_citation(a, b):
    return any(x["source"] == y["source"] and
               (x["quote"] in y["quote"] or y["quote"] in x["quote"]) for x in a for y in b)


def findings(review, source, cut, records, cite):
    """Bind every independent observation to a decision, allowing genuinely absent pictures."""
    observations = {p["id"]: p["basis"] for s in source["scenes"] for p in s["points"]}
    original = {r["location"]: r["text"] for r in records if r["text"].strip()}
    source_rank = {loc: i for i, loc in enumerate(original)}
    shots = shot_index(cut)
    ranks = {sid: i for i, sid in enumerate(shots)}
    scenes = {s["id"]: s for s in cut["scenes"]}
    strict = cut.get("directing_version") == 3
    points = {p["id"]: p for s in cut["plan"]["scenes"] for p in s["points"]}
    steps = {m["id"]: m for s in cut["plan"]["scenes"] for g in s["groups"] for m in g["attention"]}
    shows = {(r["shot"], p["moment"]): p for r in cut.get("projection", []) for p in r.get("shows", [])}
    cue_shots = {r["shot"]: r.get("voice_cues", []) for r in cut.get("projection", [])}
    addressed = set()
    seen, covered, anchors = set(), set(), {}
    for row in rows(review, "findings"):
        fid = word(row, "id")
        require(fid not in seen, f"同一读评编号出现两次 {fid}")
        seen.add(fid)
        word(row, "decision")
        channel = word(row, "channel")
        status = word(row, "status")
        require(channel in FIELDS and status in ("clear", "revise", "missing"), f"读评状态或依据类别无效 {fid}")
        if "observation" in row:
            oid = word(row, "observation")
            require(oid in observations and "basis" not in row, f"引用了未知或重复来源的原稿观察 {fid}")
            covered.add(oid)
            basis = observations[oid]
        else:
            cite(row, original)
            basis = row["basis"]
        locations = [v["source"] for v in basis]
        anchors[fid] = basis if strict else locations
        if strict:
            mid = row.get("moment")
            pid = row.get("point")
            if status == "clear":
                proof = shows.get((row.get("shot"), mid))
                require(proof and steps[mid]["channel"] == channel and proof["field"] == row.get("field")
                        and word(row, "quote") in proof["quote"], f"已拍清必须引用同一次观看时刻的镜内依据 {fid}")
                step = steps[mid]
                require("voice" not in step or mid in cue_shots[row["shot"]],
                        f"已拍清的引文镜早于或错过所指英文声窗 {fid}")
                require(pid is None or pid == step.get("point"), f"镜内观看时刻与所报事项不同 {fid}")
                pid = step.get("point")
                origin = points[pid]["basis"] if pid else step["basis"]
                require(same_citation(basis, origin), f"同场的其他原文不能证明本次触发 {fid}")
            if pid is not None:
                require(pid in points and same_citation(basis, points[pid]["basis"]), f"对读没有对应原稿事项 {fid}")
                addressed.add(pid)
        if status == "missing":
            require(not ({"shot", "field", "quote"} & row.keys()), f"完全漏拍的观察请只给原稿依据 {fid}")
            continue
        # A failed picture can be *reported* with an existing sound or speaker picture.
        sid = first_proof(row, shots, channel if status == "clear" else None)
        valid = any(in_scene(sid, scenes[s["id"]], ranks)
                    and any(source_rank[s["source"]] <= source_rank[p] <= source_rank[s.get("last_source", s["source"])]
                            for p in locations) for s in cut["plan"]["scenes"])
        require(valid, f"读评的原文与镜内依据不在同场 {fid}")
    require(covered == observations.keys(), f"仍有原稿观察未经对读 {sorted(observations.keys()-covered)}")
    if strict:
        require(addressed == points.keys(), f"首排原稿事项仍未逐项对读 {sorted(points.keys()-addressed)}")
    return anchors


def printed_field(line, channel, quote):
    if re.match(r"^(?:实际播放|原声)\s+\S+\s*[|｜]", line):
        cols = re.split(r"\s*[|｜]\s*", line, maxsplit=4)
        return channel == "sound" and len(cols) == 5 and quote in cols[-1].strip("“”")
    # Only split genuine production lines. A note or a quoted line cannot introduce a picture column.
    if not re.match(rf"^(?:{LABELS['picture']}|{LABELS['sound']})(?:[\s：:]+)", line):
        return False
    for part in re.split(r"[|｜]", line):
        field = re.match(rf"^(?:{LABELS[channel]})(?:[\s：:]+)(.+)$", part.strip())
        if field and quote in field[1]:
            return True
    return False


def printed(cut, review, shot_lines):
    """Trace each occurrence through its own printed picture/sound; allow declared rewording."""
    steps = {v["id"]: v for s in cut["plan"]["scenes"] for g in s["groups"] for v in g["attention"]}
    alternatives = {}
    for row in rows({"items": review.get("watch_phrasings", [])}, "items"):
        key = (word(row, "shot"), word(row, "moment"))
        require(key not in alternatives, f"镜内观看依据重复改写 {key}")
        alternatives[key] = word(row, "quote")
    by_shot = {key[2]: (key, lines) for key, lines in shot_lines.items()}
    result = {}
    for row in cut["projection"]:
        sid = row["shot"]
        require(sid in by_shot, f"成品缺少观看时刻的镜头 {sid}")
        key, lines = by_shot[sid]
        same_text = {}
        for proof in row["shows"]:
            mid = proof["moment"]
            channel = steps[mid]["channel"]
            quote = alternatives.pop((sid, mid), proof["quote"])
            require(any(printed_field(line, channel, quote) for line in lines),
                    f"{mid} 缺少本镜实际印出的{channel}依据 {sid}（可用 watch_phrasings 等义改写）")
            previous = same_text.setdefault((channel, quote), proof["quote"])
            require(previous == proof["quote"], f"{sid} 的不同观看时刻在成品中须分别指认 {mid}")
            result[(sid, mid)] = (key, channel, quote)
    require(not alternatives, f"有未归入镜头的观看依据改写 {list(alternatives)}")
    return result


def reread_groups(plan):
    """Editorial leads only. A simple transition can genuinely need just these two positions."""
    leads = []
    for scene in plan["scenes"]:
        for group in scene["groups"]:
            endpoints = {group["trigger"].strip(), group["payoff"].strip()}
            steps = group["attention"]
            if all(step["change"].strip() in endpoints for step in steps):
                leads.append(group["id"])
    return leads


def episode_readback(timeline, voices):
    """Hand the director concrete places to reread, including an intentionally held listener."""
    speaker = {v["id"]: v["speaker"] for v in voices}
    episodes = {}
    for production in timeline["episodes"]:
        episode = production["source_episode"]
        row = episodes.setdefault(episode, {"episode": episode, "shots": 0, "segments": 0,
                                            "multi_speaker_shots": 0, "longest_to_revisit": []})
        for segment in production["segments"]:
            row["segments"] += 1
            for shot in segment["shots"]:
                row["shots"] += 1
                cast = list(dict.fromkeys(speaker[v] for v in shot["voice_refs"]))
                if len(cast) > 1:
                    row["multi_speaker_shots"] += 1
                    row["longest_to_revisit"].append({"shot": shot["id"], "segment": segment["id"],
                        "seconds": round(shot["end"] - shot["start"], 3), "heard": cast})
    for row in episodes.values():
        row["longest_to_revisit"] = sorted(row["longest_to_revisit"], key=lambda s: -s["seconds"])[:3]
    return list(episodes.values())


def resolutions(cut, first_read, review, evidence, records):
    needed = {r["id"]: r for r in first_read["findings"] if r["status"] != "clear"}
    ranks = {r["location"]: i for i, r in enumerate(records)}
    spans = {s["id"]: (ranks[s["source"]], ranks[s.get("last_source", s["source"])]) for s in cut["plan"]["scenes"]}
    shot_ranks = {row["shot"]: i for i, row in enumerate(cut["projection"])}
    scenes = {s["id"]: s for s in cut["scenes"]}
    points = {p["id"]: p for s in cut["plan"]["scenes"] for p in s["points"]}
    moments_by_id = {m["id"]: m for s in cut["plan"]["scenes"] for g in s["groups"] for m in g["attention"]}
    cue_shots = {r["shot"]: r.get("voice_cues", []) for r in cut["projection"]}
    seen = set()
    for row in rows({"items": review.get("first_read_resolutions", [])}, "items"):
        fid = word(row, "finding")
        require(fid in needed and fid not in seen, f"二排读评处置重复或无对应问题 {fid}")
        seen.add(fid)
        word(row, "decision")
        sid, mid = word(row, "shot"), word(row, "moment")
        proof = evidence.get((sid, mid))
        require(proof and proof[1] == needed[fid]["channel"], f"读评未落在定稿的对应声画时刻 {fid}")
        scene = word(row, "scene")
        original = first_read["finding_basis"][fid]
        strict = cut.get("directing_version") == 3
        locations = [r["source"] for r in original] if strict else original
        require(scene in spans and in_scene(sid, scenes[scene], shot_ranks)
                and any(spans[scene][0] <= ranks[p] <= spans[scene][1] for p in locations),
                f"读评的回修位置不在相应原场 {fid}")
        if strict or needed[fid]["status"] == "missing":
            moment = moments_by_id[mid]
            basis = points[moment["point"]]["basis"] if "point" in moment else moment["basis"]
            if strict:
                require("voice" not in moment or mid in cue_shots.get(sid, []),
                        f"回修的引文镜错过触发该变化的英文声窗 {fid}")
                require(same_citation(original, basis) and
                        ("point" not in needed[fid] or needed[fid]["point"] == moment.get("point")),
                        f"回修须落到这次触发对应的原文和镜内变化 {fid}")
            else:
                require(set(locations).intersection(item["source"] for item in basis),
                    f"完全漏拍的原文尚未与二排观看时刻相连 {fid}")
    require(seen == needed.keys(), f"二排仍有未逐项处置的读评 {sorted(needed.keys()-seen)}")
    return len(seen)
