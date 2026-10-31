import json, sys, hashlib
from pathlib import Path
run=Path(r'E:\shju\outputs\魔法学院零分女孩_20261031')
d=json.loads((run/'work/ref1-map.json').read_text(encoding='utf-8'))
rs=d['records']
first={}
refs=[]
for i,r in enumerate(rs):
    t=r['text']
    first.setdefault(t,i)
    refs.append(dict(record=i+1,location=r['location'],text_sha256=hashlib.sha256(t.encode()).hexdigest(),first_record=first[t]+1,first_location=rs[first[t]]['location']))
start,end=map(int,sys.argv[1:3])
chunk=rs[start-1:end]
print('REFERENCE1',d['sha256'],'RECORDS',start,end,'OF',len(rs),'chunk_sha256',hashlib.sha256(json.dumps(chunk,ensure_ascii=False,sort_keys=True).encode()).hexdigest())
pending=[]
def flush():
    if pending:
        print('Exact already-read references in original order:', '; '.join(pending))
        pending.clear()
for i in range(start-1,end):
    r=rs[i]
    f=first[r['text']]
    if f<i:
        pending.append(f'{i+1}=>{f+1}')
    else:
        flush()
        print(f"[{i+1} {r['location']}] {r['text']}")
flush()
(run/'work/ref1-ordered-references.json').write_text(json.dumps(dict(source_sha256=d['sha256'],records=refs),ensure_ascii=False,indent=2),encoding='utf-8')
