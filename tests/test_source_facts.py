"""v0.3.4 rehearsal, first-cut editing and source-grounded second reading."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from runpy import run_path
from unittest.mock import patch

from test_viewing import DIRECT, IO, LOC, LOC2, VERIFY, VIEW, basis, member, show, historical_batch


def point(pid, quote, trigger, loc=LOC):
    return dict(id=pid, basis=basis(quote, loc), trigger=trigger, expect=quote)


def step(mid, pid, edit, subject, change, **extra):
    return dict(id=mid, point=pid, edit=edit, reason="看清" + change, trigger=change,
                subject=subject, change=change, channel="picture", **extra)


def example():
    rows = [dict(location=LOC, text="船还没停，她的手仍握着缆绳。"),
            dict(location=LOC2, text="听到准许，她松开了手。")]
    facts = {"scenes": [dict(id="A", episode="E01", source=LOC, last_source=LOC2, points=[
        point("P1", "仍握着缆绳", "船还没停"), point("P2", "她松开了手", "听到准许", LOC2)])]}
    group = dict(id="G", question="她等到什么时候", trigger="船向岸边靠", payoff="获准才能松手",
                 basis=basis("仍握着缆绳"), attention=[
                     step("W1", "P1", "start", "拳头", "绳圈绷紧"),
                     step("W2", "P2", "cut", "绳头", "末圈落地")])
    draft = {"scenes": [dict(id="A", staging="站在船尾顺绳看向岸上，船停稳才放开。", groups=[group])]}
    manuscript = {"groups": [dict(id="G", shots=[
        member("拳头", 5, [show("W1", "action", "绳圈绷紧")], action="绳圈绷紧"),
        member("脚边", 2, [show("W2", "action", "末圈落地")], action="末圈落地")])]}
    return rows, facts, draft, manuscript


class SourceToScreen(unittest.TestCase):
    def test_numbered_pictures_have_local_source_evidence_and_notes_are_separate(self):
        records = [dict(location=str(i), text=t) for i, t in enumerate(
            ["画面1", "手停在闸把上", "画面2：她抬起头", "资料", "画面3（索引）"])]
        facts = dict(scenes=[dict(id="A", episode="E1", source="0", last_source="2",
                                  points=[point("P1", "手停", "来声", "1")])],
                     context_ranges=[dict(source="3", last_source="4", reason="制作索引")])
        with self.assertRaisesRegex(ValueError, "编号画面"):
            VERIFY["validate_facts"](facts, records)
        facts["scenes"][0]["points"].append(point("P2", "抬起头", "听清", "2"))
        self.assertEqual(VERIFY["validate_facts"](facts, records)["numbered_pictures"], 2)
        for key, value in [("groups", []), ("staging", "从成员镜反推")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                VERIFY["validate_facts"](dict(facts, scenes=[dict(facts["scenes"][0], **{key: value})]), records)

    def test_each_fact_is_scored_and_authored_edits_survive_actual_compilation(self):
        raw, facts, draft, manuscript = example()
        plan = VERIFY["plan_with_facts"](draft, facts)
        verify = lambda: VERIFY["directing_plan"](plan, raw, 3)
        build = lambda: DIRECT["compile_cut"](plan, manuscript, [], 3)
        verify()
        self.assertEqual(len(build()["projection"]), 2)
        steps = plan["scenes"][0]["groups"][0]["attention"]
        steps[1]["point"] = "P1"
        with self.assertRaisesRegex(ValueError, "未在承载"): verify()
        steps[1]["point"] = "P2"
        steps[1]["edit"] = "shift"
        with self.assertRaisesRegex(ValueError, "同一镜"): build()
        actors = manuscript["groups"][0]["shots"]
        actors[0]["shows"] += actors[1]["shows"]
        actors[0]["action"] += "，随后末圈落地"
        actors.pop()
        self.assertEqual(len(build()["projection"]), 1)
        steps[1]["edit"] = "cut"
        with self.assertRaisesRegex(ValueError, "相邻两镜"): build()
        steps[1]["edit"] = "hold"
        steps[1]["reason"] = ""
        with self.assertRaisesRegex(ValueError, "reason"): verify()
        with self.assertRaisesRegex(ValueError, "改写"):
            VERIFY["plan_with_facts"]({"scenes":[dict(draft["scenes"][0], points=[])]}, facts)

    def test_explicit_same_frame_and_direct_cut_even_across_groups(self):
        _, facts, draft, manuscript = example()
        scene = facts["scenes"][0]
        scene["points"] = [dict(scene["points"][0], view="same_shot")]
        groups = draft["scenes"][0]["groups"]
        first, second = groups[0]["attention"]
        second.update(point="P1", edit="start")
        groups[0].update(attention=[first], point_ids=["P1"])
        groups.append(dict(groups[0], id="G2", attention=[second]))
        actors = manuscript["groups"][0]["shots"]
        manuscript["groups"].append(dict(id="G2", shots=[actors.pop()]))
        plan = VERIFY["plan_with_facts"](draft, facts)
        with self.assertRaisesRegex(ValueError, "同一镜"): DIRECT["compile_cut"](plan, manuscript, [], 3)
        scene["points"][0]["view"] = "direct_cut"
        self.assertEqual(len(DIRECT["compile_cut"](plan, manuscript, [], 3)["projection"]), 2)

    def test_same_scene_earlier_reaction_cannot_clear_later_one(self):
        raw, facts, draft, manuscript = example()
        plan = VERIFY["plan_with_facts"](draft, facts)
        cut = dict(DIRECT["compile_cut"](plan, manuscript, [], 3), plan=plan, directing_version=3)
        notes = {"scenes":[dict(points=[dict(id="O1",basis=basis("握着缆绳")), dict(id="O2",basis=basis("松开了手", LOC2))])]}
        one = dict(id="F1", observation="O1", status="clear", channel="picture", decision="仍握绳",
                   moment="W1", shot="M001", field="action", quote="绳圈绷紧")
        two = dict(one, id="F2", observation="O2")
        check = lambda: VIEW["findings"](dict(findings=[one,two]), notes, cut, raw, VERIFY["_source_basis"])
        with self.assertRaisesRegex(ValueError, "不能证明"): check()
        two.update(moment="W2", shot="M002", quote="末圈落地")
        self.assertEqual(check()["F2"], basis("松开了手", LOC2))
        two["moment"] = "W1"
        with self.assertRaisesRegex(ValueError, "同一次"): check()
        # Two different observations within one paragraph must also use the actual short quote.
        self.assertFalse(VIEW["same_citation"](basis("第一句前捏着"), basis("第二句后松开")))

    def test_same_moment_on_two_shots_cannot_use_pre_cue_occurrence(self):
        raw, facts, draft, manuscript = example()
        plan = VERIFY["plan_with_facts"](draft, facts)
        steps = plan["scenes"][0]["groups"][0]["attention"]
        steps[0]["voice"] = dict(id="V1", phrase="Hold.", relation="during")
        later = manuscript["groups"][0]["shots"][1]
        later["shows"].insert(0, show("W1", "visible", "蓝线仍紧"))
        later["visible"] = "蓝线仍紧"
        later["playback"] = [dict(id="V1", start=0, end=1)]
        voice = dict(id="V1", text="Hold.", speaker="A", kind="现场对白")
        cut = dict(DIRECT["compile_cut"](plan, manuscript, [voice], 3), plan=plan, directing_version=3)
        self.assertEqual([p["voice_cues"] for p in cut["projection"]], [[], ["W1"]])
        finding = dict(id="F1", basis=basis("仍握着缆绳"), status="clear", channel="picture", decision="看清",
                       moment="W1", shot="M001", field="action", quote="绳圈绷紧")
        with self.assertRaisesRegex(ValueError, "声窗"):
            VIEW["findings"](dict(findings=[finding]), {"scenes":[]}, cut, raw, VERIFY["_source_basis"])

    def test_normal_entry_freezes_reads_compiles_retries_and_restarts_from_facts(self):
        self.exercise_contract(3)

    def test_v4_voice_action_six_deliverables_and_restart(self):
        self.exercise_contract(4)

    def test_v401_voice_action_six_deliverables_and_restart(self):
        self.exercise_contract(4, modern=True)

    def test_v401_review_version_survives_interruption_and_cannot_be_downgraded(self):
        with TemporaryDirectory() as temp:
            source, run = Path(temp)/"稿.txt", Path(temp)/"中断"
            source.write_text("风停，窗帘垂下。", encoding="utf8")
            with patch.dict(IO["initialize"].__globals__, _finish_pending=unittest.mock.Mock(side_effect=OSError("断电"))):
                with self.assertRaisesRegex(OSError, "断电"):
                    IO["initialize"](source, run)
            resumed = IO["initialize"](source, run)
            self.assertEqual((resumed["revision"], resumed["review_version"]), (1, 2))
            for changes in ({"review_version":1}, {"cue_review":0}, {"directing_version":3},
                            {"package_version":"v0.4.0"}, {"package_version":"v0.5.0"}):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    IO["save_state"](run, dict(resumed, **changes))
            missing = dict(resumed)
            missing.pop("review_version")
            with self.assertRaisesRegex(ValueError, "review_version"):
                IO["save_state"](run, missing)
            missing["package_version"] = "v0.4.0"
            with self.assertRaisesRegex(ValueError, "建批版本"):
                IO["save_state"](run, missing)
            self.assertEqual(IO["current"](run)["review_version"], 2)

    def exercise_contract(self, version, modern=False):
        raw, facts, draft, manuscript = example()
        voices = []
        if version == 4:
            raw[1]["text"] = "岸上（画外）：“Release.” " + raw[1]["text"]
            voices = [dict(id="V001", text="Release.", speaker="岸上", kind="画外", origin="original",
                           source_locations=[LOC2])]
            draft["scenes"][0]["groups"][0]["attention"][1].update(action_required=True)
            shots = manuscript["groups"][0]["shots"]
            shots[0]["playback"] = [dict(id="V001", start=4.5, end=5.3)]
            shots[1]["actions"] = [dict(id="A1", moment="W2", start=0.4, end=1.8, basis="text_estimate",
                 proof="末圈落地", requires=[dict(relation="start_after_voice", voice="V001")],
                 changes=[dict(scope="present", entity="绳", field="位置", before="手里", after="地上", origin="source")])]
        if modern:
            raw[1]["text"] = raw[1]["text"].replace("Release.", "松绳。")
            draft["scenes"][0]["groups"][0]["attention"][1]["voice"] = dict(
                id="V001", phrase="Release.", relation="after")
            shots[0].update(cut_on="她仍握住缆绳", sound="岸上传来口令", visible="绳圈还在拳中")
            shots[1].update(cut_on="绳圈静止", sound="岸上口令说完，绳落甲板", visible="刻线右侧的绳圈")
        with TemporaryDirectory() as temp:
            base = Path(temp)
            src, run = base/"原稿.txt", base/"作品"
            src.write_text("\n".join(r["text"] for r in raw), encoding="utf8")
            def save(name, data):
                dest = base/(name + ".json")
                IO["atomic_json"](dest, data)
                return dest
            def ack(stage):
                data = IO["read_chunk"](run, stage, 1, 100)
                IO["acknowledge"](run, stage, 1, data["end"], data["chunk_sha256"], "逐场阅读")
            if modern:
                state = IO["initialize"](src, run)
                self.assertEqual((state["directing_version"], state["package_version"], state["review_version"]),
                                 (4, "v0.4.1", 2))
            else:
                state = historical_batch(src, run, version, "v0.3.4" if version == 3 else "v0.4.0")
                self.assertNotIn("review_version", state)
                if version == 4:
                    self.assertEqual((state["directing_version"], state["package_version"]), (4, "v0.4.0"))
            self.assertEqual(IO["current"](run)["directing_version"], version)
            ack(1)
            selected = dict(source_sha256=IO["sha"](src), replacements=[])
            translated = src
            if modern:
                start = raw[1]["text"].index("松绳。")
                selected["replacements"].append(dict(location=LOC2, start=start, end=start+3,
                                                     before="松绳。", after="Release."))
                translated = base/"翻译.txt"
                IO["patch"](src, selected, translated)
                self.assertEqual(IO["plain"](translated), IO["plain"](src).replace("松绳。", "Release."))
            IO["atomic_json"](run/"work/translation-patch.json", selected)
            IO["atomic_json"](run/"work/voices.json", voices)
            dest = run/"deliverables"/IO["NAMES"][1]
            IO["export"](translated, dest.with_suffix(".docx"), dest.with_suffix(".txt"))
            review = dict(complete_range="全剧", semantic_review=True, scope_review=True, continuity_review=True, issues=[])
            IO["commit"](run, 1, save("review", review))
            ack(2)
            with self.assertRaisesRegex(ValueError, "source-facts"): IO["source_plan"](run, save("分组", draft))
            frozen = IO["source_facts"](run, save("原稿事实", facts))
            self.assertEqual(frozen, IO["source_facts"](run, save("幂等", facts)))
            IO["source_plan"](run, save("分组", draft))
            cut = IO["first_cut"](run, save("成员", manuscript))
            self.assertEqual(cut["episode_readback"][0]["shots"], 2)
            if version == 4:
                self.assertEqual((cut["actions"], cut["protected_boundaries"]), (1, 1))
            self.assertIn("末圈落地", IO["first_view"](run))
            self.assertEqual(IO["load"](run/cut["snapshot"])["source_facts_sha256"], frozen["sha256"])
            old = deepcopy(facts)
            old["scenes"][0]["points"][1]["trigger"] = "提早松手"
            with self.assertRaisesRegex(ValueError, "封存"): IO["source_facts"](run, save("改写", old))
            source_notes = {"scenes":[dict(id="另读", source=LOC, last_source=LOC2, points=[
                dict(id="O1", basis=basis("握着缆绳"), expect="第一状态"),
                dict(id="O2", basis=basis("松开了手", LOC2), expect="第二状态")])]}
            obs = IO["first_read"](run, save("观察", source_notes), "source")
            screen = {"scenes":[dict(scene=1, readback="两处按序出现", shot="M002", field="action", quote="末圈落地")]}
            scr = IO["first_read"](run, save("声画", screen), "screen")
            findings = [
                dict(id="F1", observation="O1", status="clear", channel="picture", decision="第一状态",
                     moment="W1", shot="M001", field="action", quote="绳圈绷紧"),
                dict(id="F2", observation="O2", point="P2", status="revise", channel="picture", decision="明确落点",
                     shot="M002", field="action", quote="末圈落地")]
            IO["first_read"](run, save("对读", dict(mode="self_read", first_cut_sha256=cut["sha256"],
                source_read_sha256=obs["sha256"], screen_read_sha256=scr["sha256"], findings=findings)))
            manuscript["groups"][0]["shots"][1]["action"] = "末圈落地，停在刻线右侧"
            manuscript["groups"][0]["shots"][1]["shows"][0]["quote"] = "停在刻线右侧"
            manuscript["changes"] = [dict(before=["G"], after=["G"], reason="区分两个落点")]
            frozen_final = IO["final_cut"](run, save("定稿", manuscript))
            for key, snap in (("first_cut", cut), ("final_cut", frozen_final)):
                saved = IO["load"](run/snap["snapshot"])
                if modern:
                    self.assertEqual((snap["review_version"], saved["review_version"]), (2, 2))
                    # Even a recalculated pointer cannot downgrade the cut.
                    saved.pop("review_version")
                    path = run/"work"/(key+"-bad.json")
                    IO["atomic_json"](path, saved)
                    altered = IO["current"](run)
                    altered[key] = dict(path=path.relative_to(run).as_posix(), sha256=IO["sha"](path))
                    with self.assertRaisesRegex(ValueError, "review_version"):
                        IO["save_state"](run, altered)
                else:
                    self.assertNotIn("review_version", saved)
            board = IO["load"](run/"work/timeline-stage2.json")
            idx = IO["load"](Path(IO["PACKAGE"])/"references/reference-reading.json")
            places = [dict(episode="P001", segment="S001", shot=sid, quote=q)
                      for sid, q in (("M001","绳圈绷紧"),("M002","停在刻线右侧"))]
            for stage in (2, 3):
                if stage == 3:
                    ack(3)
                    IO["atomic_json"](run/"work/timeline-stage3.json", board)
                action, tail = ("动作","镜末") if stage == 2 else ("主体动作","切出画面")
                body = base/f"{stage}.txt"
                body.write_text(f"制作集 P001 ｜ E01\n生成段 S001 ｜ 00:00 起 ｜ 7 秒\n"
                    f"M001 ｜ 00:00–00:05 ｜ 5 秒\n{action} 绳圈绷紧\n{tail} 手离开台面\n"
                    f"M002 ｜ 00:05–00:07 ｜ 2 秒\n{action} 末圈落地，停在刻线右侧\n{tail} 手离开台面", encoding="utf8")
                if version == 4:
                    t = body.read_text(encoding="utf8")
                    voice_name = "原声" if stage == 2 else "实际播放"
                    t = t.replace("M002 ｜", voice_name+" V001 ｜ 岸上 ｜ 画外 ｜ 00:04.5–00:05.3 ｜ “Release.”\nM002 ｜")
                    if stage == 3:
                        t = t.replace("M001 ｜","首帧 绳仍握在手里\nM001 ｜") + "\n段尾承接 绳在地上"
                    if modern:
                        t = t.replace("手离开台面", "她仍握住缆绳", 1).replace("手离开台面", "绳圈静止")
                        t = t.replace(action+" 末圈落地", "声音及接续 岸上画外接续 V001，至段内 5.3 秒。\n"+
                                      action+" 话尾过后她才松手，末圈落地")
                    body.write_text(t, encoding="utf8")
                out = run/"deliverables"/IO["NAMES"][stage]
                IO["export"](body, out.with_suffix(".docx"), out.with_suffix(".txt"))
                roles = ["stage2_reference_1","stage2_reference_2","stage2_reference_3"] if stage == 2 else ["stage3_reference"]
                rr = dict(review, cue_checks=[], reference_uses={role: dict(places[0], first=idx[role]["passage"][0],
                    last=idx[role]["passage"][1], decision="对齐指定位置") for role in roles})
                if modern:
                    rr["cue_checks"].append(dict(places[1], id="C1", kind="action_after_voice",
                                                  quote="话尾过后她才松手，末圈落地",
                                                  voice="V001", action_id="A1", basis="听到准许才松手"))
                if stage == 2:
                    rr["scene_reviews"] = [dict(source=LOC, scene_id="A", first_shot="M001", last_shot="M002",
                        decision="区分两个落点", evidence_shot="M002", quote=places[1]["quote"],
                        points=[dict(point_id=f"P{i}", evidence=[pos]) for i,pos in enumerate(places,1)])]
                    rr["first_read_resolutions"] = [dict(finding="F2", scene="A", decision="定位至第二处", shot="M001", moment="W1")]
                    with self.assertRaisesRegex(ValueError, "这次触发"): IO["commit"](run, 2, save("错处", rr))
                    rr["first_read_resolutions"][0].update(shot="M002", moment="W2")
                else:
                    rr["segment_reviews"] = [dict(episode="P001", segment="S001", evidence="按序可读", evidence_shot="M002",
                        quote=places[1]["quote"], point_evidence=[dict(pos, point_id=f"P{i}") for i,pos in enumerate(places,1)])]
                if version == 4:
                    final = IO["load"](run/IO["current"](run)["final_cut"]["path"])
                    hints = VERIFY["review_flags"](final, raw if stage == 2 else (), body.read_text(encoding="utf8"))
                    rr["continuity_checks"] = [dict(key=k, evidence=v, decision="松手在许可话尾之后") for k,v in hints.items()]
                    if modern:
                        self.assertTrue(hints)
                        for check in rr["continuity_checks"]:
                            check.update(issue="可能把岸上的口令当成女孩发声，或让她先松手",
                                         quote=check["evidence"]["lines"][-1]["text"],
                                         result="画外口令在切镜后结束，她才松手，绳圈落在刻线右侧")
                    if stage == 3:
                        row = rr["segment_reviews"][0]
                        row.update(opening="绳仍握在手里", closing="绳在地上",
                           states=[dict(edge=edge, scope="present", entity="绳", field="位置", value=value, quote=value)
                                   for edge, value in (("opening","手里"),("closing","地上"))])
                        if modern:
                            for item in row["states"]:
                                item["quote"] = row[item["edge"]]
                        with self.assertRaisesRegex(ValueError, "首尾状态" if not modern else "状态|位置|取值|引文"):
                            row["states"][0]["value"] = "地上"
                            IO["commit"](run, stage, save("错位", rr))
                        row["states"][0]["value"] = "手里"
                committed = IO["commit"](run, stage, save(f"审读{stage}", rr))
                if version == 4:
                    result = committed["checks"]["production_review"]
                    self.assertEqual(result["actions"], 1)
                    if stage == 3:
                        self.assertEqual(result["state_edges"], 2)
                        self.assertEqual(len(list((run/"deliverables").glob("*"))), 6)
                self.assertIn(frozen["snapshot"], committed["artifacts"])
                self.assertTrue(committed["checks"]["body_equal"])
            # Reload from disk in a fresh workflow module, then revise the archived run.
            fresh = run_path(str(Path(IO["PACKAGE"])/"scripts/workflow_io.py"))
            persisted = fresh["current"](run)
            self.assertEqual(set(persisted["stages"]), {"1", "2", "3"})
            self.assertEqual(persisted.get("review_version"), 2 if modern else None)
            for stem in IO["NAMES"].values():
                files = run/"deliverables"/stem
                self.assertEqual(IO["plain"](files.with_suffix(".txt")), IO["plain"](files.with_suffix(".docx")))
            revised = fresh["revise"](run, 2, "原文勘误", from_facts=True)
            self.assertEqual(revised.get("review_version"), persisted.get("review_version"))
            self.assertNotIn("first_cut", revised)
            self.assertNotIn("source_facts", revised)
            self.assertEqual(revised["stages"]["1"]["status"], "complete")
            self.assertTrue((run/revised["revisions"][-1]["backup"]/frozen["snapshot"]).is_file())
            self.assertEqual(frozen, IO["source_facts"](run, save("再次封存", facts)))
