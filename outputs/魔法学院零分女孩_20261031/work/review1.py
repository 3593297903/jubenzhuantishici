import json,sys
from pathlib import Path
sys.path.insert(0,r'C:\Users\Administrator\.codex\skills\short-drama-script-to-video\scripts')
import workflow_io as w
r=Path(r'E:\shju\outputs\魔法学院零分女孩_20261031')
v=w.load(r/'work/voices.json')
print([(x['id'],x['kind'],x['speaker']) for x in v if x['kind']!='同期对白'])
review={'complete_range':'原稿第01至22集 p00000至p01109；成品TXT 1至1111行','semantic_review':True,'scope_review':True,'continuity_review':True,'issues':[],'basis':['根代理完整读取原稿1110段及成品TXT1111行，三位翻译代理均完整读原稿上下文并逐句审读负责范围。','逐项审读322条中文与英文对应，保留否定、可能性、十倍五十倍、监护与教职承诺。','完整回忆p347独立播放，p669只内心发声；已有非话音画面字未译，未添加声音。','DOCX按Unicode范围在副本写回，未重建，未改非话音及样式。'],'limitations':['缺bundled LibreOffice；无法DOCX渲染与逐页视觉核对。时长尚无录音实测。']}
w.atomic_json(r/'work/review-stage1.json',review)
w.atomic_json(r/'work/progress-stage1.json',{'completed_ranges':['第01至22集 p0–1109'],'reviewed_ranges':['第01至22集；322话音；成品1–1111行'],'next_start':'阶段二完整读取阶段一已提交成品','content_files':['deliverables/01_完整英文话音剧本.docx','deliverables/01_完整英文话音剧本.txt','work/translation-patch.json','work/voices.json'],'issues':[]})

