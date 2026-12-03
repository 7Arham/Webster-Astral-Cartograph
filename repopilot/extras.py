from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from .database import get_scan, finish_scan, history, connection
from .ingest import github_sources, GitHubDownloadError
from .chat import answer
router=APIRouter()
class GitHubRequest(BaseModel):
    url:str=Field(max_length=500)
class ChatRequest(BaseModel):
    scan_id:str
    thread:str=Field(default='default',max_length=100)
    question:str=Field(min_length=1,max_length=4000)
    node_id:str|None=None
@router.post('/api/github')
def github(req:GitHubRequest):
    try: return finish_scan(github_sources(req.url),req.url)
    except ValueError as exc: raise HTTPException(400,str(exc))
    except GitHubDownloadError as exc: raise HTTPException(502,str(exc))
@router.get('/api/scans/{sid}')
def load_scan(sid:str): return get_scan(sid)['graph']
@router.delete('/api/scans/{sid}')
def delete_scan(sid:str):
    get_scan(sid)
    with connection() as db: db.execute('DELETE FROM scans WHERE id=?',(sid,))
    return {'deleted':sid}
@router.get('/api/chat/{sid}')
def chat_history(sid:str,thread:str='default'):
    get_scan(sid); return {'messages':history(sid,thread)}
@router.post('/api/chat')
def chat(req:ChatRequest): return answer(req.scan_id,req.thread,req.question,req.node_id)
@router.get('/api/sarif/{sid}')
def sarif(sid:str):
    scan=get_scan(sid); results=[]; rules={}
    for f in scan['graph']['findings']:
        rule=f['type']; rules[rule]={'id':rule,'shortDescription':{'text':rule}}
        locations=[]
        for nid in f['nodes']:
            from urllib.parse import quote
            loc={'artifactLocation':{'uri':quote(scan['nodes'][nid]['label'])}}
            if f.get('line'): loc['region']={'startLine':f['line']}
            locations.append({'physicalLocation':loc})
        results.append({'ruleId':rule,'level':{'high':'error','medium':'warning'}.get(f['severity'],'note'),'message':{'text':f['title']+': '+f['detail']},'locations':locations})
    return JSONResponse({'$schema':'https://json.schemastore.org/sarif-2.1.0.json','version':'2.1.0','runs':[{'tool':{'driver':{'name':'RepoPilot','rules':list(rules.values())}},'results':results}]},headers={'Content-Disposition':'attachment; filename="repopilot.sarif"'})
