"""Original two-shot fixture for the 17 delivery cases in the v0.4.1 plan.

The text cases require a new scoped read, not automated interpretation of a
sentence. Test decisions below are fixtures, never an independent human review.
"""
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_production_v4 import build, scene
from test_viewing import VERIFY, VIEW, LOC


BODY = """制作集 P001 ｜ E01
生成段 S001 ｜ 00:00 起 ｜ 7 秒 ｜ 船尾
首帧 绳仍握在手里
M001 ｜ 00:00–00:05 ｜ 5 秒
主体动作 绳圈绷紧
切出画面 手离开台面
实际播放 V1 ｜ 船长 ｜ 画外 ｜ 00:04.5–00:05.3 ｜ “Release.”
M002 ｜ 00:05–00:07 ｜ 2 秒
声音及接续 船长画外接续 V1，至段内 5.3 秒
主体动作 末圈落地，停在刻线右侧
切出画面 手离开台面
段尾承接 绳在地上"""


def rope():
    plan, source, shots = scene([5, 2])
    shots[0]["playback"] = [dict(id="V1", start=4.5, end=5.3)]
    shots[1]["actions"] = [dict(id="A1", moment="W2", start=0.4, end=1.8,
        basis="试演", proof="末圈落地", requires=[dict(relation="start_after_voice", voice="V1")],
        changes=[dict(scope="present", entity="绳", field="位置", before="手里", after="地上", origin="source")])]
    return dict(build(plan, source, "Release."), review_version=2)


def review(cut, body=BODY):
    row = dict(segment="S001", episode="P001", opening="绳仍握在手里", closing="绳在地上")
    row["states"] = [dict(edge=edge, scope="present", entity="绳", field="位置", value=value,
                          quote=row[edge]) for edge, value in [("opening","手里"),("closing","地上")]]
    flags = VERIFY["review_flags"](cut, (), body)
    checks = [dict(key=k, evidence=v, quote=v["lines"][-1]["text"], issue="未获准就松手",
                   decision="保留末圈落地", result="已核实落地晚于画外许可") for k,v in flags.items()]
    return dict(segment_reviews=[row], continuity_checks=checks)


def inserted(text):
    return BODY.replace("首帧 ", text + "\n首帧 ")


def verify(cut, body, rr, **kw):
    lines = {}
    VERIFY["check_printed"](body, cut["timeline"], 3, lines, cut_phrasings=[])
    VIEW["printed"](cut, rr, lines)
    return VERIFY["production_review"](cut, [], body, 3, rr, **kw)


class PromptReview401(unittest.TestCase):
    def setUp(self):
        self.cut = rope()
        self.rr = review(self.cut)

    def test_01_02_03_09_15_16_scope_and_reread(self):
        cases = {
            "01": ("全段绳子都躺在地上，没有人碰绳", "首帧", "绳仍握在手里"),
            "02": ("第 1 秒就把缆绳扔下", "主体动作", "绳圈绷紧"),
            "03": ("声音 船上女孩也喊“Release.”", "切出画面", "手离开台面"),
            "09": ("可见信息 末圈还悬在空中", "主体动作", "末圈落地，停在刻线右侧"),
            "15": ("的事并未发生", "主体动作", "末圈落地，停在刻线右侧"),
            "16": ("全段单镜头拍摄，全程无任何剪切", "首帧", "绳仍握在手里"),
        }
        for number, (added, label, original) in cases.items():
            with self.subTest(case=number):
                line = label + " " + original
                new = original + added if number == "15" else original + "\n" + added
                body = BODY.replace(line, label + " " + new, 1)
                hints = VERIFY["review_flags"](self.cut, (), body)
                evidence = hints["S001"]["lines"]
                self.assertTrue(any(added in e["text"] and e["line"] for e in evidence))
                with self.assertRaisesRegex(ValueError, "复读"):
                    verify(self.cut, body, self.rr)
                fresh = review(self.cut, body)
                fresh["continuity_checks"][-1].pop("result")
                with self.assertRaisesRegex(ValueError, "result"):
                    verify(self.cut, body, fresh)
                # Editorial disposition for these six passages: remove unsupported event.
                self.assertEqual(verify(self.cut, BODY, self.rr)["state_edges"], 2)

    def test_04_unknown_image_marker(self):
        body = inserted("人物 @图片甲")
        with self.assertRaisesRegex(ValueError, "图片甲"):
            verify(self.cut, body, review(self.cut, body))

    def test_05_missing_real_image(self):
        body = inserted("参考图 @图片1 手势")
        rr = review(self.cut, body)
        rr["segment_reviews"][0]["assets"] = [dict(id="@图片1", quote="@图片1 手势",
            role="手", path="missing.png", sha256="a"*64, shots=["M001"], decision="手部朝向")]
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "参考图"):
            verify(self.cut, body, rr, run=Path(tmp))

    def test_06_missing_action_evidence(self):
        body = BODY.replace("末圈落地，", "")
        with self.assertRaisesRegex(ValueError, "M002"):
            verify(self.cut, body, review(self.cut, body))

    def test_07_wrong_speaker(self):
        body = BODY.replace("船长 ｜", "女孩 ｜")
        with self.assertRaisesRegex(ValueError, "说话人"):
            verify(self.cut, body, review(self.cut, body))

    def test_08_17_undeclared_references(self):
        for marker in ["@图片1", "@图片1 和 @图片10"]:
            body = inserted(marker)
            with self.subTest(marker=marker), self.assertRaisesRegex(ValueError, "参考图"):
                verify(self.cut, body, review(self.cut, body))

    def test_10_11_short_or_negated_evidence(self):
        for phrase, snippet in [("绳在地上","绳"),("她手里没有绳，绳在地上","手里")]:
            body = BODY.replace("绳仍握在手里", phrase)
            rr = review(self.cut, body)
            row = rr["segment_reviews"][0]
            row.update(opening=phrase)
            row["states"][0]["quote"] = snippet
            with self.subTest(snippet=snippet), self.assertRaisesRegex(ValueError, "首尾状态"):
                verify(self.cut, body, rr)

    def test_12_duplicate_playback_must_not_be_prose(self):
        for extra in ["实际播放 V1：女孩 “Release.”", "实际播放：V1", "【实际播放】V1"]:
            body = inserted(extra)
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "播放"):
                verify(self.cut, body, review(self.cut, body))

    def test_13_independent_images_and_verified_scope(self):
        body = inserted("参考图 @图片1 甲\n参考图 @图片10 乙")
        rr = review(self.cut, body)
        with TemporaryDirectory() as tmp:
            img = Path(tmp) / "test.png"
            data = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
            img.write_bytes(data)
            assets = [dict(id=k, role="构图", quote="@图片10 乙", shots=["M001"], decision="仅作构图",
                           path=img.name, sha256=sha256(data).hexdigest()) for k in ("@图片1","@图片10")]
            rr["segment_reviews"][0]["assets"] = assets
            run = lambda: verify(self.cut, body, rr, run=tmp)
            with self.assertRaisesRegex(ValueError, "参考图"): run()
            assets[0]["quote"] = "@图片1 甲"
            run()
            assets[0]["quote"] = "@图片1"  # exact token present on the first line
            run()
            assets[0]["shots"] = ["M999"]
            with self.assertRaisesRegex(ValueError, "参考图"): run()
            assets[0]["shots"] = ["M001"]
            img.write_bytes(b"renamed text")
            with self.assertRaisesRegex(ValueError, "参考图"): run()
            assets[0]["sha256"] = sha256(img.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "参考图"): run()

    def test_14_second_occurrence_and_title(self):
        body = BODY.replace("停在刻线右侧", "停在刻线右侧，她仍握着绳，绳还在半空")
        hints = VERIFY["review_flags"](self.cut, (), body)["S001"]
        self.assertGreaterEqual(sum(1 for row in hints["lines"] for hit in row["hits"]
                                    if hit["kind"] == "state"), 3)
        for text in (body, BODY.replace("船尾","手一直握着绳")):
            with self.assertRaisesRegex(ValueError, "复读"):
                verify(self.cut, text, self.rr)

    def test_allow_same_voice_in_subtitle_silent_reaction_and_equivalent_picture(self):
        body = inserted("字幕 “Release.”\n用户 @crew").replace("绳在地上","末圈贴着地面")
        body = body.replace("绳圈绷紧","绳圈绷紧，她没回答。照片里仍穿着旧外套")
        rr = review(self.cut, body)
        row = rr["segment_reviews"][0]
        row.update(closing="末圈贴着地面")
        row["states"][1].update(quote=row["closing"], equivalence="末圈是同一条绳，贴地表明落地")
        verify(self.cut, body, rr)

    def test_other_place_first_visible_and_reappearance(self):
        body = BODY.replace("绳仍握在手里","门岗只见登记簿").replace("主体动作 末圈", "可见信息 店内绳在手里\n主体动作 末圈")
        rr = review(self.cut, body)
        row = rr["segment_reviews"][0]
        row["opening"] = "门岗只见登记簿"
        row["states"][0].update(shot="M002", reason="从门岗切回店内才看见", quote="可见信息 店内绳在手里")
        verify(self.cut, body, rr)
        row["states"][0]["shot"] = "M001"
        with self.assertRaisesRegex(ValueError, "M001"):
            verify(self.cut, body, rr)
        row["states"][0].update(shot="M002")
        row["states"][0]["reappearances"] = [dict(shot="M002",quote="可见信息 店内绳在手里",
                                                    reason="反打",value="手里")]
        with self.assertRaisesRegex(ValueError, "重现"):
            verify(self.cut, body, rr)

    def test_explicitly_hidden_until_story_allows(self):
        body = BODY.replace("绳仍握在手里","只见船尾")
        rr = review(self.cut, body)
        row = rr["segment_reviews"][0]
        row["opening"] = "只见船尾"
        state = row["states"][0]
        state.pop("quote")
        state.update(reason="不见手", source=LOC, source_quote="她在暗处握绳")
        check = lambda: VERIFY["production_review"](self.cut, [dict(location=LOC, text="她在暗处握绳")],
                                                    body, 3, rr)
        check()
        state["source_quote"] = "她站在码头"
        with self.assertRaisesRegex(ValueError, "原稿"):
            check()

    def test_multi_shot_multi_voice_continuation_keeps_source_and_clock(self):
        seg = self.cut["timeline"]["episodes"][0]["segments"][0]
        seg["voices"].append(dict(id="V10", start=4, end=6.7, speaker="岸上", text="Yes."))
        seg["shots"].append(dict(id="M003", start=5.2, end=7))
        seg["shots"][1]["end"] = 5.2
        continued = "原声接续 船长画外接续 V1，至段内 5.3 秒；岸上接续 V10，至段内 6.7 秒。"
        body = BODY.replace("声音及接续 船长画外接续 V1，至段内 5.3 秒",
                            continued + "\nM003 ｜ 00:05.2–00:07 ｜ 1.8 秒\n" + continued)
        def check(text):
            VERIFY["_check_continuations"](self.cut, VERIFY["_body_passages"](text))
        check(body)
        for revised in (body.replace("岸上接续 V10","船长接续 V10",1),
                        body.replace("至段内 5.3 秒","至段内 6.7 秒",1),
                        body.replace("画外接续 V1，","画外接续 V10，"),
                        body.replace("岸上接续 V10","岸上接续 V10 “Yes.”")):
            with self.subTest(text=revised), self.assertRaisesRegex(ValueError, "续声"):
                check(revised)

    def test_first_clear_return_after_occlusion_and_new_owner(self):
        seg = self.cut["timeline"]["episodes"][0]["segments"][0]
        seg["shots"].extend(dict(id=f"M00{i}", start=i+4, end=i+5) for i in range(3,6))
        body = BODY.replace("段尾承接 绳在地上",
            "M003 ｜ 00:07–00:08 ｜ 1 秒\n主体动作 只见脸\n"
            "M004 ｜ 00:08–00:09 ｜ 1 秒\n主体动作 绳留在地上\n"
            "M005 ｜ 00:09–00:10 ｜ 1 秒\n主体动作 她重新捡起绳\n段尾承接 绳回到手里")
        self.cut["actions"].append(dict(id="A2", shot="M005", end_shot="M005",
            changes=[dict(scope="present", entity="绳", field="位置", before="地上", after="手里")]))
        rr = review(self.cut, body)
        row = rr["segment_reviews"][0]
        row["closing"] = "绳回到手里"
        row["states"][1].update(quote="绳回到手里", value="手里")
        sighting = dict(shot="M004",quote="主体动作 绳留在地上",reason="反打只拍到脸，切回地面",value="地上")
        row["states"][0]["reappearances"] = [sighting]
        read = lambda: VERIFY["production_review"](self.cut, (), body, 3, rr)
        read()
        sighting.update(value="手里", equivalence="仍在她手中")
        with self.assertRaisesRegex(ValueError, "重现状态"):
            read()

    def test_only_adjacent_dependent_review_expires(self):
        self.cut["actions"].append(dict(id="A2", shot="M003", end_shot="M003",
            changes=[dict(scope="present", entity="绳", field="位置", before="地上", after="手里")]))
        self.cut["timeline"]["episodes"][0]["segments"].append(
            dict(id="S002",shots=[dict(id="M003")],voices=[]))
        body = BODY + "\n生成段 S002 ｜ 00:07 起 ｜ 5 秒\nM003 ｜ 00:00–00:05 ｜ 5 秒\n"
        body += "主体动作 她捡起绳\n生成段 S003 ｜ 00:12 起 ｜ 5 秒"
        flags = lambda text: VERIFY["review_flags"](self.cut, (), text)
        old, new = flags(body), flags(body.replace("停在刻线右侧", "滚到舱门前"))
        self.assertNotEqual(old["S001"], new["S001"])
        self.assertNotEqual(old["S002"], new["S002"])
        self.assertEqual(old["S003"], new["S003"])


class FrozenCue401(unittest.TestCase):
    def test_one_shot_question_answer_and_deliberate_interruption(self):
        timeline = dict(episodes=[dict(id="P1",source_episode="E1",segments=[dict(id="S1",duration=8,
            shots=[dict(id="M1", start=0, end=8)], voices=[
                dict(id="V1", start=1, end=3), dict(id="V2", start=4, end=5)])])])
        lines = {("P1","S1","M1"): ["动作 诺亚开口回答"]}
        cue = dict(id="C1", kind="action_after_voice", voice="V1", action_id="A", episode="P1", segment="S1",
                   shot="M1", quote="开口回答")
        mouth = dict(cue, id="C2", kind="action_during_voice", voice="V2")
        action = dict(id="A", shot="M1", end_shot="M1", start=0.1, end=0.8, proof="诺亚开口")
        cut = dict(timeline=timeline, actions=[action], review_version=2)
        check = lambda: VERIFY["cue_checks"](timeline, lines, dict(cue_checks=[cue,mouth]), cut=cut)
        with self.assertRaisesRegex(ValueError, "话尾"): check()
        action.update(start=3.2,end=3.9)
        with self.assertRaisesRegex(ValueError, "重叠"): check()
        action.update(start=4,end=4.7)
        check()
        lines[("P1","S1","M1")].append("动作 诺亚扶墙")
        cue.update(quote="扶墙")
        with self.assertRaisesRegex(ValueError, "动作依据"): check()
        cue.update(quote="开口回答")
        cue.update(seconds=0.7, from_offset=4)
        with self.assertRaisesRegex(ValueError, "时间"): check()
        del cue["seconds"], cue["from_offset"]
        cue["kind"] = "action_during_voice"
        timeline["episodes"][0]["segments"][0]["voices"][1].update(start=2.5)
        action.update(start=2.5,end=3.5)
        check()
        action.update(start=3)
        with self.assertRaisesRegex(ValueError, "重叠"): check()
