"""v0.4.0 integrated rehearsal checks. No production scripts or reference shots."""
from copy import deepcopy
from runpy import run_path
import unittest

from test_source_facts import example, step
from test_viewing import DIRECT, IO, SCRIPTS, VERIFY, member, show

CHECK = run_path(str(SCRIPTS / "verify_shot_groups.py"))["verify"]


def scene(lengths):
    _, facts, draft, source = example()
    plan = VERIFY["plan_with_facts"](draft, facts)
    group = plan["scenes"][0]["groups"][0]
    shots = source["groups"][0]["shots"]
    for i, duration in enumerate(lengths):
        if i < 2:
            shots[i]["duration"] = duration
        else:
            mid, quote = f"W{i+1}", f"绳头过刻度{i}"
            group["attention"].append(step(mid, "P2", "cut", "刻度", quote))
            shots.append(member(str(i), duration, [show(mid, "action", quote)], action=quote))
    return plan, source, shots


def build(plan, source, text=""):
    voices = [dict(id="V1", text=text, kind="画外", speaker="船长")] if text else []
    cut = DIRECT["compile_cut"](plan, source, voices, 4)
    cut.update(plan=plan, manuscript=source, voices=voices, directing_version=4)
    IO["check_timeline"](cut["timeline"], voices)
    DIRECT["PACK"]["verify_timeline"](cut["timeline"], cut["order"])
    CHECK(cut["director"], cut["timeline"], cut)
    return cut


class IntegratedTiming(unittest.TestCase):
    def test_exact_90_and_snapshot_replay(self):
        plan, source, _ = scene([27.8, 27.6, 18.4, 16.2])
        cut = build(plan, source)
        self.assertEqual(IO["check_timeline"](cut["timeline"], [])["episode_seconds"], [90.0])
        bad = deepcopy(cut)
        bad["timeline"]["episodes"].clear()
        with self.assertRaises(ValueError):
            CHECK(cut["director"], cut["timeline"], bad)
        bad = deepcopy(cut)
        bad["timeline"]["packing"]["forbidden"] = {"M001":["A1"]}
        with self.assertRaises(ValueError):
            CHECK(cut["director"], bad["timeline"], bad)

    def test_one_sound_three_shots_across_a_tempting_thirty_second_cut(self):
        plan, source, shots = scene([20,5,5,6])
        shots[1]["playback"] = [dict(id="V1", start=1, end=12)]
        cut = build(plan, source, "Nobody moves until the light comes back.")
        parts = cut["timeline"]["episodes"][0]["segments"]
        self.assertEqual([b["duration"] for b in parts], [20,16])
        self.assertEqual([m["voice_refs"] for m in parts[1]["shots"]], [["V1"]]*3)
        self.assertEqual(len(parts[1]["voices"]), 1)
        self.assertEqual(cut["order"]["packing"]["forbidden"], dict(M002=["V1"], M003=["V1"]))
        shots[2]["boundary"] = dict(kind="select", reason="不可拿接近上限作理由")
        with self.assertRaisesRegex(ValueError, "M003.*V1"):
            build(plan, source, "Nobody moves until the light comes back.")

    def test_whole_voice_and_exception_only_on_a_real_seam(self):
        plan, source, shots = scene([19,15])
        shots[0]["playback"] = [dict(id="V1", start=1, end=32)]
        with self.assertRaisesRegex(ValueError, "超过 30"):
            build(plan, source, "Hold it. Now!")
        def split(a, b):
            shots[0]["playback"] = [dict(id="V1", start=18, end=19, text=a)]
            shots[1]["playback"] = [dict(id="V1", start=0, end=1, text=b)]
            return build(plan, source, a+b)
        with self.assertRaisesRegex(ValueError, "起声一次"):
            split("Hold it. ", "Now!")
        source["voice_exceptions"] = {"V1":dict(mode="semantic_pause", reason="两句间确认有停顿")}
        for a,b in [("Don'", "t."), ("Don","'t."), ("Hold","."), (" ", "Now"), ("well-","made")]:
            with self.subTest(a=a), self.assertRaises(ValueError):
                split(a,b)
        self.assertIn("M001", split("Hold it. ", "Now!")["order"]["packing"]["selected"])
        source["voice_exceptions"]["V1"]["mode"] = "external_track"
        self.assertEqual(len(split("Hold it. ", "Now!")["director"]["voices"]), 2)

    def test_silent_gap_is_not_a_voice_landing(self):
        plan, source, shots = scene([10,10,10])
        source["voice_exceptions"] = {"V1":dict(mode="semantic_pause", reason="停顿后再次答话")}
        shots[0].update(boundary=dict(kind="select",reason="停顿"), playback=[dict(id="V1",start=0,end=1,text="One. ")])
        shots[2].update(playback=[dict(id="V1",start=0,end=1,text="Two.")])
        plan["scenes"][0]["groups"][0]["attention"][1]["voice"] = dict(id="V1",phrase="One. Two.")
        with self.assertRaisesRegex(ValueError, "声窗"):
            build(plan,source,"One. Two.")

    def test_unbroken_action_and_true_offset(self):
        plan, source, shots = scene([18,9,5])
        shots[1]["actions"] = [dict(id="A1", moment="W2", start=0.1, end_member="2",
            end=2, basis="排演", proof="末圈落地", end_proof="绳头过刻度2", keep_together=True)]
        self.assertEqual(build(plan,source)["order"]["packing"]["forbidden"], {"M002":["A1"]})
        shots[1]["break_after"] = "硬切"
        with self.assertRaisesRegex(ValueError, "M002.*A1"):
            build(plan,source)
        plan, source, shots = scene([6,6])
        shots[0]["playback"] = [dict(id="V1", start=4.8, end=5.7)]
        cut = build(plan,source,"Go.")
        lines = {("P001","S001","M001"):["动作 先坐稳再开口，话落后按下"]}
        row = dict(id="C1", kind="action_before_voice", episode="P001", segment="S001",
                   shot="M001", voice="V1", seconds=1, basis="试演", quote="先坐稳", from_offset=4)
        check = lambda: VERIFY["cue_checks"](cut["timeline"],lines,dict(cue_checks=[row]))
        with self.assertRaisesRegex(ValueError, "0.8"): check()
        row.update(kind="action_after_voice", quote="话落后按下", from_offset=5.7)
        with self.assertRaisesRegex(ValueError, "0.3"): check()
        row.update(seconds=0.3)
        self.assertIn("C1", check())

    def test_readback_uses_the_actual_source_and_export(self):
        plan, source, shots = scene([5,2])
        cut = build(plan, source)
        records = [dict(location="L1", text="她听完才松手。")]
        cut["review_flags"] = VERIFY["review_flags"](cut, records)
        body = "生成段 S001 ｜ 00:00 起 ｜ 7 秒\n首帧 侧看 @图片1 握绳\nM001 ｜ 00:00–00:05 ｜ 5 秒\n动作 松手后再切回\n段尾承接 绳落地"
        def review(stage):
            hints = VERIFY["review_flags"](cut, records if stage == 2 else (), body)
            return dict(continuity_checks=[dict(key=k,evidence=v,decision="复看是否实切") for k,v in hints.items()])
        rr = review(2)
        self.assertEqual(len(rr["continuity_checks"]),2)
        with self.assertRaisesRegex(ValueError, "复读"):
            VERIFY["production_review"](cut,records,body,2,{})
        VERIFY["production_review"](cut, records, body, 2, rr)
        rr = review(3)
        row = dict(segment="S001",opening="侧看",closing="绳落地")
        rr["segment_reviews"] = [row]
        with self.assertRaisesRegex(ValueError,"参考图"):
            VERIFY["production_review"](cut, [], body, 3, rr)
        row["assets"] = [dict(id="@图片1",role="绳结样式",quote="@图片1 握绳")]
        VERIFY["production_review"](cut, [], body, 3, rr)
        with self.assertRaisesRegex(ValueError,"短引"):
            VERIFY["production_review"](cut, [], body.replace("绳落地","绳悬空"), 3, rr)
