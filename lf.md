# Astral Cartographer

Upload a Python repository as a ZIP and get an interactive map of how its files import each other. It flags circular imports, oversized "god files", and the files that would break the most things if you changed them.

## Run it

```bash
pip install -r requirements.txt
python main.py
```

Open http://localhost:8000. The backend serves the page itself, so there is no CORS setup and no second server.



## What it does

- Reads the ZIP in memory (nothing is extracted to disk) and parses every `.py` file with `ast`.
- Resolves absolute imports, relative imports (`from ..utils import x`), packages, `src/` layouts and GitHub's `repo-main/` wrapper folder.
- Finds circular imports with Tarjan's strongly connected components, so every file in a cycle is marked.
- Scores each file 0-100 from size, complexity, import links and cycles, and counts its blast radius (how many files depend on it, directly or indirectly).
- Lists findings with a suggested fix, and exports a Markdown report or a PNG of the map.

## Demo script (2 minutes)

1. Click **Try the demo repository**. Point at the orange rings (circular imports) and the large star (a god file).
2. Open the **Findings** tab and click a cycle. The graph zooms to just those files.
3. Click `app/utils/helpers.py`. Show its blast radius: one small file that nine others depend on.
4. Switch **Color by** to Folder, then **Layout** to Layers.
5. Drop in a real repo ZIP, then click **Download report**.

## Tuning

Thresholds for "god file" live at the top of `main.py` (`GOD_LINES`, `GOD_DEPS`, `GOD_COMPLEXITY`).
