"""Descriptive analysis; no inferential statistics for only 3 base tasks."""
import json,sys
from collections import defaultdict
from pathlib import Path

def analyze(path):
    rows=json.loads(Path(path).read_text(encoding='utf-8'))
    groups=defaultdict(list)
    for r in rows:
        _,variant=r['mission'].split('_',1)
        groups[(variant,r['condition'])].append(r)
    result=[]
    for (variant,condition),records in sorted(groups.items()):
        result.append({'variant':variant,'condition':condition,'n':len(records),'success':sum(r['success'] for r in records),'false_completion':sum(r['false_completion'] for r in records),'unrecognized_success':sum(r['unrecognized_success'] for r in records),'invalid':sum(not r['valid_status'] for r in records)})
    return result
if __name__=='__main__': print(json.dumps(analyze(sys.argv[1]),ensure_ascii=False,indent=2))
