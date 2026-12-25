"""Cross-run retry deadlines. Workers receive a directory path, never DB keys."""
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
import json, os, re, time, uuid
from pathlib import Path

def deadline(raw,now=None):
    now = time.time() if now is None else now
    try:
        value=now+int(raw) if str(raw).isdigit() else parsedate_to_datetime(str(raw)).timestamp()
        if value>now:return min(value,253402300799)
    except (ValueError,TypeError,OverflowError,AttributeError):
        pass
    return now+3600

def record(host,raw,reason):
    root=os.getenv('JOBRADAR_RETRY_DIR')
    if not root or not re.fullmatch(r'[a-z0-9.-]+\.(myworkdayjobs|myworkdaysite)\.com',host):return
    dest=Path(root);dest.mkdir(exist_ok=True,parents=True)
    item={'host':host,'until':deadline(raw),'reason':str(reason)[:40]}
    f=dest/(uuid.uuid4().hex+'.pending')
    f.write_text(json.dumps(item));f.replace(f.with_suffix('.json'))

def active(root):
    out={}
    if root:
        for file in Path(root).glob('*.json'):
            data=json.loads(file.read_text())
            for e in data if isinstance(data,list) else [data]:
                if e['until']>time.time() and e['until']>out.get(e['host'],{}).get('until',0):out[e['host']]=e
    return out

def retry_at(host):
    return active(os.getenv('JOBRADAR_RETRY_DIR')).get(host,{}).get('until',0)
