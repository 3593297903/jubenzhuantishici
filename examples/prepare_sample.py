"""Build-only selection of one complete real scene, NOT the reusable workflow."""
from pathlib import Path
import importlib.util, json, zipfile
from lxml import etree as E
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('io',ROOT/'skills/short-drama-script-to-video/scripts/workflow_io.py')
io=importlib.util.module_from_spec(spec); spec.loader.exec_module(io)
src=ROOT/'audit/20261031_build/originals/原始主剧本.docx'
sample=ROOT/'examples/魔法学院_走廊完整场景_原稿.docx'
with zipfile.ZipFile(src) as z:
    tree=E.fromstring(z.read('word/document.xml')); body=tree.find(io.W+'body')
    ps=list(tree.iter(io.W+'p')); selected=set(ps[244:288])
    for child in list(body):
        if child.tag!=io.W+'sectPr' and child not in selected: body.remove(child)
    with sample.open('xb') as handle,zipfile.ZipFile(handle,'w') as out:
        for info in z.infolist():
            out.writestr(info,E.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True) if info.filename=='word/document.xml' else z.read(info.filename))
run=ROOT/'examples/test-run'
io.initialize(sample,run)
io.new_json(run/'input/source-selection.json',{'source':str(src),'sha256':io.sha(src),'selection':'word/document.xml#p00244—p00287 inclusive','sample_sha256':io.sha(sample),'scope':'练习结束后的走廊完整交谈，不含练习场议论或庄园书房'})
print(json.dumps(io.read_chunk(run,1,1,100),ensure_ascii=False,indent=2))
