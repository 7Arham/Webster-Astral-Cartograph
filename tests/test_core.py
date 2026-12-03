import io, zipfile, pytest
from fastapi.testclient import TestClient
from repopilot.app import app
from repopilot.analyzer import analyze_source, analyze_sources
from repopilot.graph import strongly_connected, blast_radius, instability, cycle_breaker
from repopilot.ingest import read_zip_sources, github_sources
from repopilot import chat
@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('REPOPILOT_DB',str(tmp_path/'test.sqlite3'))
    return TestClient(app)
def test_ast(): assert analyze_source('def f():\n if True: pass')['complexity']==2
def test_syntax(): assert analyze_source('def !')['parseError']
def test_types(): assert analyze_source('def f(x:int)->int: return x')['typeCoverage']==100
def test_docs(): assert analyze_source('def f():\n """docs"""')['docCoverage']==100
def test_smell(): assert analyze_source('eval(x)')['smells'][0]['line']==1
def test_scc(): assert {frozenset(x) for x in strongly_connected({'a':['b'],'b':['a'],'c':[]})}=={frozenset(['a','b']),frozenset(['c'])}
def test_blast(): assert blast_radius('a',{'a':['b'],'b':['c'],'c':[]})==2
def test_instability(): assert instability(3,1)==.25
def test_breaker(): assert cycle_breaker(['a','b'],{'a':['b'],'b':['a']}) in [('a','b'),('b','a')]
def test_graph(): assert analyze_sources({'a.py':'import b','b.py':'import a'})[0]['stats']['cycles']==1
def test_zip():
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z: z.writestr('a.py','x=1'); z.writestr('../evil.py','x=2')
    assert list(read_zip_sources(b.getvalue()))==['a.py']
def test_ssrf():
    with pytest.raises(ValueError): github_sources('https://github.com@127.0.0.1/a/b')
def test_home(client): assert client.get('/').status_code==200
def test_demo_history(client):
    sid=client.get('/api/demo').json()['scanId']; assert client.get('/api/scans/'+sid).status_code==200; assert client.get('/api/scans').json()['totalScans']==1
    assert client.get('/api/health-history').status_code==200
def test_invalid_zip(client): assert client.post('/api/parse-zip',files={'file':('a.zip',b'bad')}).status_code==400
def test_sarif(client):
    sid=client.get('/api/demo').json()['scanId']; assert client.get('/api/sarif/'+sid).json()['version']=='2.1.0'
def test_compare(client):
    from repopilot.database import finish_scan
    a=finish_scan({'b.py':'x=1'})['scanId']; b=finish_scan({'a.py':'x=2','b.py':'x=1'})['scanId']; assert client.get(f'/api/compare/{a}/{b}/files').json()['changes']=={'added':['a.py'],'removed':[],'modified':[]}
def test_chat(client,monkeypatch):
    sid=client.get('/api/demo').json()['scanId']; monkeypatch.setattr(chat,'complete',lambda messages:'Grounded answer')
    for q in ['Explain billing','What about it?']: assert client.post('/api/chat',json={'scan_id':sid,'question':q}).status_code==200
    assert len(client.get('/api/chat/'+sid).json()['messages'])==4
    assert client.delete('/api/scans/'+sid).status_code==200; assert client.get('/api/scans/'+sid).status_code==404
