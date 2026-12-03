from .config import *
from .graph import Resolver, strongly_connected, blast_radius, instability, cycle_breaker
def analyze_source(src: str) -> dict:
    lines = src.splitlines()
    blank = sum(1 for ln in lines if not ln.strip())
    comment = sum(1 for ln in lines if ln.strip().startswith("#"))
    info = {
        "lines": len(lines),
        "sloc": max(0, len(lines) - blank - comment),
        "functions": 0,
        "classes": 0,
        "complexity": 1,
        "maxFuncLen": 0,
        "todos": len(TODO_RE.findall(src)),
        "hasDocstring": False,
        "parseError": None,
        "imports": [], "smells": [], "typeCoverage": None, "docCoverage": None,
    }
    try:
        tree = ast.parse(src)
    except Exception as exc:                                  # SyntaxError, ValueError, RecursionError...
        info["parseError"] = f"{type(exc).__name__}: {exc}"[:200]
        return info
 
    info["hasDocstring"] = ast.get_docstring(tree) is not None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info["functions"] += 1
            end = getattr(node, "end_lineno", None)
            if end:
                info["maxFuncLen"] = max(info["maxFuncLen"], end - node.lineno + 1)
        elif isinstance(node, ast.ClassDef):
            info["classes"] += 1
        elif isinstance(node, BRANCH_NODES):
            info["complexity"] += 1
        elif isinstance(node, ast.BoolOp):
            info["complexity"] += len(node.values) - 1
 
        if isinstance(node, ast.Import):
            info["imports"].append({"kind": "import", "names": [a.name for a in node.names]})
        elif isinstance(node, ast.ImportFrom):
            info["imports"].append({
                "kind": "from",
                "level": node.level or 0,
                "module": node.module,
                "names": [a.name for a in node.names],
            })
    defs = [n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
    slots = []
    for n in defs:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
            slots.extend(x.annotation is not None for x in n.args.posonlyargs+n.args.args+n.args.kwonlyargs if x.arg not in ('self','cls'))
            slots.extend(x.annotation is not None for x in (n.args.vararg,n.args.kwarg) if x)
            slots.append(n.returns is not None)
    info['typeCoverage'] = round(100*sum(slots)/len(slots)) if slots else None
    info['docCoverage'] = round(100*sum(ast.get_docstring(n) is not None for n in defs)/len(defs)) if defs else None
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            name = ast.unparse(n.func)
            rule = {'eval':'Dynamic evaluation','exec':'Dynamic execution','pickle.loads':'Unsafe deserialization','pickle.load':'Unsafe deserialization','os.system':'Shell execution'}.get(name)
            if any(k.arg == 'shell' and isinstance(k.value,ast.Constant) and k.value.value is True for k in n.keywords) and name.startswith('subprocess.'):
                rule = 'Shell execution'
            if rule: info['smells'].append({'line':n.lineno,'title':rule,'detail':f'Review {name} for untrusted input.'})
    return info
def score_file(info: dict, deps: int, cyclic: bool) -> Tuple[int, List[str], bool]:
    reasons = []
    if info["lines"] > GOD_LINES:
        reasons.append(f"{info['lines']} lines (limit {GOD_LINES})")
    if deps > GOD_DEPS:
        reasons.append(f"{deps} import links (limit {GOD_DEPS})")
    if info["complexity"] > GOD_COMPLEXITY:
        reasons.append(f"complexity {info['complexity']} (limit {GOD_COMPLEXITY})")
 
    penalty = min(30, max(0, info["lines"] - 150) / 10)
    penalty += min(25, max(0, info["complexity"] - 25) * 0.5)
    penalty += min(20, max(0, deps - 6) * 3)
    penalty += min(10, max(0, info["maxFuncLen"] - 60) / 4)
    if cyclic:
        penalty += 25
    if info["parseError"]:
        penalty += 10
    return max(0, round(100 - penalty)), reasons, bool(reasons)
 
 
def common_root(paths: List[str]) -> str:
    """GitHub zips wrap everything in 'repo-main/'. Hide that in labels."""
    if paths and all("/" in p for p in paths):
        firsts = {p.split("/", 1)[0] for p in paths}
        if len(firsts) == 1:
            return firsts.pop() + "/"
    return ""

def analyze_sources(sources: Dict[str, str]) -> Tuple[dict, Dict[str, str]]:
    paths = sorted(sources)
    prefix = common_root(paths)
    ids = {p: f"node_{i}" for i, p in enumerate(paths, 1)}
    label = {p: p[len(prefix):] for p in paths}
    infos = {p: analyze_source(sources[p]) for p in paths}
    resolver = Resolver(paths)
 
    edge_pairs: Set[Tuple[str, str]] = set()
    third_party: Dict[str, Set[str]] = defaultdict(set)
    stdlib_used: Set[str] = set()
    file_external: Dict[str, List[str]] = {}
 
    for p in paths:
        ext: Set[str] = set()
        for rec in infos[p]["imports"]:
            targets, external = resolver.resolve(p, rec)
            edge_pairs.update((p, t) for t in targets if t != p)
            ext |= external
        stdlib_used |= {x for x in ext if x in STDLIB}
        libs = sorted(x for x in ext if x not in STDLIB)
        for lib in libs:
            third_party[lib].add(p)
        file_external[p] = libs
 
    out_adj: Dict[str, List[str]] = {ids[p]: [] for p in paths}
    in_adj: Dict[str, List[str]] = {ids[p]: [] for p in paths}
    edges = []
    for n, (s, t) in enumerate(sorted(edge_pairs), 1):
        out_adj[ids[s]].append(ids[t])
        in_adj[ids[t]].append(ids[s])
        edges.append({"data": {"id": f"e_{n}", "source": ids[s], "target": ids[t]}})
 
    comps = [c for c in strongly_connected(out_adj) if len(c) > 1]
    node_comp = {nid: i for i, comp in enumerate(comps) for nid in comp}
    for e in edges:
        d = e["data"]
        d["isCyclic"] = d["source"] in node_comp and node_comp.get(d["source"]) == node_comp.get(d["target"])
 
    do_blast = len(paths) <= BLAST_RADIUS_LIMIT
    nodes = []
    for p in paths:
        nid, info = ids[p], infos[p]
        fan_in, fan_out = len(in_adj[nid]), len(out_adj[nid])
        deps = fan_in + fan_out
        cyclic = nid in node_comp
        health, reasons, is_god = score_file(info, deps, cyclic)
        data = {
            "id": nid,
            "label": label[p],
            "lines": info["lines"],
            "sloc": info["sloc"],
            "functions": info["functions"],
            "classes": info["classes"],
            "complexity": info["complexity"],
            "maxFuncLen": info["maxFuncLen"],
            "todos": info["todos"],
            "hasDocstring": info["hasDocstring"],
            "fanIn": fan_in,
            "fanOut": fan_out,
            "blastRadius": blast_radius(nid, in_adj) if do_blast else fan_in,
            "complexityScore": info["lines"] + deps * 15,
            "healthScore": health,
            "risk": "healthy" if health >= 80 else "watch" if health >= 55 else "critical",
            "isGodFile": is_god,
            "isCyclic": cyclic,
            "reasons": reasons,
            "external": file_external[p],
            "instability": instability(fan_in, fan_out),
            "typeCoverage": info["typeCoverage"], "docCoverage": info["docCoverage"], "smells": info["smells"],
        }
        if info["parseError"]:
            data["parseError"] = info["parseError"]
        nodes.append({"data": data})
 
    by_id = {n["data"]["id"]: n["data"] for n in nodes}
 
    # ---- findings: what a reviewer should look at first ----
    findings = []
    for comp in sorted(comps, key=len, reverse=True):
        breaker = cycle_breaker(comp, out_adj) if len(comp) <= 40 else None
        names = sorted(by_id[x]["label"] for x in comp)
        shown = " \u2194 ".join(names) if len(names) <= 4 else ", ".join(names[:4]) + f" +{len(names) - 4} more"
        findings.append({
            "type": "cycle", "severity": "high",
            "title": f"Circular import across {len(comp)} files",
            "detail": shown,
            "suggestion": "Move the code both files need into a third module, or import lazily inside the function that needs it.",
            "nodes": sorted(comp),
            "cycleBreaker": {"source": by_id[breaker[0]]["label"], "target": by_id[breaker[1]]["label"]} if breaker else None,
        })
    gods = sorted((d for d in by_id.values() if d["isGodFile"]),
                  key=lambda d: d["complexityScore"], reverse=True)
    for d in gods[:10]:
        findings.append({
            "type": "god", "severity": "medium",
            "title": f"{d['label']} is doing too much",
            "detail": "; ".join(d["reasons"]),
            "suggestion": "Split it by responsibility and move its longest functions into focused modules.",
            "nodes": [d["id"]],
        })
    errs = [d for d in by_id.values() if d.get("parseError")]
    if errs:
        findings.append({
            "type": "syntax", "severity": "medium",
            "title": f"{len(errs)} file{'s' if len(errs) != 1 else ''} could not be parsed",
            "detail": "; ".join(f"{d['label']}: {d['parseError']}" for d in errs[:3]),
            "suggestion": "Imports from these files are missing from the graph until the syntax errors are fixed.",
            "nodes": [d["id"] for d in errs],
        })
    hubs = sorted((d for d in by_id.values() if d["fanIn"] >= 3),
                  key=lambda d: (d["blastRadius"], d["fanIn"]), reverse=True)
    if hubs:
        d = hubs[0]
        findings.append({
            "type": "hub", "severity": "info",
            "title": f"{d['label']} is a critical hub",
            "detail": f"{d['fanIn']} files import it directly; a change can ripple to {d['blastRadius']} files.",
            "suggestion": "Keep its public API small and stable, and cover it with tests before refactoring.",
            "nodes": [d["id"]],
        })
 
    for d in by_id.values():
        for smell in d['smells']:
            findings.append({'type':'security','severity':'medium','title':smell['title'], 'detail':d['label']+': '+smell['detail'], 'suggestion':'Review input validation and safer alternatives; static heuristic, not a confirmed vulnerability.', 'nodes':[d['id']], 'line':smell['line']})
    healths = [d["healthScore"] for d in by_id.values()]
    stats = {
        "files": len(nodes),
        "edges": len(edges),
        "lines": sum(d["lines"] for d in by_id.values()),
        "cycles": len(comps),
        "godFiles": len(gods),
        "parseErrors": len(errs),
        "avgHealth": round(sum(healths) / len(healths)) if healths else 100,
        "stdlibModules": len(stdlib_used),
        "thirdParty": [
            {"name": k, "count": len(v)}
            for k, v in sorted(third_party.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        ][:30],
    }
    graph = {"nodes": nodes, "edges": edges, "findings": findings, "stats": stats}
    return graph, {ids[p]: sources[p] for p in paths}
