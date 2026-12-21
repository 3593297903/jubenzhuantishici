"""New-batch regression cases for heard words, visible reactions, and blind readback."""
from copy import deepcopy
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/short-drama-script-to-video-5-30s/scripts"
IO = run_path(str(SCRIPTS / "workflow_io.py"))
DIRECT = run_path(str(SCRIPTS / "directed_cut.py"))
VERIFY = run_path(str(SCRIPTS / "verify_delivery.py"))
VIEW = VERIFY["VIEW"]
LOC = "text#line00000"
LOC2 = "text#line00001"


def historical_batch(source, run, directing, version):
    """Build the pre-review fixture at revision one, never relabel a live state."""
    namespace = IO["initialize"].__globals__
    save = namespace["save_state"]
    def initial(folder, state, **kwargs):
        assert kwargs["operation"] == "init"
        state.pop("review_version")
        state.update(directing_version=directing, package_version=version)
        return save(folder, state, **kwargs)
    with patch.dict(namespace, save_state=initial):
        return IO["initialize"](source, run)


def basis(quote, loc=LOC):
    return [{"source": loc, "quote": quote}]


def moment(mid, quote, loc=LOC, **extra):
    return dict(id=mid, basis=basis(quote, loc), trigger=quote, subject="台上物件",
                change=quote, channel="picture", **extra)


def show(mid, field, quote):
    return dict(moment=mid, field=field, quote=quote)


def member(key, duration, shows, **fields):
    all_fields = {f: f + "-" + key for f in DIRECT["FIELDS"]}
    return dict(all_fields | fields, key=key, duration=duration, shows=shows, cut_on="手离开台面")


def scene(sid, gid, loc, text, steps):
    return dict(id=sid, episode="E1", source=loc, staging="按原文先后演完", points=[],
                groups=[dict(id=gid, question="她现在在等什么", trigger=text, payoff="有了答复",
                             basis=basis(text, loc), attention=steps)])


class WatchMoments(unittest.TestCase):
    def test_one_held_frame_two_offscreen_lines_and_parallel_or_silent_moments(self):
        voices = [dict(id="V1", text="Hold.", speaker="工头", kind="现场对白"),
                  dict(id="V2", text="Go home.", speaker="工头", kind="现场对白")]
        steps = [moment("W1", "等", voice={"id":"V1","phrase":"Hold."}),
                 moment("W2", "松", voice={"id":"V2","phrase":"home"})]
        plan = {"scenes":[scene("A","G",LOC,"等",steps)]}
        raw = [{"location":LOC,"text":"她等，听完才松。"}]
        VERIFY["directing_plan"](plan, raw, 2, voices)
        hold = member("stay",20.8,[show("W1","action","扣着"),show("W2","visible","松开")],
                      action="她的手扣着把手",visible="指节终于松开",sound="工头在门外继续说",
                      playback=[dict(id="V1",start=0,end=6),dict(id="V2",start=8,end=19)])
        draft = {"groups":[{"id":"G","shots":[hold]}]}
        cut = DIRECT["compile_cut"](plan,draft,voices,2)
        self.assertEqual(cut["projection"][0]["through"],2)
        self.assertEqual(IO["check_timeline"](cut["timeline"],voices)["shots"],1)
        self.assertEqual(len(cut["director"]["voices"]),2)
        copied = deepcopy(hold)
        copied["shows"][1] = show("W2", "action", "扣着")
        with self.assertRaisesRegex(ValueError, "分别指认"):
            DIRECT["compile_cut"](plan, {"groups": [dict(id="G", shots=[copied])]}, voices, 2)
        for reason in ("lost","wrong-type","false-quote","legacy","bad-trigger"):
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                bad, p = deepcopy(draft), deepcopy(plan)
                s = bad["groups"][0]["shots"][0]
                if reason == "lost": s["shows"].pop(0)
                if reason == "wrong-type": s["shows"][0] = show("W1","sound","工头")
                if reason == "false-quote": s["shows"][0]["quote"]="未写入"
                if reason == "legacy": s["through"]=2
                if reason == "bad-trigger": p["scenes"][0]["groups"][0]["attention"][1]["voice"]["phrase"]="leave"
                VERIFY["directing_plan"](p,raw,2,voices)
                DIRECT["compile_cut"](p,bad,voices,2)

    def test_one_utterance_across_cuts_and_packs_uses_the_correct_fragment(self):
        voices=[dict(id="V",speaker="乙",kind="现场对白",text="First. Next.")]
        a=moment("W1","原话",voice={"id":"V","phrase":"First."})
        b=moment("W2","原话",voice={"id":"V","phrase":"Next."})
        plan={"scenes":[scene("A","G",LOC,"原话",[a,b])]}
        one=member("speaker",28.6,[show("W1","visible","visible-speaker")],
                   playback=[dict(id="V",start=28,end=30,text="First. ")])
        two=member("listener",1.4,[show("W1","visible","visible-listener")])
        three=member("paper",5,[show("W2","visible","visible-paper")],
                     playback=[dict(id="V",start=0,end=3,text="Next.")])
        draft={"groups":[{"id":"G","shots":[one,two,three]}]}
        cut=DIRECT["compile_cut"](plan,draft,voices,2)
        self.assertEqual([s["duration"] for s in cut["timeline"]["episodes"][0]["segments"]],[30,5])
        self.assertEqual(IO["check_timeline"](cut["timeline"],voices)["shots"],3)
        self.assertEqual([p["through"] for p in cut["projection"]],[1,1,2])
        b["voice"]["phrase"]="First."
        with self.assertRaisesRegex(ValueError,"声窗"): DIRECT["compile_cut"](plan,draft,voices,2)

    def test_picture_proof_cannot_be_read_from_audio_notes_or_headers(self):
        for line in ("原声 V1 | 甲 | 现场对白 | 00:01—00:04 | “握着｜动作 放开”",
                     "导演备注 握着｜动作 放开","声音 他在说放开","段首 物品已放开"):
            self.assertFalse(VIEW["printed_field"](line,"picture","放开"))
        self.assertTrue(VIEW["printed_field"]("运镜 固定｜表情与反应 她慢慢放开","picture","慢慢放开"))
        self.assertTrue(VIEW["printed_field"]("原声 V1 | 甲 | 现场对白 | 00:01—00:04 | “Hold.”","sound","Hold."))

    def test_two_distinct_changes_cannot_both_borrow_the_same_final_sentence(self):
        steps=[moment("W1","手轮"),moment("W2","钥匙")]
        cut={"plan":{"scenes":[scene("A","G",LOC,"手轮",steps)]},
             "projection":[{"shot":"M001","shows":[show("W1","visible","白线停住"),show("W2","action","手离开钥匙")]}]}
        key=("P001","S001","M001")
        wording=[dict(shot="M001",moment=m["id"],quote="她听完") for m in steps]
        with self.assertRaisesRegex(ValueError,"分别指认"):
            VIEW["printed"](cut,dict(watch_phrasings=wording),{key:["动作 她听完"]})
        wording[1]["quote"]="钥匙留在桌面"
        self.assertEqual(len(VIEW["printed"](cut,dict(watch_phrasings=wording),
                          {key:["动作 她听完，钥匙留在桌面"]})),2)


class PerformanceActions(unittest.TestCase):
    def setUp(self):
        self.a = dict(id="A4", moment="W4", start=.2, end=2.9, basis="text_estimate",
                      proof="梅替她合上手", requires=[dict(relation="finish_before_voice", voice="V2")],
                      changes=[dict(scope="present", entity="key", field="holder", before="梅",
                                    after="艾", origin="source")], keep_together=True)
        self.one = member("counter", 5.2, [show("W4", "action", "合上")], action="梅替她合上手，撤回手。",
                          actions=[self.a], playback=[dict(id="V2", start=3.2, end=4.9)])
        self.two = member("after", 5, [show("W5", "action", "松开")], action="她松开手")
        self.steps = [moment("W4", "钥匙", edit="start", reason="先看交接", action_required=True),
                      moment("W5", "松开", edit="cut", reason="手心细节")]
        self.plan = {"scenes": [scene("A", "G", LOC, "钥匙", self.steps)]}
        self.voices = [dict(id="V2", text="Go. Go.", speaker="梅", kind="现场对白")]
        self.draft = {"groups": [dict(id="G", shots=[self.one, self.two])]}

    def compile(self):
        return DIRECT["compile_cut"](self.plan, self.draft, self.voices, 4)

    def test_action_required_and_local_intervals(self):
        source = [{"location": LOC, "text": "她交出钥匙，又松开手。"}]
        VERIFY["directing_plan"](self.plan, source, 4, self.voices)
        with self.assertRaises(ValueError):
            VERIFY["directing_plan"](self.plan, source, 3, self.voices)
        self.assertEqual(self.compile()["actions"][0]["shot"], "M001")
        for changes in [dict(start=-.1), dict(end=5.3), dict(min_seconds=2.8), dict(proof="不存在"),
                        dict(end=True), dict(moment="W5"), dict(basis=""), dict(end=float("nan"))]:
            self.one["actions"] = [self.a | changes]
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.compile()
        self.one["actions"] = []
        with self.assertRaisesRegex(ValueError, "没有登记"):
            self.compile()

    def test_voice_prerequisite_and_whole_line_end(self):
        self.one["playback"][0]["start"] = 2.0
        with self.assertRaisesRegex(ValueError, "还差 0.9 秒"):
            self.compile()
        self.a["requires"][0]["relation"] = "start_after_voice"
        with self.assertRaisesRegex(ValueError, "整句话尾"):
            self.compile()
        self.a.update(start=4.9, end=5.2)
        self.compile()
        self.a["requires"][0]["relation"] = "during_voice"
        with self.assertRaisesRegex(ValueError, "未与实际播放区间重叠"):
            self.compile()

    def test_phrase_requires_disambiguation_and_measured_offset_or_reread(self):
        rule = self.a["requires"][0]
        rule.update(relation="after_phrase", phrase="Go")
        self.a.update(start=4.3, end=4.9)
        with self.assertRaisesRegex(ValueError, "occurrence"):
            self.compile()
        rule["occurrence"] = 2
        self.assertIn("无可靠词级时间", self.compile()["warnings"][0])
        rule.update(offset=1.4, time_basis="试读")
        with self.assertRaisesRegex(ValueError, "动作先于触发词"):
            self.compile()
        rule.update(offset=1.1)
        self.assertFalse(self.compile()["warnings"])

    def test_sequential_and_parallel_actions(self):
        self.a["uses"] = ["梅.right"]
        second = dict(id="A5", moment="W4", start=2.7, end=3.2, proof="撤回手", basis="text_estimate",
                      requires=[dict(relation="start_after_action", action="A4")])
        self.one["actions"].append(second)
        with self.assertRaisesRegex(ValueError, "必须等 A4 完成"):
            self.compile()
        second.update(requires=[], uses=["梅.right"])
        with self.assertRaisesRegex(ValueError, "同时占用"):
            self.compile()
        second.update(uses=["梅.left"])
        self.compile()
        second.update(start=2.9, uses=["梅.right"])
        self.compile()

    def test_phrase_belongs_to_a_later_voice_fragment(self):
        self.one["playback"] = [dict(id="V2", start=.4, end=1.2, text="Go. ")]
        self.two["playback"] = [dict(id="V2", start=3.2, end=4.9, text="Go.")]
        self.draft["voice_exceptions"] = {"V2": dict(mode="semantic_pause", reason="两声催促间等她伸手")}
        rule = self.a["requires"][0]
        rule.update(relation="after_phrase", phrase="Go", occurrence=2)
        self.a.update(start=1.5, end=2.5)
        with self.assertRaisesRegex(ValueError, "早于听到"):
            self.compile()
        rule.update(offset=.7, time_basis="试读")
        with self.assertRaisesRegex(ValueError, "不在对应话音片段"):
            self.compile()
        self.two["actions"] = self.one.pop("actions")
        self.a.update(moment="W5", proof="松开", start=4.9, end=5)
        self.steps[0]["action_required"] = False
        rule.update(offset=9.7)
        self.compile()

    def test_same_state_can_be_observed_twice_but_not_changed_in_parallel(self):
        state = self.a["changes"][0]
        state["before"] = state["after"]
        second = dict(id="A5", moment="W4", start=.8, end=2, proof="撤回手",
                      basis="text_estimate", changes=[state.copy()])
        self.one["actions"].append(second)
        self.compile()
        second["changes"][0]["after"] = "桌上"
        with self.assertRaisesRegex(ValueError, "同时改写同一状态"):
            self.compile()

    def test_state_inheritance_across_episodes_and_independent_flashback(self):
        self.plan["scenes"].append(scene("B", "G2", LOC2, "松开", self.steps[1:]) | {"episode": "E2"})
        self.steps[1]["edit"] = "start"
        del self.steps[1:]
        self.draft["groups"][0]["shots"].pop()
        self.draft["groups"].append(dict(id="G2", shots=[self.two]))
        state = dict(self.a["changes"][0], before="艾", after="桌上")
        self.two["actions"] = [dict(id="A5", moment="W5", start=.1, end=2, proof="松开手",
                                    basis="text_estimate", changes=[state],
                                    requires=[dict(relation="start_after_action", action="A4")])]
        self.assertEqual(self.compile()["actions"][1]["start"], 5.3)
        state["before"] = "梅"
        with self.assertRaisesRegex(ValueError, "与之前 A4 留下的"):
            self.compile()
        state["scope"] = "flashback"
        self.compile()

    def test_cross_shot_boundary_and_both_printed_proofs(self):
        self.a.update(end_member="after", end=1, end_proof="她松开手", requires=[])
        cut = self.compile()
        self.assertEqual(cut["actions"][0]["end"], 6.2)
        self.assertEqual(cut["order"]["packing"]["forbidden"], {"M001": ["A4"]})
        cut.update(directing_version=4, plan=self.plan)
        lines = {("P", "S", "M001"): ["动作 梅替她合上手"],
                 ("P", "S", "M002"): ["动作 她将手松开", "声音 她松开手"]}
        with self.assertRaisesRegex(ValueError, "end_proof"):
            VIEW["printed"](cut, {}, lines)
        review = {"action_phrasings": [dict(id="A4", shot="M002", quote="她将手松开")]}
        VIEW["printed"](cut, review, lines)
        lines["P", "S", "M001"] = ["动作 合上"]
        with self.assertRaisesRegex(ValueError, "找不到动作 proof"):
            VIEW["printed"](cut, review, lines)
        self.a["end_proof"] = "梅替她合上手"
        with self.assertRaisesRegex(ValueError, "end_proof"):
            self.compile()


class ReadBothVersions(unittest.TestCase):
    def test_freeze_new_reads_report_absence_resolve_two_findings_and_print_both_stages(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            run = root/"作品"
            source = root/"原稿.txt"
            source.write_text("轮缘停稳。\n钥匙留在桌上。",encoding="utf8")
            def save(name, obj):
                p=root/(name+".json")
                IO["atomic_json"](p,obj)
                return p
            def ack(stage):
                r=IO["read_chunk"](run,stage,1,1000)
                IO["acknowledge"](run,stage,1,r["end"],r["chunk_sha256"],"逐场")
            # This historical batch keeps v0.3.3's two-reader format under the current package.
            historical_batch(source, run, 2, "v0.3.3")
            ack(1)
            IO["atomic_json"](run/"work/translation-patch.json",dict(source_sha256=IO["sha"](source),replacements=[]))
            IO["atomic_json"](run/"work/voices.json",[])
            def export(stage, body):
                dest=run/"deliverables"/IO["NAMES"][stage]
                with TemporaryDirectory(dir=root) as scratch:
                    doc, txt = Path(scratch)/"稿.docx", Path(scratch)/"稿.txt"
                    IO["export"](body,doc,txt)
                    doc.replace(dest.with_suffix(".docx"))
                    txt.replace(dest.with_suffix(".txt"))
            export(1,source)
            review=dict(complete_range="全场",semantic_review=True,scope_review=True,continuity_review=True,issues=[])
            IO["commit"](run,1,save("基本审读",review))
            ack(2)
            a=scene("A","G",LOC,"轮缘",[moment("W","轮缘")])
            a["last_source"]=LOC2
            plan={"scenes":[a]}
            old=member("wheel",9,[show("W","action","轮缘停稳")],action="轮缘停稳")
            draft={"groups":[dict(id="G",shots=[old])]}
            IO["source_plan"](run,save("原场",plan))
            first=IO["first_cut"](run,save("首排",draft))
            self.assertNotIn("她现在在等什么",IO["first_view"](run))
            notes={"scenes":[dict(id="观察者的场",source=LOC,last_source=LOC2,points=[
                dict(id="O1",basis=basis("轮缘"),expect="停下"),
                dict(id="O2",basis=basis("钥匙",LOC2),expect="看到钥匙落在哪里")])]}
            screen={"scenes":[dict(scene=1,shot="M001",field="action",quote="轮缘停稳",readback="轮子停了")]}
            finds=[dict(id="F1",observation="O1",status="revise",channel="picture",decision="补明停稳的位置",
                        shot="M001",field="action",quote="轮缘停稳"),
                   dict(id="F2",observation="O2",status="missing",channel="picture",decision="镜内没有钥匙")]
            raw=IO["first_read"](run,save("源",notes),"source")
            brief=dict(mode="self_read",first_cut_sha256=first["sha256"],source_read_sha256=raw["sha256"],findings=finds)
            with self.assertRaisesRegex(ValueError,"分别封存"):
                IO["first_read"](run,save("早了",brief))
            view=IO["first_read"](run,save("画",screen),"screen")
            brief["screen_read_sha256"]=view["sha256"]
            with self.assertRaisesRegex(ValueError,"未经对读"):
                IO["first_read"](run,save("漏了",dict(brief,findings=finds[:1])))
            first_read=IO["first_read"](run,save("对读",brief))
            self.assertEqual(first_read["to_revise"],["F1","F2"])
            self.assertEqual(IO["first_read"](run,save("对读",brief)),first_read)
            plan["scenes"][0]["groups"][0]["attention"].append(moment("K","钥匙",LOC2))
            old["action"]="白线上的轮缘停稳，钥匙留在桌面。"
            old["shows"].append(show("K","action","钥匙留在桌面"))
            draft["changes"]=[dict(before=["G"],after=["G"],reason="补拍同框钥匙")]
            fin=IO["final_cut"](run,save("二稿",draft),save("修订原场",plan))
            self.assertEqual(fin["shots"],1)
            time=IO["load"](run/"work/timeline-stage2.json")
            idx=IO["load"](SCRIPTS.parent/"references/reference-reading.json")
            st=IO["current"](run)
            src=st["source_read"]
            for stage in (2,3):
                if stage==3:
                    ack(3)
                    IO["atomic_json"](run/"work/timeline-stage3.json",time)
                act,tail=("动作","镜末") if stage==2 else ("主体动作","切出画面")
                body=root/f"稿{stage}.txt"
                text=("制作集 P001 ｜ E1\n生成段 S001 ｜ 00:00 起 ｜ 9 秒\nM001 ｜ 00:00–00:09 ｜ 9 秒\n"
                      +act+" 白线上的轮缘停稳，钥匙留在桌面。\n"+tail+" 手离开台面")
                body.write_text(text,encoding="utf8");export(stage,body)
                key=dict(episode="P001",segment="S001",shot="M001",quote="轮缘停稳")
                roles=["stage2_reference_1","stage2_reference_2","stage2_reference_3"] if stage==2 else ["stage3_reference"]
                rr=dict(review,cue_checks=[],reference_uses={role:dict(key,first=idx[role]["passage"][0],
                        last=idx[role]["passage"][1],decision="守住物证") for role in roles})
                if stage==2:
                    rr["scene_reviews"]=[dict(source=LOC,scene_id="A",first_shot="M001",last_shot="M001",
                                               decision="增加同框物证",evidence_shot="M001",quote="轮缘停稳")]
                    r1=dict(finding="F1",scene="A",decision="保留已停的轮缘",shot="M001",moment="W")
                    r2=dict(r1,finding="F2",decision="同框出现钥匙",moment="K")
                    with self.assertRaisesRegex(ValueError,"未逐项"):
                        IO["commit"](run,2,save("少一条",dict(rr,first_read_resolutions=[r1])))
                    with self.assertRaisesRegex(ValueError,"漏拍的原文"):
                        IO["commit"](run,2,save("错据",dict(rr,first_read_resolutions=[r1,dict(r2,moment="W")])))
                    rr["first_read_resolutions"]=[r1,r2]
                else:
                    rr["segment_reviews"]=[dict(episode="P001",segment="S001",evidence="物证同框",
                                                evidence_shot="M001",quote="轮缘停稳")]
                    body.write_text(text.replace("钥匙留在桌面。","").replace(tail+" ","声音 钥匙留在桌面\n"+tail+" "),encoding="utf8")
                    export(stage,body)
                    with self.assertRaisesRegex(ValueError,"picture"):
                        IO["commit"](run,stage,save("错栏",rr))
                    body.write_text(text.replace("钥匙留在桌面","钥匙仍躺在台面"),encoding="utf8")
                    export(stage,body)
                    rr["watch_phrasings"]=[dict(shot="M001",moment="K",quote="钥匙仍躺在台面")]
                result=IO["commit"](run,stage,save("验收",rr))
                self.assertEqual(result["status"],"complete")
            moved=root/"迁移后"
            run.rename(moved)
            self.assertEqual(IO["current"](moved)["source_read"],src)
            st=IO["revise"](moved,2,"复核")
            self.assertIn("screen_read",st)
            st=IO["revise"](moved,1,"译稿更新")
            self.assertNotIn("screen_read",st)
            self.assertTrue((moved/st["revisions"][-1]["backup"]/src["path"]).is_file())
