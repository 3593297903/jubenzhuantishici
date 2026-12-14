"""Compare authored shot groups to their assembled 5–30 second timeline.

Usage: python verify_shot_groups.py director-groups.json timeline-stage2.json
Each group contains local start/end seconds and the original shot dictionaries.
The optional voices array uses absolute program coordinates. The timeline uses
segment-local coordinates, as in workflow_io.check_timeline.
"""
import argparse
import json
from decimal import Decimal
from pathlib import Path
from runpy import run_path

def ticks(seconds):
    return Decimal(str(seconds))

def shot_rows(blocks):
    offset = Decimal(0)
    for block in blocks:
        cursor = Decimal(0)
        for shot in block["shots"]:
            start, end = ticks(shot["start"]), ticks(shot["end"])
            if start != cursor or end <= start:
                raise ValueError(f"{shot['id']} has a gap, overlap or nonpositive length")
            fields = {key: value for key, value in shot.items() if key not in ("start", "end")}
            yield (offset + start, offset + end, fields)
            cursor = end
        duration = ticks(block["duration"])
        if not cursor or cursor != duration:
            raise ValueError(f"{block['id']} has inconsistent duration")
        offset += duration

def continuous_phases(rows):
    """A segment boundary alone does not change a shot with identical production fields."""
    phases = []
    for start, end, fields in rows:
        if phases and phases[-1][1] == start and phases[-1][2] == fields:
            phases[-1] = (phases[-1][0], end, fields)
        else:
            phases.append((start, end, fields))
    return phases

def absolute_voices(segments):
    offset = Decimal(0)
    for seg in segments:
        for event in seg["voices"]:
            voice = dict(event)
            voice["start"] = offset + ticks(voice["start"])
            voice["end"] = offset + ticks(voice["end"])
            yield voice
        offset += ticks(seg["duration"])

def joined_voices(events):
    """Remove packaging cuts from a continuous utterance without changing its text or clock."""
    result = []
    for event in events:
        voice = dict(event, start=ticks(event['start']), end=ticks(event['end']))
        if voice['end'] <= voice['start']:
            raise ValueError('Nonpositive voice playback')
        if result and result[-1]['id'] == voice['id'] and result[-1]['end'] == voice['start']:
            fields = set(voice) | set(result[-1])
            if all(result[-1].get(k) == voice.get(k) for k in fields - {'start', 'end', 'text'}):
                result[-1]['end'] = voice['end']
                result[-1]['text'] += voice['text']
                continue
        result.append(voice)
    return result

def verify(director, timeline, cut=None):
    if cut is not None:
        compiler = run_path(str(Path(__file__).with_name("directed_cut.py")))
        authored = compiler["compile_cut"](cut["plan"], cut["manuscript"], cut["voices"], cut.get("directing_version", 1))
        if authored["projection"] != cut["projection"] or director != authored["director"]:
            raise ValueError("剧情组、组内成员、镜序、声画或来源与封存手稿不符")
        if cut.get("directing_version") == 4:
            if (cut.get("actions") != authored["actions"] or cut.get("warnings") != authored["warnings"]
                    or cut.get("timeline") != authored["timeline"]):
                raise ValueError("封存的动作、时序或段界与重编结果不符")
        if timeline != authored["timeline"]:
            raise ValueError("时间线与封存的组内手稿不符")
    elif director.get("membership_version") or "packing" in timeline:
        raise ValueError("新批次须用 --cut 提供已经封存的组内手稿")
    segments = [seg for ep in timeline["episodes"] for seg in ep["segments"]]
    for seg in segments:
        if not 5 <= ticks(seg["duration"]) <= 30:
            raise ValueError(f"{seg['id']} is outside the 5–30 second interval")
    expected = continuous_phases(shot_rows(director["groups"]))
    printed_rows = list(shot_rows(segments))
    actual = continuous_phases(printed_rows)
    if len(expected) != len(actual):
        raise ValueError(f"Shot phases changed from {len(expected)} to {len(actual)}")
    for original, merged in zip(expected, actual):
        if original != merged:
            raise ValueError(f"{original[2]['id']} changed order, timing, or production fields")
    if "voices" in director:
        if joined_voices(director['voices']) != joined_voices(absolute_voices(segments)):
            raise ValueError("Voice playback or its position changed")
    return {"groups": len(director["groups"]), "shots": len({fields["id"] for _, _, fields in actual}),
            "shot_phases": len(printed_rows), "segments": len(segments),
            "seconds": float(actual[-1][1]) if actual else 0,
            "voice_fragments_checked": len(director.get("voices", []))}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("groups", type=Path)
    parser.add_argument("timeline", type=Path)
    parser.add_argument("--cut", type=Path, help="该批状态中 first_cut 或 final_cut 指向的封存手稿")
    args = parser.parse_args()
    def load(path):
        return json.loads(path.read_text(encoding="utf-8-sig"))
    print(json.dumps(verify(load(args.groups), load(args.timeline), load(args.cut) if args.cut else None), ensure_ascii=False))
