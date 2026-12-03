import ast  # py syntax is broken into a parse tree 
import io  # direct access oan operations with device memory (required for zip files)
import json 
import logging  # it is for tracking the mishaps that happen like failures,debugs,file deletions
import os # perform operations with the os without intermediaries,(direct connection) like deciding the port no.(hardcodes are not cool)
import re
import sys #provides the info about the cureent python interpretor and lib at the runtime
import threading  # cousilate the separate threads for tasks taking place
import urllib.error  #http ecxeption related  queries will tell the system instead of crashing directly
import urllib.request 
from collections import defaultdict
import uuid  # generate unique id for locations of files
import zipfile  #Creates, reads, and extracts ZIP archives.
from collections import OrderedDict, defaultdict, deque
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Set, Tuple 
 
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from dotenv import load_dotenv

load_dotenv()
 
log = logging.getLogger("astral")
BASE_DIR = Path(__file__).resolve().parent.parent
 
MAX_ZIP_BYTES = 100 * 1024 * 1024        # upload limit
MAX_PY_BYTES_TOTAL = 90 * 1024 * 1024   # total python source we are willing to read
MAX_FILE_BYTES = 5 *1024 * 1024            # skip single files larger than this
MAX_FILES = 5000
BLAST_RADIUS_LIMIT = 2000               # skip transitive analysis on huge graphs
 
IGNORED_DIRS = {
    "__pycache__", "node_modules", "venv", "env", "site-packages", "build",
    "dist", "__MACOSX", "htmlcov", ".git", ".venv", ".tox", ".mypy_cache",
    ".pytest_cache", ".eggs",
}
 
# "God file" thresholds - tweak to taste
GOD_LINES = 300
GOD_DEPS = 8
GOD_COMPLEXITY = 60
 
MAX_SCANS = 10                          # scans kept in memory (for the code viewer)
AI_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
 
STDLIB: Set[str] = set(getattr(sys, "stdlib_module_names", ())) or {
    "abc", "argparse", "ast", "asyncio", "base64", "collections", "contextlib",
    "copy", "csv", "dataclasses", "datetime", "enum", "functools", "glob",
    "hashlib", "http", "importlib", "inspect", "io", "itertools", "json",
    "logging", "math", "os", "pathlib", "pickle", "random", "re", "shutil",
    "socket", "sqlite3", "string", "subprocess", "sys", "tempfile", "threading",
    "time", "traceback", "typing", "unittest", "urllib", "uuid", "warnings",
    "zipfile", "__future__",
}
 
BRANCH_NODES = tuple(
    getattr(ast, name)
    for name in ("If", "For", "AsyncFor", "While", "ExceptHandler", "IfExp",
                 "Assert", "comprehension", "match_case")
    if hasattr(ast, name)
)
TODO_RE = re.compile(r"\b(?:TODO|FIXME|HACK|XXX)\b")
