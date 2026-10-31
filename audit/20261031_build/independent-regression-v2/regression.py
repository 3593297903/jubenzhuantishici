"""Independent behavior regression; fixtures are synthetic, never production input."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path
import importlib.util, json, hashlib, copy

BASE = Path(__file__).parent
SCRIPT = BASE.parents[2] / 'skills/short-drama-script-to-video/scripts/workflow_io.py'
spec = importlib.util.spec_from_file_location('independent_workflow_io', SCRIPT)
io = importlib.util.module_from_spec(spec)
spec.loader.exec_module(io)
results = []

def expect_error(name, action, contains):
    try:
        action()
    except ValueError as exc:
        assert contains in str(exc), (name, str(exc))
        results.append({'test': name, 'passed': True, 'rejection': str(exc)})
    else:
        raise AssertionError(name + ' unexpectedly accepted')

def shot(sid, start, end, refs):
    return dict(id=sid, start=start, end=end, framing='中景', position='正面',
                composition='两人同框', movement='固定', action='站立听说',
                expression='平静', environment='室内', sound='无', light='自然光',
                visible='人物保持原位', voice_refs=refs)

voices = [dict(id='V1', origin='original', source_locations=['fixture:1'], speaker='甲', kind='同期对白', text='First.'),
          dict(id='V2', origin='original', source_locations=['fixture:2'], speaker='乙', kind='同期对白', text='Second.')]
ev1 = dict(id='V1', speaker='甲', kind='同期对白', start=1, end=2, text='First.')
ev2 = dict(id='V2', speaker='乙', kind='同期对白', start=5, end=6, text='Second.')
timeline = {'episodes': [dict(id='E1', segments=[dict(id='S1', duration=8, episode_start=0,
             setup='两人在室内', atmosphere='安静', tail='人物原位', voices=[ev1, ev2],
             shots=[shot('M1', 0, 3, ['V1']), shot('M2', 3, 5, []), shot('M1', 5, 8, ['V2'])])])]}
expect_error('同段M1 M2 M1拒绝', lambda: io.check_timeline(timeline, voices), 'Shot id repeated within one segment')

continuation = {'episodes': [dict(id='E1', segments=[
    dict(id='S1', duration=4, episode_start=0, setup='两人在室内', atmosphere='安静', tail='表演继续',
         voices=[ev1], shots=[shot('M1', 0, 4, ['V1'])]),
    dict(id='S2', duration=4, episode_start=4, setup='承接原位', atmosphere='安静', tail='表演结束',
         voices=[dict(ev2, start=1, end=2)], shots=[shot('M1', 0, 4, ['V2'])])])]}
allowed = io.check_timeline(continuation, voices)
assert allowed['shots'] == 1 and allowed['shot_phases'] == 2 and allowed['episode_seconds'] == [8]
results.append({'test': '相邻跨段同镜接续允许', 'passed': True, 'checks': allowed})

source = BASE / '中文 路径（回归）.docx'
source_before = io.sha(source)
source_records = io.inspect(source)['records']
spoken = '别把那本书弄湿了。'
translation = "Don't get that book wet."
paragraph = source_records[1]['text']
selected = dict(source_sha256=source_before, replacements=[dict(id='V001',
                location='word/document.xml#p00001', start=paragraph.index(spoken),
                end=paragraph.index(spoken)+len(spoken), before=spoken, after=translation)])
ledger = [dict(id='V001', origin='original', source_locations=['word/document.xml#p00001'],
               speaker='小青', kind='同期对白', text=translation),
          dict(id='V002', origin='original', source_locations=['word/document.xml#p00003'],
               speaker='小白', kind='同期对白', text="I'm keeping it dry.")]
review = dict(complete_range='本回归微型稿全部6段落，含表格内已有英语',
              semantic_review=True, scope_review=True, continuity_review=True, issues=[],
              evidence='模型已检查微型稿：仅小青实际话音换为英语，小白已有英文及动作/雨/纸条不变。此为文件处理fixture。')
for name, rebuilt in [('proper-patch', False), ('rebuilt-word', True)]:
    run = BASE / name
    io.initialize(source, run)
    # All six records have actually been read in the preceding model tool output.
    chunk = io.read_chunk(run, 1, 1, 6)
    assert chunk['records'] == source_records
    io.acknowledge(run, 1, 1, 6, chunk['chunk_sha256'],
                   '微型fixture6段落实际已读；小青中文话音跨run，表格小白已有英语，动作与纸条保持。')
    io.new_json(run/'work/translation-patch.json', selected)
    io.new_json(run/'work/voices.json', ledger)
    io.new_json(run/'work/review-stage1.json', review)
    doc = run/'deliverables'/f'{io.NAMES[1]}.docx'
    txt = doc.with_suffix('.txt')
    if rebuilt:
        body = BASE/'reconstructed-body.txt'
        io.write_new(body, io.plain(BASE/'proper-patch/deliverables'/f'{io.NAMES[1]}.docx'))
        io.export(body, doc, txt)
        assert io.plain(doc) == io.plain(txt)
        expect_error('相同全文但重建Word提交拒绝',
                     lambda: io.commit(run, 1, run/'work/review-stage1.json'),
                     'Stage1 output differs from selected-range patch')
        assert io.current(run)['stages'] == {}
    else:
        io.patch(run/'input'/source.name, selected, doc)
        io.write_new(txt, io.plain(doc))
        committed = io.commit(run, 1, run/'work/review-stage1.json')
        assert committed['status'] == 'complete'
        assert 'work/translation-patch.json' in committed['artifacts']
        assert 'work/stage1-scope-check.json' in committed['artifacts']
        scope = io.load(run/'work/stage1-scope-check.json')
        assert scope['source_sha256'] == source_before
        assert scope['output_sha256'] == io.sha(doc)
        assert scope['protected_text_preserved'] and scope['untouched_parts_preserved']
        results.append({'test': '合法原DOCX选区写回提交允许且证据绑定', 'passed': True,
                        'source_sha256': source_before, 'output_sha256': io.sha(doc)})
assert io.sha(source) == source_before
report = dict(synthetic_fixture=True, script_sha256=io.sha(SCRIPT),
              source_unchanged=True, results=results)
io.new_json(BASE/'regression-results.json', report)
print(json.dumps(report, ensure_ascii=False, indent=2))
