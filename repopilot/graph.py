from .config import *
class Resolver:
    def __init__(self, paths: List[str]):
        self.paths = set(paths)
        self.index: Dict[str, List[str]] = defaultdict(list)
        # index every dotted *suffix* of every module path so `app.utils`
        # resolves whether the file lives at app/utils.py or src/app/utils.py
        for p in paths:
            parts = self.module_parts(p)[0]
            for i in range(len(parts)):
                self.index[".".join(parts[i:])].append(p)
 
    @staticmethod
    def module_parts(path: str) -> Tuple[List[str], bool]:
        parts = list(PurePosixPath(path).with_suffix("").parts)
        is_pkg = bool(parts) and parts[-1] == "__init__"
        if is_pkg:
            parts = parts[:-1]
        return parts, is_pkg
 
    @staticmethod
    def _pick(cands: List[str], origin: str) -> str:
        odir = PurePosixPath(origin).parent.parts
 
        def score(c: str):
            shared = 0
            for a, b in zip(odir, PurePosixPath(c).parent.parts):
                if a != b:
                    break
                shared += 1
            return (shared, -len(c))
 
        return max(cands, key=score)
 
    def _absolute(self, dotted: str, origin: str) -> Optional[str]:
        cands = [c for c in self.index.get(dotted, []) if c != origin]
        return self._pick(cands, origin) if cands else None
 
    def _module_file(self, p: PurePosixPath) -> Optional[str]:
        for cand in (str(p) + ".py", str(p / "__init__.py")):
            if cand in self.paths:
                return cand
        return None
 
    def _longest_prefix(self, parts: List[str], origin: str) -> Optional[str]:
        for k in range(len(parts), 0, -1):
            hit = self._absolute(".".join(parts[:k]), origin)
            if hit:
                return hit
        return None
 
    def resolve(self, origin: str, rec: dict) -> Tuple[Set[str], Set[str]]:
        """-> (repo files imported, external top-level package names)"""
        targets: Set[str] = set()
        external: Set[str] = set()
 
        if rec["kind"] == "import":
            for name in rec["names"]:
                parts = name.split(".")
                hit = self._longest_prefix(parts, origin)
                if hit:
                    targets.add(hit)
                else:
                    external.add(parts[0])
            return targets, external
 
        level, module, names = rec["level"], rec["module"], rec["names"]
        if level > 0:                                         # from . import x / from ..pkg import y
            base = PurePosixPath(origin).parent
            for _ in range(level - 1):
                base = base.parent
            mod_path = base / module.replace(".", "/") if module else base
            if module:
                parent_file = self._module_file(mod_path)
            else:
                init = str(base / "__init__.py")
                parent_file = init if init in self.paths else None
            for name in names:
                sub = self._module_file(mod_path / name) if name != "*" else None
                if sub:
                    targets.add(sub)
                elif parent_file:
                    targets.add(parent_file)
            return targets, external
 
        if not module:
            return targets, external
        top = module.split(".")[0]
        for name in names:
            hit = self._absolute(f"{module}.{name}", origin) if name != "*" else None
            if not hit:
                hit = self._longest_prefix(module.split("."), origin)
            if hit:
                targets.add(hit)
            else:
                external.add(top)
        return targets, external
 
 
# --------------------------------------------------------------------------- #
# Graph algorithms
# --------------------------------------------------------------------------- #
def strongly_connected(adj: Dict[str, List[str]]) -> List[List[str]]:
    """Iterative Tarjan. Returns every SCC; components with >1 node are import cycles."""
    index: Dict[str, int] = {}
    low: Dict[str, int] = {}
    on_stack: Set[str] = set()
    stack: List[str] = []
    out: List[List[str]] = []
    counter = 0
 
    for root in adj:
        if root in index:
            continue
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        work = [(root, iter(adj[root]))]
        while work:
            v, it = work[-1]
            descended = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter
                    counter += 1
                    stack.append(w)
                    on_stack.add(w)
                    work.append((w, iter(adj[w])))
                    descended = True
                    break
                if w in on_stack:
                    low[v] = min(low[v], index[w])
            if descended:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                out.append(comp)
    return out
 
 
def blast_radius(start: str, rev_adj: Dict[str, List[str]]) -> int:
    """How many files (transitively) depend on `start`."""
    seen = {start}
    q = deque([start])
    while q:
        for nxt in rev_adj[q.popleft()]:
            if nxt not in seen:
                seen.add(nxt)
                q.append(nxt)
    return len(seen) - 1

def instability(fan_in, fan_out):
    return round(fan_out / (fan_in + fan_out), 3) if fan_in + fan_out else 0.0

def cycle_breaker(component, adjacency):
    members = set(component)
    candidates = [(a,b) for a in sorted(members) for b in sorted(adjacency[a]) if b in members]
    def score(edge):
        sub = {a: [b for b in adjacency[a] if b in members and (a,b) != edge] for a in members}
        return sum(len(c)**2 for c in strongly_connected(sub) if len(c)>1)
    return min(candidates, key=lambda e: (score(e), e)) if candidates else None
