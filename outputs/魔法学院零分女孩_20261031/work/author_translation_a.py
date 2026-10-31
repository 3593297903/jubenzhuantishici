import json
from pathlib import Path

run = Path(r'E:\shju\outputs\魔法学院零分女孩_20261031')
data = json.loads((run/'work/input-map.json').read_text(encoding='utf-8'))
# Model-authored translations, keyed to paragraphs individually selected after full reading.
translations = {
6: "That's her. She got a zero on the entrance magic test.",
7: "I heard she can make other people's magic stop working.",
8: "She can't even use magic. What good is that?",
14: "Lia, you scored full marks in your academic subjects and magic theory. Your total meets our admission requirements. Now we'll test your magic.",
18: "Release a little of your own magic into the testing port. Any kind will do.",
24: "Can I try again?",
25: "Of course. Take your time.",
31: "No magical energy output detected.",
33: "It really is zero...",
41: "Although your total score meets the admission requirements, you scored zero on the magic test. The academy will let you attend on a trial basis. But before you can formally enroll, you'll need a qualified guarantor.",
43: "Okay.",
44: "You can apply to a family or teacher willing to act as your guarantor. A qualified individual willing to take responsibility for your care and training can also do it.",
49: "Zero on the magic test?",
50: "I passed my academic subjects and theory.",
52: "We also have to consider a student's ability to cast spells.",
57: "You're the child who can make other people's magic stop working?",
59: "Sometimes... But I never meant to hurt anyone.",
60: "Our family has children here too. We can't take that risk.",
65: "We've already heard about your situation. I'm sorry. Please find someone else.",
71: "There's still a month until the deadline. Put the form away for now.",
84: "All her guarantor applications have been returned. A few families have even asked the academy to suspend her classes.",
86: "Which school rule has she broken?",
87: "None. They're worried she'll affect the other students and leave them unable to use magic ever again.",
89: "Her trial period isn't over. Let her attend her classes as usual for now.",
91: "What if those families ask again?",
92: "Tell them these are the school rules. They can't be changed.",
94: "Also, if anyone privately attacks her with magic or uses it to test her, stop them immediately. If anything unusual happens, tell me right away.",
95: "All right. I'll see to it.",
107: "She actually showed up for class.",
108: "Didn't they say she couldn't even find a guarantor?",
109: "She's only here on a trial basis. Let's see how long she lasts.",
125: "Quiet.",
132: "Next, we'll be doing a partner magic assessment.",
134: "The assessment will mainly cover releasing and controlling magic, and how well you work together.",
136: "You may start choosing your partners now.",
140: "Let's be partners!",
141: "Sure!",
147: "Um... Would you be my partner?",
149: "Sorry, I already have a partner.",
151: "Okay...",
154: "You're not thinking of teaming up with me, are you?",
156: "You can't even cast the simplest spell. Am I supposed to do the whole assessment by myself?",
158: "Exactly. Who'd want to team up with a student who scored zero?",
165: "Who still needs a partner?",
172: "We'll do some basic practice today. We'll finalize the pairs later.",
174: "Everyone, get ready to go to the practice field.",
185: "Today we'll practice releasing and controlling basic magic.",
187: "Watch where you're casting. Don't let your magic stray off target.",
194: "Viktor, show us your Fireball spell!",
196: "That's easy.",
201: "What?!",
205: "Ah!",
210: "Watch out!",
223: "Claire, are you hurt?",
225: "No, Ms. Grey.",
227: "Lia, was that you just now?",
229: "I... I just wanted that fireball to stop...",
239: "My fireball just vanished! She must've messed with it!",
240: "I told you there was something weird about her. She can actually make other people's magic disappear.",
241: "Who knows if she'll make our magical power disappear too!",
248: "Lia!",
251: "Claire... Did you need something?",
253: "Thank you for saving me back there.",
257: "Actually, I saw something strange back there.",
259: "Something strange?",
260: "My family has an inherited ability called the Eye of Observation. It lets us see fluctuations in magical energy.",
262: "When that fireball came toward me, I saw its magical energy suddenly shrink inward.",
264: "Shrink?",
266: "Yes. I don't think that fireball really disappeared. I think you made it really, really small.",
270: "But... I always thought all I could do was make other people's magic disappear.",
271: "That's why I thought maybe we could figure it out together.",
273: "Could we really?",
275: "Of course. But we'll need Ms. Grey's help to check whether what I saw is right.",
279: "Oh, Lia, would you take the partner magic assessment with me?",
281: "You... You want to team up with me?",
283: "Yes! I'd like to try it with you.",
286: "Yes! I'd love to!",
294: "Sir, there's something about Miss Claire I need to report.",
296: "What is it?",
297: "Today at the academy, Miss Claire chose a girl who scored zero on the magic test as her partner.",
299: "What?",
300: "The girl's name is Lia. She's still only attending the academy on a trial basis.",
308: "Claire... You actually chose a girl with no magical power as your partner?",
314: "The fire didn't disappear completely. I saw it get so small you couldn't see it with the naked eye, and its magical energy weakened too.",
320: "Yes, I can feel a little warmth.",
333: "See? I can still use magic.",
347: "See? I can still use magic.",
357: "How did it get so big?!",
361: "Lia!",
363: "I... I just...",
366: "What do I do... What do I do?!",
}
replacements=[]
voices=[]
episode=0
for index, rec in enumerate(data['records'][:370]):
    text=rec['text']
    if text.startswith('第') and '集：' in text:
        episode=int(text[1:text.index('集')])
    if index not in translations:
        continue
    if index==320:
        before='确实我有感受到微微的热量'
        start=text.index(before)
        end=start+len(before)
        speaker='格蕾'
    else:
        start=text.index('“')+1
        end=text.index('”',start)
        before=text[start:end]
        speaker=text.split('：',1)[0].split('（',1)[0]
        if index==43:
            speaker='莉娅'
    identifier=f'V{index:05d}'
    replacements.append(dict(id=identifier,location=rec['location'],start=start,end=end,before=before,after=translations[index]))
    voices.append(dict(id=identifier,origin='original',source_locations=[f"{rec['location']}:{start}-{end}"],speaker=speaker,kind='同期对白',text=translations[index],episode=episode,source_index=index))
out=dict(source_sha256=data['sha256'],replacements=replacements,voices=voices,review=dict(range='p00000–p00369',complete_context_read='p00000–p01109',semantic_review=True,scope_review=True,notes=['p00320为未加引号的实际话音，仅替换话音字符，不改格蕾说及换行。','p00347为剧情明确的短暂闪回再发声，保留独立ID。','p00088、p00131引用的是可见文字，不是话音，未译。','p00053低声道谢仅叙述发声动作，无逐字话音，不补写。','p00041原文语病结合上下文译为试读且正式入学前需合资格担保人。'],issues=[]))
(run/'work/translation-a.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(f'Authored and range-checked {len(replacements)} replacements and {len(voices)} original voice events.')
selected=set(translations)
print('Unselected quoted records:')
for i,r in enumerate(data['records'][:370]):
    if '“' in r['text'] and i not in selected:
        print(i,r['text'])
assert all(data['records'][v['source_index']]['text'][r['start']:r['end']]==r['before'] for v,r in zip(voices,replacements))
for v,r in zip(voices,replacements):
    print(v['id'],v['speaker'],r['before'],'=>',v['text'])
