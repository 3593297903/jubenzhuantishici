"""Release-contract tests. Fixtures contain only labels, numeric clocks and identifiers."""
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/short-drama-script-to-video-5-30s/scripts"
DIRECT = run_path(str(SCRIPTS / "directed_cut.py"))
DELIVERY = run_path(str(SCRIPTS / "verify_delivery.py"))
GROUPS = run_path(str(SCRIPTS / "verify_shot_groups.py"))
spec = spec_from_file_location("directed_workflow_io", SCRIPTS / "workflow_io.py")
IO = module_from_spec(spec)
spec.loader.exec_module(IO)


def basis(quote="T0"):
    return [{"source": "text#line00000", "quote": quote}]


def plan():
    def group(gid, steps):
        return dict(id=gid, basis=basis(), question="Q" + gid, trigger="T" + gid,
                    payoff="Z" + gid, attention=steps)
    return {"scenes": [dict(id="A", source="text#line00000", episode="E",
                            staging="staging-only", points=[], groups=[group("G1", ["a", "b"]), group("G2", ["c"])])]}


def member(key, duration, through):
    fields = {name: f"{name}-{key}" for name in DIRECT["FIELDS"]}
    return dict(fields, key=key, duration=duration, through=through, cut_on=f"cue-{key}")


def manuscript():
    return {"groups": [{"id": "G1", "shots": [member("a", 12, 1), member("b", 18, 2)]},
                       {"id": "G2", "shots": [member("c", 5, 1)]}]}


class DirectedStructure(unittest.TestCase):
    def setUp(self):
        self.plan = plan()
        self.draft = manuscript()
        self.raw = [{"location": "text#line00000", "text": "T0"}]

    def compile(self, voices=()):
        return DIRECT["compile_cut"](self.plan, self.draft, voices)

    def test_plan_accepts_prose_and_rejects_foreign_citations_and_numbered_shots(self):
        self.assertEqual(DELIVERY["directing_plan"](self.plan, self.raw), 2)
        for change in ({"basis": basis("T1")}, {"attention": []}, {"shots": [{"id": "M01"}]}):
            altered = deepcopy(self.plan)
            altered["scenes"][0]["groups"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                DELIVERY["directing_plan"](altered, self.raw)

    def test_source_group_order_local_member_and_final_attention_are_bound(self):
        for change in ("order", "through", "duplicate", "global", "flat", "last"):
            draft = deepcopy(self.draft)
            first = draft["groups"][0]["shots"]
            if change == "order": draft["groups"].reverse()
            if change == "through": first[1]["through"] = 0
            if change == "duplicate": first[1]["key"] = first[0]["key"]
            if change == "global": first[1]["key"] = "M002"
            if change == "flat": first[1]["id"] = "M002"
            if change == "last": first[1]["through"] = 1
            with self.subTest(change=change), self.assertRaises(ValueError):
                DIRECT["compile_cut"](self.plan, draft, [])

    def test_regrouping_without_changing_timing_or_shot_count_is_detected(self):
        compiled = self.compile()
        cut = dict(compiled, plan=self.plan, manuscript=self.draft, voices=[])
        verify = GROUPS["verify"]
        self.assertEqual(verify(compiled["director"], compiled["timeline"], cut)["groups"], 2)
        moved = deepcopy(compiled["director"])
        a, b = moved["groups"]
        shot = a["shots"].pop()
        a["members"].pop()
        a["duration"] = 12
        b["shots"][0].update(start=18, end=23)
        b["shots"].insert(0, dict(shot, start=0, end=18))
        b["members"].insert(0, "b")
        b["duration"] = 23
        self.assertEqual(verify({"groups": moved["groups"]}, compiled["timeline"])["shots"], 3)
        singles = deepcopy(moved)
        singles["groups"] = [dict(id="G" + str(i), members=[str(i)], duration=s["end"]-s["start"],
                                  shots=[dict(s, start=0, end=s["end"]-s["start"])])
                              for i, s in enumerate([shot for g in moved["groups"] for shot in g["shots"]])]
        for director in (moved, singles):
            with self.assertRaisesRegex(ValueError, "手稿"):
                verify(director, compiled["timeline"], cut)
        with self.assertRaisesRegex(ValueError, "--cut"):
            verify(compiled["director"], compiled["timeline"])

    def test_one_shot_group_cross_group_segment_and_group_across_segments(self):
        self.draft["groups"][0]["shots"] = [member("held", 28.6, 2)]
        self.draft["groups"][1]["shots"] = [member("in", 1.4, 1), member("out", 5, 1)]
        compiled = self.compile()
        segs = compiled["timeline"]["episodes"][0]["segments"]
        self.assertEqual([s["duration"] for s in segs], [30, 5])
        self.assertEqual([r["group"] for r in compiled["projection"]], ["G1", "G2", "G2"])
        self.assertEqual(IO.check_timeline(compiled["timeline"], [])["shots"], 3)
        self.assertEqual(GROUPS["verify"](compiled["director"], compiled["timeline"],
                         dict(compiled, plan=self.plan, manuscript=self.draft, voices=[]))["shots"], 3)

    def test_shared_boundary_shot_has_one_owner(self):
        self.plan["scenes"].append(dict(id="B", episode="E", source="text#line00001", staging="S",
                                        groups=[], shared_group="G2", points=[]))
        self.draft["groups"][1]["shots"].append(member("d", 5, 1))
        raw = self.raw + [{"location":"text#line00001", "text":"T1"}]
        DELIVERY["directing_plan"](self.plan, raw)
        compiled = self.compile()
        self.assertEqual(compiled["scenes"][1]["first_shot"], "M004")
        self.assertEqual(compiled["scenes"][1]["last_shot"], "M004")
        self.assertEqual(len(compiled["projection"]), 4)
        self.plan["scenes"][1]["shared_group"] = "G1"
        with self.assertRaisesRegex(ValueError, "相接"):
            DELIVERY["directing_plan"](self.plan, raw)

    def test_voice_across_cut_and_exact_fragments_across_generation_boundary(self):
        v = dict(id="V1", speaker="X", kind="Y", text="A B")
        a, b = self.draft["groups"][0]["shots"]
        c = self.draft["groups"][1]["shots"][0]
        a["playback"] = [dict(id="V1", start=11, end=31)]
        with self.assertRaisesRegex(ValueError, "30"):
            self.compile([v])
        a["playback"][0].update(end=30, text="A ")
        c["playback"] = [dict(id="V1", start=0, end=1, text="B")]
        result = self.compile([v])
        self.assertEqual(IO.check_timeline(result["timeline"], [v])["shots"], 3)
        self.assertEqual([s["voice_refs"] for g in result["director"]["groups"] for s in g["shots"]], [["V1"]] * 3)
        a["playback"][0]["text"] = "A"
        with self.assertRaisesRegex(ValueError, "Playback"):
            IO.check_timeline(self.compile([v])["timeline"], [v])

    def test_split_merge_and_renumbering_with_lineage(self):
        new = deepcopy(self.draft)
        new["groups"][0]["shots"].insert(1, member("insert", 2, 1))
        with self.assertRaisesRegex(ValueError, "前后"):
            DIRECT["change_history"](self.plan, self.plan, [], self.draft, new)
        change = [dict(before=["G1"], after=["G1"], reason="R")]
        DIRECT["change_history"](self.plan, self.plan, change, self.draft, new)
        compiled = DIRECT["compile_cut"](self.plan, new, [])
        self.assertEqual(compiled["projection"][-1]["shot"], "M004")
        revised = deepcopy(self.plan)
        revised["scenes"][0]["groups"] = [dict(self.plan["scenes"][0]["groups"][0], id="G12")]
        DIRECT["change_history"](self.plan, revised, [dict(before=["G1", "G2"], after=["G12"], reason="R")])

    def test_source_fact_can_span_groups_but_cannot_be_claimed_in_an_unassigned_group(self):
        scene = self.plan["scenes"][0]
        scene["points"] = [dict(id="F", basis=basis(), expect="Z")]
        with self.assertRaisesRegex(ValueError, "point_ids"):
            DELIVERY["directing_plan"](self.plan, self.raw)
        scene["groups"][0]["point_ids"] = ["F"]
        DELIVERY["directing_plan"](self.plan, self.raw)
        cut = dict(self.compile(), plan=self.plan, manuscript=self.draft)
        fake = {"F":{"2":["P001","S002","M003"]}}
        review = {"scene_reviews":[dict(scene_id="A", first_shot="M001", last_shot="M003")]}
        with self.assertRaisesRegex(ValueError, "剧情组"):
            DELIVERY["directed_delivery"](cut, {"scenes":[]}, review, {}, fake)
        scene["groups"][1]["point_ids"] = ["F"]
        DELIVERY["directed_delivery"](cut, {"scenes":[]}, review, {}, fake)

    def test_same_frame_and_explicit_cut_use_distinct_visible_occurrences(self):
        self.plan["scenes"][0]["points"] = [dict(id="p", basis=basis(), expect="Z", view="same_shot")]
        cut = self.compile()
        seg = cut["timeline"]["episodes"][0]["segments"][0]
        key = dict(episode="P001", segment=seg["id"], shot="M001")
        a, b = dict(key, quote="A", part="a"), dict(key, quote="B", part="b")
        point = dict(point_id="p", evidence=[a, b])
        review = dict(scene_reviews=[dict(scene_id="A", first_shot="M001", last_shot="M003", points=[point])])
        lines = {("P001", "S001", sid):["A", "B"] for sid in ("M001", "M002")}
        def check():
            return DELIVERY["storyboard_points"](self.plan, self.raw, review, cut["timeline"], lines, directed=True)
        proofs = check()
        prompt = dict(segment_reviews=[dict(episode="P001",segment="S001",point_evidence=[
            dict(a, point_id="p"), dict(b, point_id="p", quote="A")])])
        with self.assertRaisesRegex(ValueError, "分别"):
            DELIVERY["prompt_points"](proofs, prompt, lines, distinct_points={"p"})
        b["shot"] = "M002"
        with self.assertRaisesRegex(ValueError, "同框"):
            check()
        self.plan["scenes"][0]["points"][0]["view"] = "direct_cut"
        check()
        b["shot"] = "M001"
        with self.assertRaisesRegex(ValueError, "相邻"):
            check()


class DirectedBatch(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run = self.root/"batch"
        token = self.root/"token.txt"
        token.write_text("T0", encoding="utf8")
        # Exercise the persisted v0.3.2 route even when running under the new package.
        save = IO.save_state
        def begin_v032(run, state, **kw):
            if kw.get("operation") == "init":
                state.pop("review_version")
                state.update(directing_version=1, package_version="v0.3.2")
            return save(run, state, **kw)
        with patch.object(IO, "save_state", side_effect=begin_v032):
            IO.initialize(token, self.run)
        self.ack(1)
        self.write("translation-patch", dict(source_sha256=IO.sha(token), replacements=[]))
        self.write("voices", [])
        self.base_review = dict(complete_range="A", semantic_review=True, scope_review=True,
                                continuity_review=True, issues=[])
        dest = self.run/"deliverables"/IO.NAMES[1]
        IO.export(token, dest.with_suffix(".docx"), dest.with_suffix(".txt"))
        IO.commit(self.run, 1, self.write("review-1", self.base_review))
        self.ack(2)
        self.plan = plan()
        self.draft = manuscript()

    def write(self, name, value):
        path = self.run/"work"/(name + ".json")
        IO.atomic_json(path, value)
        return path

    def ack(self, stage):
        chunk = IO.read_chunk(self.run, stage, 1, 999)
        IO.acknowledge(self.run, stage, 1, chunk["end"], chunk["chunk_sha256"], "fixture")

    def test_first_review_precedes_final_and_preserves_a_problem_through_revisions(self):
        p = self.write("p", self.plan)
        m = self.write("m", self.draft)
        IO.source_plan(self.run, p)
        with self.assertRaisesRegex(ValueError, "时间线"):
            IO.first_cut(self.run, m, p)
        first = IO.first_cut(self.run, m)
        self.assertEqual(IO.first_cut(self.run, m), first)
        with self.assertRaisesRegex(ValueError, "first-read"):
            IO.final_cut(self.run, m)
        view = IO.first_view(self.run)
        self.assertIn("action-b", view)
        self.assertNotIn("staging-only", view)
        self.assertNotIn("QG1", view)
        self.assertEqual(IO.first_view(self.run, self.root/"view.txt")["first_cut_sha256"], first["sha256"])
        critique = dict(first_cut_sha256=first["sha256"], mode="self_read", scenes=[dict(
            scene="A", readback="R", shot="M002", quote="action-b", basis=basis(), status="revise", issue="I")])
        bad = dict(critique, first_cut_sha256="0"*64)
        with self.assertRaisesRegex(ValueError, "版本"):
            IO.first_read(self.run, self.write("bad", bad))
        with patch.object(IO, "_finish_pending", side_effect=RuntimeError("interrupted")):
            with self.assertRaises(RuntimeError):
                IO.first_read(self.run, self.write("r", critique))
        result = IO.first_read(self.run, self.write("r", critique))
        self.assertEqual(result["to_revise"], ["A"])
        final = IO.final_cut(self.run, m)
        cut = IO.load(self.run/final["snapshot"])
        timeline = IO.load(self.run/"work/timeline-stage2.json")
        self.assertEqual(cut["timeline"], timeline)
        # A retry reconstructs every derived file after an interrupted materialization.
        (self.run/"work/shot-order.json").unlink()
        self.assertEqual(IO.final_cut(self.run, m), final)
        self.assertTrue((self.run/"work/shot-order.json").is_file())
        board_lines = {("P001","S001","M002"): ["action-b"]}
        rows = dict(scene_reviews=[dict(scene_id="A",first_shot="M001",last_shot="M003")])
        with self.assertRaisesRegex(ValueError, "仍缺"):
            DELIVERY["directed_delivery"](cut, critique, rows, board_lines, {})
        rows["first_read_resolutions"]=[dict(scene="A", decision="D", episode="P001",segment="S001",
                                             shot="M002",quote="action-b")]
        DELIVERY["directed_delivery"](cut, critique, rows, board_lines, {})
        self.assertEqual(IO.current(self.run)["first_cut"]["sha256"], first["sha256"])
        state = IO.revise(self.run, 2, "R2")
        self.assertNotIn("final_cut", state)
        self.assertIn("first_read", state)
        self.assertTrue((self.run/state["revisions"][-1]["backup"]/final["snapshot"]).is_file())
        state = IO.revise(self.run, 1, "R1")
        for key in ("first_read", "first_cut", "source_plan", "final_cut"):
            self.assertNotIn(key, state)

    def test_pre_numbering_replan_and_singletons_can_pass_on_their_evidence(self):
        first_plan = IO.source_plan(self.run, self.write("plan", self.plan))
        new = deepcopy(self.plan)
        new["scenes"][0]["groups"][0]["payoff"] = "new"
        changes=self.write("c", [dict(before=["G1"],after=["G1"],reason="R")])
        revised = IO.source_plan(self.run, self.write("revised", new), changes)
        self.assertEqual(IO.source_plan(self.run, self.write("revised", new), changes), revised)
        state = IO.current(self.run)
        self.assertEqual(state["source_plan_history"][0]["path"], first_plan["snapshot"])
        self.draft["groups"][0]["shots"] = [member("one", 20, 2)]
        saved = IO.first_cut(self.run, self.write("m", self.draft))
        self.assertEqual(saved["reread_boundaries"], ["A"])
        row = dict(scene="A",readback="R", shot="M001",quote="action-one",basis=basis(),status="clear")
        review = dict(first_cut_sha256=saved["sha256"], mode="independent", scenes=[row])
        with self.assertRaisesRegex(ValueError, "boundary_read"):
            IO.first_read(self.run, self.write("r", review))
        row["boundary_read"] = "G1=Z1; G2=Z2"
        self.assertEqual(IO.first_read(self.run, self.write("r", review))["to_revise"], [])
        moved = self.root/"moved"
        self.run.rename(moved)
        self.assertEqual(IO.current(moved)["source_plan"]["path"], revised["snapshot"])

    def test_printed_data_must_come_from_frozen_final_through_both_commits(self):
        IO.source_plan(self.run, self.write("p", self.plan))
        m = self.write("m", self.draft)
        first = IO.first_cut(self.run, m)
        IO.first_read(self.run, self.write("r", dict(first_cut_sha256=first["sha256"], mode="self_read",
            scenes=[dict(scene="A",readback="R",shot="M001",quote="action-a",basis=basis(),status="clear")])))
        IO.final_cut(self.run, m)
        board = IO.load(self.run/"work/timeline-stage2.json")
        index = IO.load(SCRIPTS.parent/"references/reference-reading.json")
        for stage in (2,3):
            if stage == 3:
                self.ack(3)
                self.write("timeline-stage3", board)
            action, tail = ("动作", "镜末") if stage == 2 else ("主体动作", "切出画面")
            lines = ["制作集 P001 ｜ E"]
            def clock(n): return f"{int(n)//60}:{int(n)%60:02}"
            for seg in board["episodes"][0]["segments"]:
                lines.append(f"生成段 {seg['id']} ｜ {clock(seg['episode_start'])} 起 ｜ {seg['duration']} 秒")
                for s in seg["shots"]:
                    lines.extend([f"{s['id']} ｜ {clock(s['start'])}–{clock(s['end'])} ｜ {s['end']-s['start']} 秒",
                                  f"{action} {s['action']}", f"{tail} {s['cut_on']}"])
            body = self.root/f"layout{stage}.txt"
            body.write_text("\n".join(lines), encoding="utf8")
            dest = self.run/"deliverables"/IO.NAMES[stage]
            IO.export(body, dest.with_suffix(".docx"), dest.with_suffix(".txt"))
            key = dict(episode="P001",segment="S001",shot="M001",quote="action-a")
            roles = ["stage2_reference_1","stage2_reference_2","stage2_reference_3"] if stage == 2 else ["stage3_reference"]
            review = dict(self.base_review, reference_uses={role:dict(key, first=index[role]["passage"][0],
                          last=index[role]["passage"][1], decision="R") for role in roles}, cue_checks=[])
            if stage == 2:
                review["scene_reviews"]=[dict(scene_id="A", source="text#line00000", first_shot="M001",
                                              last_shot="M003", decision="R", evidence_shot="M001", quote="action-a")]
                groups = IO.load(self.run/"work/director-groups.json")
                altered = deepcopy(groups)
                altered["groups"][0]["members"].reverse()
                self.write("director-groups", altered)
                with self.assertRaisesRegex(ValueError, "手稿"):
                    IO.commit(self.run, stage, self.write("review", review))
                self.write("director-groups", groups)
            else:
                review["segment_reviews"] = [dict(episode="P001",segment=seg["id"],evidence="R",
                    evidence_shot=seg["shots"][0]["id"],quote=seg["shots"][0]["action"])
                    for seg in board["episodes"][0]["segments"]]
                variant = body.read_text(encoding="utf8").replace("切出画面 cue-a", "切出画面 alternate-a")
                with self.assertRaisesRegex(ValueError, "切出时刻"):
                    DELIVERY["check_printed"](variant, board, 3, cut_phrasings=[])
                DELIVERY["check_printed"](variant, board, 3, cut_phrasings=[
                    dict(shot="M001", cut_on="cue-a", quote="alternate-a")])
            committed = IO.commit(self.run, stage, self.write("review", review))
            self.assertEqual(committed["checks"]["directed_groups"]["shots"], 3)
        self.assertEqual(IO.current(self.run)["stages"]["3"]["status"], "complete")

    def test_archived_flat_contract_still_accepts_its_original_entrypoint(self):
        state = IO.current(self.run)
        state.pop("directing_version")
        state["package_version"] = "v0.3.1"
        IO.save_state(self.run, state)  # Isolate a pre-upgrade state using the same neutral tokens.
        old = {"scenes":[dict(id="A", source="text#line00000", points=[])]}
        IO.source_plan(self.run, self.write("old-plan", old))
        data = DIRECT["compile_cut"](self.plan, self.draft, [])
        saved = IO.first_cut(self.run, self.write("timeline", data["timeline"]), self.write("scenes", data["scenes"]))
        self.assertEqual(saved["shots"], 3)
        self.assertNotIn("manuscript", IO.load(self.run/saved["snapshot"]))
        self.assertEqual(IO.current(self.run)["package_version"], "v0.3.1")
