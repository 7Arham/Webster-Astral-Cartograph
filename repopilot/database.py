import os, sqlite3, json, uuid
from datetime import datetime, timezone
from contextlib import contextmanager
from .config import BASE_DIR
from .analyzer import analyze_sources
from fastapi import HTTPException
@contextmanager
def connection():
    db = sqlite3.connect(os.getenv('REPOPILOT_DB', str(BASE_DIR/'repopilot.sqlite3')), timeout=30)
    try:
        with db:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('CREATE TABLE IF NOT EXISTS scans (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, scan_id TEXT REFERENCES scans(id) ON DELETE CASCADE, thread TEXT, role TEXT, content TEXT)')
            yield db
    finally:
        db.close()
def finish_scan(sources, name='Repository'):
    graph, src = analyze_sources(sources)
    sid = uuid.uuid4().hex[:12]; graph['scanId']=sid
    record={'graph':graph,'sources':src,'nodes':{n['data']['id']:n['data'] for n in graph['nodes']},'name':name,'createdAt':datetime.now(timezone.utc).isoformat()}
    with connection() as db: db.execute('INSERT INTO scans VALUES (?,?)',(sid,json.dumps(record)))
    return graph
def get_scan(scan_id):
    with connection() as db: row=db.execute('SELECT payload FROM scans WHERE id=?',(scan_id,)).fetchone()
    if not row: raise HTTPException(404,'Scan not found.')
    return json.loads(row[0])
def all_scans():
    with connection() as db: return [(sid,json.loads(payload)) for sid,payload in db.execute('SELECT id,payload FROM scans ORDER BY rowid')]
def history(sid,thread):
    with connection() as db: return [{'role':r,'content':c} for r,c in db.execute('SELECT role,content FROM messages WHERE scan_id=? AND thread=? ORDER BY id',(sid,thread))]
def save_turn(sid,thread,q,a):
    with connection() as db: db.executemany('INSERT INTO messages(scan_id,thread,role,content) VALUES (?,?,?,?)',[(sid,thread,'user',q),(sid,thread,'assistant',a)])
