# RepoPilot 2.0

Python codebase intelligence with the original deep-space dashboard, dependency graph, inspector, findings, packages, reports and repository tools.

## Run on Windows
Requires Python 3.10 or newer. In the extracted RepoPilot folder:

```cmd
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
python main.py
```
Open http://127.0.0.1:8000. API docs: /docs. AI is optional: edit `.env` with a Gemini and/or Groq key. Restart after editing. Model lists are configurable; Gemini is attempted first, then Groq. Public GitHub import uses the default branch ZIP; private repositories and non-Python analysis are not supported. CDN access is needed for the original graph, fonts, and highlighting libraries.

## Architecture
- `main.py`: entry point
- `repopilot/app.py`: FastAPI composition
- `routes.py`: original API routes
- `extras.py`: GitHub, history, chat and SARIF endpoints
- `config.py`: settings and limits
- `ingest.py`: bounded ZIP intake, GitHub intake, demo
- `analyzer.py`: AST analysis, metrics, findings and graph assembly
- `graph.py`: import resolver, Tarjan SCC, reverse reachability, instability, cycle-edge heuristic
- `database.py`: local SQLite scans and chat history
- `ai.py`: provider fallback
- `chat.py`: lexical retrieval and multi-turn context
- `index.html`: original dashboard with additive features
- `tests/`: 18 automated tests

## Privacy and limits
Local single-user tool; no authentication. Do not expose to untrusted networks without adding authentication, authorization, rate limits and storage quotas. Source files and chat are stored in `repopilot.sqlite3`; delete scans via DELETE /api/scans/{id} (also deletes chat), or stop the server and remove the database to clear everything. AI sends selected source excerpts and repository metadata to configured external providers; avoid uploading secrets or proprietary code without permission. Static findings are heuristics, not verified vulnerabilities. Type coverage counts annotated function parameters and return slots; doc coverage counts documented functions and classes. Cycle breaker candidates are ranked by remaining cyclic component sizes; not guaranteed to eliminate all cycles, omitted for SCCs over 40 nodes. Blast radius uses original direct fan-in approximation above 2,000 files. Chat uses bounded lexical retrieval rather than embeddings.

## Tests
`python -m pytest -v` — AI is mocked; live provider and GitHub connectivity and browser visual checks are not included.
