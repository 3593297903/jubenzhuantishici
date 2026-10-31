import json
import re
from pathlib import Path

root = Path(r'E:\shju\outputs\魔法学院零分女孩_20261031\work')
data = json.loads((root / 'input-map.json').read_text(encoding='utf-8'))
records = data['records']
# All English below is model-authored. The code only locates and serializes
# these reviewed selections; it does not translate or classify source text.
translations = {
370: "Ms. Grey! I can't hold it much longer!",
379: "Don't panic. Hold steady!",
381: "Claire, keep it pointed the same way for now. Listen to me.",
387: "There's no one over there. Fire it into the middle of that clearing!",
392: "Aah!",
402: "Get down!",
412: "All I cast... was an ordinary fireball.",
414: "Lia, did you make it bigger just now?",
422: "What's wrong, Lia?",
425: "I don't know... I don't know what happened.",
429: "I was trying to make it smaller...",
431: "I didn't know it would turn into that...",
438: "Are you hurt anywhere?",
440: "I almost hurt you...",
442: "I'm not blaming you. I'm worried about you.",
446: "You don't have to explain right now. Let's get you feeling calm first.",
448: "Look at me. Breathe slowly.",
455: "Are you okay, Lia?",
459: "Just tell me what you remember.",
462: "I think... I got distracted.",
471: "What were you thinking about when you got distracted?",
473: "I was thinking... she can still use magic. I didn't make her magical power disappear. Maybe I really can help Claire.",
476: "I just looked at her for a second.",
478: "Then she called out to me, and that was when I noticed how big the fireball had gotten.",
480: "But I wasn't thinking about making the fireball smaller anymore.",
484: "I wasn't using any more magical power. I kept it the same as before.",
486: "But it suddenly got stronger. That's why I almost lost control of it.",
490: "It looks like you may be able to do more than make magic smaller. You can make it bigger, too.",
492: "Your ability was still affecting the fireball when you got distracted. That may have been when your control slipped.",
494: "But I really don't know how I made it bigger.",
497: "Then let's write that down for now. We can take our time figuring out why later.",
501: "Rest for today. We'll look for a way tomorrow.",
505: "We'll do it together again tomorrow.",
510: "Okay.",
518: "Claire, I hear you chose that girl who scored zero on the magic test as your partner?",
519: "Yes, Father.",
521: "You're an Ashford, and you've inherited our family's Eye of Observation. Why would you team up with a girl who can't even use magic?",
523: "But Father, Lia isn't what you think she is.",
524: "Whatever she's like, she's a student who scored zero on the magic test. You're one of this family's heirs. What will people think?",
526: "She saved me, and I believe in her.",
528: "Enough! I order you to choose a different partner tomorrow.",
529: "But I already promised Lia.",
532: "Claire! You'd defy me for that zero-score girl?",
534: "Father, I've made up my mind! I'm teaming up with Lia!",
535: "Then don't expect me to fix things for you if something goes wrong!",
537: "I won't!",
543: "Headmaster, we've made a new discovery about Lia's ability.",
545: "What have you discovered?",
546: "Lia doesn't make other people's magic fail or disappear. She can make it smaller.",
548: "Smaller?",
549: "Yes. She can shrink magic until ordinary people can't see it with the naked eye. That's why everyone, including Lia herself, thought it had disappeared. But it's actually still there.",
553: "But we discovered something else today, too.",
555: "What is it?",
556: "It seems Lia can do more than make magic smaller... She can make it bigger, too.",
558: "What?! She can make magic bigger, too?",
559: "Yes. During training today, she accidentally made an ordinary fireball Claire had cast ten times its original size.",
560: "Ten times?!",
561: "In the end, we had no choice but to fire it into a clearing. It had ten times the power, too. Fortunately, no one was hurt.",
566: "Grey, don't tell anyone else about this for now.",
567: "Headmaster?",
568: "We still don't fully understand Lia's ability. If word gets out now, it'll only cause more trouble.",
570: "Keep observing her. See just how far her ability can go. But make sure you stay safe.",
571: "Understood, Headmaster.",
583: "Why is she still sitting here?",
584: "Who knows? She can't even find a sponsor, anyway.",
589: "Claire, you're not really still going to team up with that zero-score girl, are you?",
591: "You're an Ashford. Aren't you afraid you'll embarrass your family by teaming up with her?",
596: "Good morning, Lia.",
598: "Good morning, Claire.",
605: "Claire, what's wrong?",
607: "Huh? What's wrong?",
608: "You look like something's on your mind. Did something happen?",
611: "It's nothing. Don't worry.",
614: "Then... are we still practicing together today?",
616: "Of course.",
617: "Really?",
619: "Didn't we already agree to be partners?",
621: "Yeah!",
629: "That fireball was too dangerous last time. Today we'll use a different spell.",
631: "This time, I'll cast and control the magic. Claire will observe.",
635: "This is the most basic Rock Bolt spell. Lia, try to remember how you made the fireball bigger last time. This time, our goal is to make it bigger.",
637: "Okay, Ms. Grey.",
645: "It got smaller again.",
647: "Why did it get smaller again...",
650: "It's all right. Try again.",
655: "Ms. Grey, I'm trying so hard to remember...",
656: "Don't rush. You did it without meaning to before. We still need to take our time figuring out why it happened.",
662: "Ms. Grey, I'd like to try again.",
664: "All right.",
669: "Since it happened before because I wanted to help Claire practice her magic, this time I'll try helping Ms. Grey practice hers and make her rock bolt stronger.",
674: "Ms. Grey! It's really getting bigger this time!",
683: "Ten times!",
685: "It really worked...",
689: "Twenty times!",
693: "Ms. Grey, your hand is shaking!",
695: "I can still hold it.",
697: "Lia, don't stop. Keep going!",
704: "Thirty times... forty times...",
706: "Fifty times!",
711: "No... I can't hold it much longer!",
713: "Ms. Grey!",
716: "Get back! I'm going to fire it!",
}

patches = []
voices = []
for index, after in translations.items():
    record = records[index]
    text = record['text']
    if index == 669:
        start, end = 0, len(text)
        speaker, kind = '莉娅', '内心独白'
    else:
        start = text.index('“') + 1
        end = text.index('”', start)
        matches = re.findall(r'(克莱尔|格蕾|莉娅|艾德蒙|校长|维克托|薇拉)(?:（[^）]*）|小声说)?：', text[:start])
        assert matches, (index, text)
        speaker, kind = matches[-1], '同期对白'
    ident = f'V{index:05d}'
    before = text[start:end]
    patches.append(dict(id=ident, location=record['location'], start=start, end=end, before=before, after=after))
    voices.append(dict(id=ident, origin='original', source_locations=[f"{record['location']}:{start}-{end}"], speaker=speaker, kind=kind, text=after))

result = dict(source_sha256=data['sha256'], completed_range='p00370–p00739', replacements=patches, voices=voices,
    review=dict(semantic_review=True, scope_review=True, continuity_review=True,
        evidence=['完整读取原稿p00000–p01109及阶段一指令。', '逐条连读本范围全部对白，核对否定、猜测、倍数、因果、父女称呼及说话人。',
                  'p00518与p00521仅替换动作描述内引号中的实际话音。',
                  'p00668明确以专心想着引出p00669，后者按莉娅内心独白翻译；p00659–660仅回忆描写不作旁白。',
                  'p00462和p00556等不确定措辞保留，十倍及五十倍未作体积单位推算。'], issues=[]))
(root/'translation-b.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(len(patches), len(voices))
