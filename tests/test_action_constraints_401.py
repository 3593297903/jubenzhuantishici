"""Original short rehearsals. Exercise the real compiler and the frozen take."""
import unittest

from test_viewing import DIRECT, LOC, VIEW, member, moment, scene, show


def rule(relation, action):
    return dict(relation=relation, action=action)


def move(aid, start, end, proof, *requires, **extra):
    return dict(id=aid, start=start, end=end, proof=proof, basis="排练估时",
                moment="W", requires=list(requires)) | extra


def prop(item="手机", side="甲.右手", until=None, owner=None):
    ref = {"with": owner} if owner else {"until": until}
    return dict(item=item, resource=side, **ref)


class Rehearsal(unittest.TestCase):
    def setUp(self):
        self.watch = moment("W", "经过", edit="start", reason="看清动作",
                            action_required=True)
        self.plan = dict(scenes=[scene("D", "G", LOC, "经过", [self.watch])])
        self.voices = []
        self.shot = member("手", 8, [], action="")
        self.manuscript = dict(groups=[dict(id="G", shots=[self.shot])])

    def take(self, *actions, version=2):
        self.shot["actions"] = list(actions)
        self.shot["action"] = "。".join(a["proof"] for a in actions if a["moment"] == "W")
        self.shot["shows"] = [show("W", "action", actions[0]["proof"])]
        if any(a["moment"] == "F" for a in actions):
            self.shot["shows"].append(show("F", "sound", "脆响"))
        cut = DIRECT["compile_cut"](self.plan, self.manuscript, self.voices, 4)
        cut.update(directing_version=4, plan=self.plan)
        if version:
            cut.update(review_version=version)
        VIEW["review_actions"](cut)
        return cut

    def test_clothing_tears_only_while_sliding_against_wall(self):
        wall = move("A1", .6, 2.3, "右肘贴墙")
        slide = move("A2", .7, 2.1, "向下滑动", rule("overlap_action", "A1"))
        tear = move("A3", 1.3, 2.3, "布料绷紧起裂",
                    rule("start_during_action", "A1"), rule("start_during_action", "A2"),
                    rule("finish_by_action", "A1"))
        self.take(tear, slide, wall)  # Dependencies are independent of entry order.
        for start, end, bad in [(.65, 1, "A2"), (2.1, 2.3, "A2"), (2.2, 2.3, "A2"),
                                (.7, 2.4, "A1")]:
            with self.subTest(start=start), self.assertRaisesRegex(ValueError, f"A3.*{bad}"):
                self.take(wall, slide, dict(tear, start=start, end=end))
        self.take(wall, slide, dict(tear, start=.7))
        with self.assertRaisesRegex(ValueError, "重叠"):
            self.take(wall, dict(slide, start=2.3, end=2.8))

    def test_contact_sound_has_one_trigger_and_can_decay_after_cut(self):
        self.plan["scenes"][0]["groups"][0]["attention"].append(
            dict(self.watch, id="F", edit="hold", channel="sound", change="脆响"))
        self.shot.update(sound="脆响", duration=4)
        self.manuscript["groups"][0]["shots"].append(
            member("余音", 2, [show("F", "sound", "余音")], sound="余音淡出"))
        cup = move("C", 3, 3.6, "杯底落定")
        ring = move("S", 3.6, .5, "脆响", rule("sound_at_end", "C"),
                    moment="F", end_member="余音", end_proof="余音淡出")
        cut = self.take(cup, ring)
        self.assertEqual(cut["actions"][-1]["end"], 4.5)
        lines = {("P001", "S001", "M001"): ["动作 杯底落定", "声音 脆响"],
                 ("P001", "S001", "M002"): ["声音 余音淡出"]}
        VIEW["printed"](cut, {}, lines)
        lines[("P001", "S001", "M001")][1] = "实际播放 V001 | 店员 | 现场对白 | 00:00–00:01 | “脆响”"
        with self.assertRaisesRegex(ValueError, "S.*proof"):
            VIEW["printed"](cut, {}, lines)
        self.take(cup, dict(ring, start=3, requires=[rule("sound_at_start", "C")]))
        self.take(cup, dict(ring, start=2, requires=[]))  # Independent offscreen lead.
        for start in (3.5, 3.7):
            with self.subTest(start=start), self.assertRaisesRegex(ValueError, "S.*C"):
                self.take(cup, dict(ring, start=start))
        with self.assertRaisesRegex(ValueError, "声音"):
            self.take(cup, move("P", 3.6, 3.9, "眨眼", rule("sound_at_end", "C")), ring)

    def test_motion_needs_declared_support_or_an_independent_cause(self):
        palm = move("P", 0, 2, "右手推车")
        cart = move("C", 0, 2, "车向前走", rule("supported_by", "P"))
        self.take(palm, cart, move("R", 2, 3, "车身靠惯性前滑，停在坡脚",
                                   rule("start_after_action", "P")))
        with self.assertRaisesRegex(ValueError, "支撑"):
            self.take(palm, dict(cart, end=2.1))
        with self.assertRaisesRegex(ValueError, "时空"):
            self.take(palm, dict(cart, scope="照片"))
        with self.assertRaisesRegex(ValueError, "支撑"):
            self.take(dict(palm, requires=[rule("supported_by", "C")]), cart)

    def test_phone_is_still_in_use_after_pickup_and_allows_answer(self):
        pick = move("P", 0, 1, "右手取手机", uses=[prop(until="R")])
        answer = move("A", 1, 2, "接听", uses=[prop(owner="P")])
        drop = move("R", 4, 5, "把手机放在桌上", uses=[prop(owner="P")])
        case = move("B", 2, 3, "右手拿箱", uses=["甲.右手"])
        self.take(pick, answer, drop, dict(case, start=5, end=6))
        self.take(pick, answer, drop, dict(case, scope="回忆"))
        self.take(pick, answer, drop, dict(case, uses=["乙.右手"]))
        self.take(dict(pick, uses=[prop(until="$end")]), answer)
        for variant in [case, dict(case, start=4.9, end=6),
                        dict(case, uses=[prop(item="箱子", owner="P")]),
                        dict(case, uses=[prop(until="$end")])]:
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                self.take(pick, answer, drop, variant)
        with self.assertRaisesRegex(ValueError, "占用"):
            self.take(dict(pick, uses=[prop(until="$end")]), case)
        with self.assertRaisesRegex(ValueError, "释放"):
            self.take(pick, answer)

    def test_transfer_moves_occupation_to_the_other_hand(self):
        first = move("P", 0, .5, "右手握住车把", uses=[prop("车", until="R")])
        grip = move("L", 1, 1.5, "左手也握稳", uses=[prop("车", "甲.左手", until="$end")])
        release = move("R", 1.5, 2, "右手松开", rule("start_after_action", "L"),
                       uses=[prop("车", owner="P")])
        reach = move("Q", 2, 3, "取票", uses=["甲.右手"])
        self.take(first, grip, release, reach)
        with self.assertRaisesRegex(ValueError, "占用"):
            self.take(first, grip, release, dict(reach, uses=["甲.左手"]))
        with self.assertRaisesRegex(ValueError, "必须等"):
            self.take(first, grip, dict(release, start=1.4), reach)

    def test_hold_crosses_cut_and_cannot_use_transient_string_for_known_holder(self):
        change = dict(scope="present", entity="手机", field="holder", before="桌上",
                      after="甲.右手", origin="source")
        pick = move("P", 0, 1, "右手取手机", uses=["甲.右手"], changes=[change])
        self.take(pick, version=None)  # Existing v0.4.0 takes keep their protocol.
        with self.assertRaisesRegex(ValueError, "持续占用"):
            self.take(pick)
        pick.update(uses=[prop(until="$end")])
        case = move("B", .1, 1, "拎箱", uses=["甲.右手"])
        self.manuscript["groups"][0]["shots"].append(
            member("反打", 3, [show("W", "action", "拎箱")], action="拎箱", actions=[case]))
        with self.assertRaisesRegex(ValueError, "M002.*占用"):
            self.take(pick)
        case.update(uses=["甲.左手"])
        self.take(pick)

    def test_cannot_borrow_wrong_hold_or_claim_twice(self):
        pick = move("P", 1, 2, "右手取手机", uses=[prop(until="R")])
        drop = move("R", 4, 5, "放稳", uses=[prop(owner="P")])
        touch = move("T", 2, 3, "翻看照片", uses=[prop(owner="P")])
        for bad in [dict(touch, uses=[prop(owner="X")]), dict(touch, uses=touch["uses"]*2),
                    dict(touch, scope="回忆"), dict(touch, start=.1), dict(touch, end=5.1),
                    dict(touch, uses=[{}]), dict(touch, uses=[prop(owner="P") | {"until": "R"}])]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.take(pick, drop, bad)
        for bad in [dict(drop, uses=[]), dict(drop, start=1.6), dict(drop, scope="回忆")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.take(pick, bad)

    def test_one_shot_question_requires_real_actor_timing_without_retrofit(self):
        self.voices = [dict(id="Q", text="Ready?", kind="画外", speaker="甲"),
                       dict(id="A", text="Yes.", kind="现场对白", speaker="乙")]
        self.shot["playback"] = [dict(id="Q", start=1, end=3), dict(id="A", start=4, end=5)]
        self.watch.update(voice=dict(id="Q", phrase="Ready?", relation="after"))
        early = move("B", .1, .8, "乙回答")
        legacy = self.take(early, version=None)
        self.assertNotIn("scope", legacy["actions"][0])
        with self.assertRaisesRegex(ValueError, "Q"):
            self.take(early)
        after = dict(relation="start_after_voice", voice="Q")
        reply = dict(relation="during_voice", voice="A")
        with self.assertRaisesRegex(ValueError, "提前"):
            self.take(dict(early, requires=[after, reply]))
        self.take(dict(early, start=4, end=4.7, requires=[after, reply]))
        with self.assertRaisesRegex(ValueError, "Z.*Q"):
            self.take(dict(early, start=4, end=4.7, requires=[after, reply]),
                      move("Z", 4.3, 4.7, "压低声音"))
        with self.assertRaisesRegex(ValueError, "重叠"):
            self.take(dict(early, start=3, end=4, requires=[after, reply]))
        with self.assertRaisesRegex(ValueError, "Q"):
            self.take(dict(early, start=2, end=2.7,
                           requires=[dict(relation="after_phrase", voice="Q", phrase="Ready?")]))
        # Interrupt on a word the listener has already heard.
        self.voices[0]["text"] = "All ready?"
        self.watch.update(voice=dict(id="Q", phrase="All", relation="during"))
        self.shot["playback"][1].update(start=2.3, end=3.3)
        cue = dict(relation="after_phrase", voice="Q", phrase="All",
                   offset=.6, time_basis="试读")
        self.take(dict(early, start=2.3, end=2.9, requires=[cue, reply]))
        with self.assertRaisesRegex(ValueError, "Q"):
            self.take(dict(early, start=3, end=3.2, requires=[cue, reply]))
