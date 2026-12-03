import io
import zipfile
import urllib.error
from unittest.mock import Mock
import pytest
from repopilot import ingest


def archive():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('repo/main.py', 'x=1')
    return buf.getvalue()


def test_public_archive(monkeypatch):
    opener = Mock()
    opener.open.return_value = io.BytesIO(archive())
    monkeypatch.setattr(ingest.urllib.request, 'build_opener', lambda *a: opener)
    assert ingest.github_sources(' https://github.com/owner/repo.git?x=1 ') == {'repo/main.py':'x=1'}
    assert opener.open.call_args.args[0].full_url == 'https://api.github.com/repos/owner/repo/zipball'


def test_fallback(monkeypatch):
    opener = Mock()
    opener.open.side_effect = [urllib.error.HTTPError('https://api.github.com', 403, 'limited', {}, None), io.BytesIO(archive())]
    monkeypatch.setattr(ingest.urllib.request, 'build_opener', lambda *a: opener)
    assert ingest.github_sources('github.com/owner/repo')
    assert opener.open.call_args.args[0].full_url == 'https://codeload.github.com/owner/repo/zip/HEAD'


def test_redirect():
    handler = ingest.GitHubRedirect()
    req = ingest.urllib.request.Request('https://api.github.com/repos/o/r/zipball')
    assert handler.redirect_request(req,None,302,'',{},'https://codeload.github.com/o/r/legacy.zip/HEAD')
    with pytest.raises(ingest.GitHubDownloadError):
        handler.redirect_request(req,None,302,'',{},'https://127.0.0.1/private')


def test_network_error(monkeypatch):
    opener = Mock()
    opener.open.side_effect = urllib.error.URLError(TimeoutError())
    monkeypatch.setattr(ingest.urllib.request, 'build_opener', lambda *a: opener)
    with pytest.raises(ingest.GitHubDownloadError, match='Network connection failed'):
        ingest.github_sources('https://github.com/o/r')
