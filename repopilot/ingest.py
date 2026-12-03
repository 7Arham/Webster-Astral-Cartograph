from .config import *
def read_upload(file: UploadFile) -> bytes:
    buf = io.BytesIO()
    size = 0
    while True:
        chunk = file.file.read(1 << 20)
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_ZIP_BYTES:
            raise ValueError(f"ZIP is larger than {MAX_ZIP_BYTES // (1024 * 1024)} MB.")
        buf.write(chunk)
    return buf.getvalue()
 
 
def read_zip_sources(data: bytes) -> Dict[str, str]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("That file is not a valid ZIP archive.")
 
    sources: Dict[str, str] = {}
    total = 0
    for info in zf.infolist():
        if info.is_dir():
            continue
        name = info.filename.replace("\\", "/")
        parts = PurePosixPath(name).parts
        if not name.endswith(".py") or name.startswith("/") or ".." in parts:
            continue
        if parts[-1].startswith("._"):                       # macOS resource forks
            continue
        if any(p in IGNORED_DIRS or p.startswith(".") or p.endswith(".egg-info")
               for p in parts[:-1]):
            continue
        if info.file_size > MAX_FILE_BYTES:
            continue
        total += info.file_size
        if total > MAX_PY_BYTES_TOTAL:
            raise ValueError("Python source in this ZIP is too large to analyse.")
        try:
            sources[name] = zf.read(info).decode("utf-8-sig", errors="replace")
        except Exception:                                    # encrypted / unsupported
            continue
        if len(sources) >= MAX_FILES:
            break
    return sources

def build_demo_sources() -> Dict[str, str]:
    legacy = (
        '"""Does everything. Nobody remembers why."""\n'
        "import os\nimport json\nimport requests\n"
        "from app import db\n"
        "from app.utils import helpers\n"
        "from app.services import user_service, billing, notifications\n"
        "from app.models.user import User\n"
        "from app.models.invoice import Invoice\n"
        "from app.core import security\n\n"
    )
    for i in range(1, 41):
        legacy += (
            f"def process_step_{i}(payload, retries=3):\n"
            f"    if not payload:\n        return None\n"
            f"    for attempt in range(retries):\n"
            f"        if payload.get('kind') == {i} and attempt > 1:\n"
            f"            helpers.log('step {i} retry')\n"
            f"        elif payload.get('flag'):\n            continue\n"
            f"    return payload\n\n"
        )
    r = "demo_shop/"
    return {
        r + "app/__init__.py": "",
        r + "app/main.py": (
            '"""App entrypoint."""\nfrom fastapi import FastAPI\n'
            "from app.api import routes, auth\nfrom app import db\n\napp = FastAPI()\n\n\n"
            "def create_app():\n    db.connect()\n    app.include_router(routes.router)\n"
            "    app.include_router(auth.router)\n    return app\n"
        ),
        r + "app/db.py": (
            '"""Database access."""\nimport sqlite3\nfrom sqlalchemy import create_engine\n\n\n'
            "def connect():\n    return create_engine('sqlite:///shop.db')\n"
        ),
        r + "app/api/__init__.py": "",
        r + "app/api/routes.py": (
            '"""HTTP routes."""\nfrom fastapi import APIRouter\n'
            "from app.services import user_service, billing, legacy_manager\n"
            "from app.utils import helpers\n\nrouter = APIRouter()\n\n\n"
            "@router.get('/users/{uid}')\ndef get_user(uid: int):\n"
            "    helpers.log('get_user')\n    return user_service.find(uid)\n\n\n"
            "@router.post('/checkout')\ndef checkout(payload: dict):\n"
            "    return legacy_manager.process_step_1(billing.charge(payload))\n"
        ),
        r + "app/api/auth.py": (
            '"""Login endpoints."""\nfrom fastapi import APIRouter\n'
            "from app.core import security\nfrom app.services import user_service\n\n"
            "router = APIRouter()\n\n\n@router.post('/login')\ndef login(name: str, pw: str):\n"
            "    user = user_service.find_by_name(name)\n    return security.issue_token(user, pw)\n"
        ),
        r + "app/core/__init__.py": "",
        r + "app/core/security.py": (
            '"""Tokens and password checks."""\nimport hashlib\nimport jwt\n'
            "from app.utils import helpers\nfrom app.models.user import User\n\n\n"
            "def issue_token(user: User, pw: str):\n    helpers.log('token')\n"
            "    return jwt.encode({'sub': user.name}, hashlib.sha256(pw.encode()).hexdigest())\n\n\n"
            "def current_user(token):\n    from app.api import auth  # lazy import, still a cycle\n"
            "    return auth.router\n"
        ),
        r + "app/services/__init__.py": "",
        r + "app/services/user_service.py": (
            '"""User business logic."""\nfrom app import db\nfrom app.models.user import User\n'
            "from app.services import billing\nfrom app.utils import helpers\n\n\n"
            "def find(uid):\n    helpers.log('find')\n    return User(uid, 'demo', db.connect())\n\n\n"
            "def find_by_name(name):\n    return User(0, name, billing.plan_for(name))\n"
        ),
        r + "app/services/billing.py": (
            '"""Payments."""\nfrom app.models.invoice import Invoice\n'
            "from app.services import user_service\nfrom app.utils import helpers\n\n\n"
            "def charge(payload):\n    helpers.log('charge')\n    return Invoice(payload, user_service.find(1))\n\n\n"
            "def plan_for(name):\n    return 'free'\n"
        ),
        r + "app/services/notifications.py": (
            '"""Email and push."""\nfrom ..utils import helpers\n\n\n'
            "def notify(user, msg):\n    helpers.log(f'notify {user}: {msg}')\n"
        ),
        r + "app/services/legacy_manager.py": legacy,
        r + "app/models/__init__.py": "",
        r + "app/models/user.py": (
            '"""User model."""\nfrom dataclasses import dataclass\n\n\n'
            "@dataclass\nclass User:\n    id: int\n    name: str\n    plan: object = None\n"
        ),
        r + "app/models/invoice.py": (
            '"""Invoice model."""\nfrom app.models.user import User\n\n\n'
            "class Invoice:\n    def __init__(self, payload, user: User):\n"
            "        self.payload, self.user = payload, user\n"
        ),
        r + "app/utils/__init__.py": "",
        r + "app/utils/helpers.py": (
            '"""Shared helpers."""\nimport logging\n\n\n'
            "def log(msg):\n    logging.getLogger('shop').info(msg)\n"
        ),
        r + "tests/test_user_service.py": (
            "import pytest\nfrom app.services import user_service\n\n\n"
            "def test_find():\n    assert user_service.find(1).id == 1\n"
        ),
    }

class GitHubDownloadError(Exception):
    """A remote service or network failure, not an invalid user URL."""


class GitHubRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        from urllib.parse import urlsplit
        u = urlsplit(newurl)
        if u.scheme != 'https' or u.netloc.lower() not in {'github.com', 'api.github.com', 'codeload.github.com'}:
            raise GitHubDownloadError('GitHub returned an unsafe redirect; download blocked.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def github_sources(url):
    from urllib.parse import urlsplit
    url = url.strip()
    if url.startswith('github.com/') or url.startswith('www.github.com/'):
        url = 'https://' + url
    try:
        u = urlsplit(url)
    except ValueError:
        raise ValueError('Invalid GitHub URL')
    if u.scheme != 'https' or u.netloc.lower() not in {'github.com', 'www.github.com'}:
        raise ValueError('Use https://github.com/owner/repository only.')
    match = re.fullmatch(r'/([A-Za-z0-9_-]+)/([A-Za-z0-9_.-]+)/?', u.path)
    if not match:
        raise ValueError('Use the repository homepage URL, not a file or branch URL.')
    owner, repo = match.groups()
    repo = repo.removesuffix('.git')
    if repo in ('', '.', '..'):
        raise ValueError('Invalid repository name.')
    # Honor standard HTTPS_PROXY / NO_PROXY settings; never accept arbitrary hosts.
    opener = urllib.request.build_opener(GitHubRedirect())
    headers = {'User-Agent': 'RepoPilot/2.1', 'Accept': 'application/vnd.github+json'}
    urls = [f'https://api.github.com/repos/{owner}/{repo}/zipball',
            f'https://codeload.github.com/{owner}/{repo}/zip/HEAD']
    errors = []
    for address in urls:
        try:
            req = urllib.request.Request(address, headers=headers)
            with opener.open(req, timeout=45) as response:
                data = response.read(MAX_ZIP_BYTES + 1)
            if len(data) > MAX_ZIP_BYTES:
                raise ValueError('Repository ZIP too large.')
            if not zipfile.is_zipfile(io.BytesIO(data)):
                errors.append('GitHub returned a non-ZIP response (possibly a proxy login page).')
                continue
            sources = read_zip_sources(data)
            if not sources:
                raise ValueError('Repository downloaded successfully, but no supported Python files were found.')
            return sources
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                errors.append('HTTP 404: repository or archive not found; check the URL and whether the repository has commits.')
            elif exc.code in (403, 429):
                errors.append(f'HTTP {exc.code}: GitHub access denied or rate limited.')
            elif exc.code == 407:
                errors.append('HTTP 407: network proxy authentication required.')
            else:
                errors.append(f'GitHub returned HTTP {exc.code}.')
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, 'reason', exc)
            # Avoid exposing proxy credentials or internal URLs in API responses.
            errors.append(f'Network connection failed ({type(reason).__name__}); check internet, proxy and TLS settings.')
    raise GitHubDownloadError('GitHub download failed. ' + ' | '.join(dict.fromkeys(errors)))
