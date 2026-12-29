"""Presentation: a BranchDiff as Mermaid text and as one self-contained HTML page."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from html import escape

from .domain import BranchDiff, Edge, ModuleId, name
from .highlight import highlight
from .metrics import Report, Rollup, Row

MERMAID_CDN = "https://cdn.jsdelivr.net/npm/mermaid@11.16.1/dist/mermaid.esm.min.mjs"
# ELK routes lines at right angles into each box's side; dagre, Mermaid's default, bends them through its waypoints.
ELK_CDN = "https://cdn.jsdelivr.net/npm/@mermaid-js/layout-elk@0.2.3/dist/mermaid-layout-elk.esm.min.mjs"
# ponytail: one fixed budget. Mermaid refuses more than 500 edges, and well before that a picture stops being readable:
# the OpenEMR fork at `--root .` wanted 561 (17 between touched modules, 544 out to context). Upgrade path: a flag.
EDGE_BUDGET = 150
# Every color on the page and in the diagram. `--colors` lays {"light": {token: value}, "dark": {...}} over these.
PALETTE = {
    "light": {"bg": "#f5f6f8", "surface": "#ffffff", "ink": "#1b2230", "muted": "#5e6878", "rule": "#d9dde4", "edge": "#6b7483",
              "accent": "#2f5bd3", "accent-bg": "#e6ebf7", "add": "#1f8a4c", "add-bg": "#e3f4ea", "del": "#c23b3b", "del-bg": "#fbe8e8",
              "drift": "#c2410c", "drift-bg": "#fdebdf", "hdr": "#6b56c4",
              "kw": "#6d28d9", "str": "#0f766e", "com": "#5e6878", "num": "#b45309", "fn": "#1d4ed8", "ty": "#0e7490", "var": "#9a3412"},
    "dark": {"bg": "#12151b", "surface": "#1a1f28", "ink": "#e4e8ef", "muted": "#98a2b3", "rule": "#2a313d", "edge": "#7d8799",
             "accent": "#7aa2ff", "accent-bg": "#1c2742", "add": "#4cc27e", "add-bg": "#173323", "del": "#f07070", "del-bg": "#3a1a1c",
             "drift": "#fb923c", "drift-bg": "#3a2414", "hdr": "#b4a5f5",
             "kw": "#c4b5fd", "str": "#5eead4", "com": "#98a2b3", "num": "#fbbf24", "fn": "#93c5fd", "ty": "#67e8f9", "var": "#fdba74"},
}
# A value lands inside <style>: no `;`, `:`, braces, quotes or angle brackets, so it cannot end the rule or the element.
COLOR_VALUE = re.compile(r"^[#\w(),.%/ -]+$")
HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def palette(overrides: dict | None = None) -> dict[str, dict[str, str]]:
    """PALETTE with `overrides` laid over it. Raises ValueError on an unknown mode or token, or a value that is not a plain CSS value."""
    out = {mode: dict(tokens) for mode, tokens in PALETTE.items()}
    for mode, tokens in (overrides or {}).items():
        if mode not in out or not isinstance(tokens, dict):
            raise ValueError(f"colors: {mode!r} is not a mode; use {{\"light\": {{...}}, \"dark\": {{...}}}}")
        for token, value in tokens.items():
            if token not in out[mode]:
                raise ValueError(f"colors: unknown token {token!r}; known: {', '.join(out[mode])}")
            if not isinstance(value, str) or not COLOR_VALUE.match(value):
                raise ValueError(f"colors: {mode}.{token} = {value!r} is not a plain CSS color")
            out[mode][token] = value
    return out


def _vars(tokens: dict[str, str]) -> str:
    return " ".join(f"--{k}: {v};" for k, v in tokens.items())


def drift_count(verdicts: dict[str, str]) -> int:
    return sum(v == "drift" for v in verdicts.values())


def summary(bd: BranchDiff, verdicts: dict[str, str], excluded: int | None = None, views: int | None = None) -> str:
    drift = drift_count(verdicts)
    line = f"nodes +{len(bd.added)} −{len(bd.removed)} ~{len(bd.changed)} edges +{len(bd.edges_added)} −{len(bd.edges_removed)} drift={drift}"
    return (line + (f" excluded={excluded}" if excluded is not None else "") + (f" views={views}" if views is not None else "")
            + (f" outside={len(bd.outside)}" if bd.outside else ""))


def plural(n: int, noun: str) -> str:
    return f"{n} {noun}" + ("" if n == 1 else "s")


OUTSIDE_LIMIT = 200  # a vendored tree or regenerated fixtures can change thousands of files; the page names this many


def _stat(s: tuple[int, int] | None) -> str:
    return "binary" if s is None else f"+{s[0]} −{s[1]}"


def touched(bd: BranchDiff) -> set[ModuleId]:
    out = bd.added | bd.removed | set(bd.changed)
    for e in bd.edges_added + bd.edges_removed:
        out |= {e.src, e.dst}
    return out


def _grow(bd: BranchDiff, inside: list[ModuleId], cap: float = math.inf, budget: int = EDGE_BUDGET) -> list[ModuleId]:
    """`inside` (touched modules), then untouched modules one hop from them, most-connected first, while the drawn edges
    fit `budget` and the modules fit `cap`."""
    hot, have = touched(bd), set(inside)
    edges = set(bd.base.edges) | set(bd.head.edges)
    ties = Counter(b if a in have else a for a, b in edges if (a in have) != (b in have))
    used = sum(a in have and b in have for a, b in edges)
    out = list(inside)
    for module, n in sorted(ties.items(), key=lambda kv: (-kv[1], kv[0])):
        if module in hot:
            continue
        if used + n > budget or len(out) >= cap:
            break
        out.append(module)
        used += n
    return out


def drawn(bd: BranchDiff, budget: int = EDGE_BUDGET) -> tuple[list[ModuleId], int]:
    """The touched nodes, then modules one hop from them, most-connected first, while the drawn edges fit `budget`.
    Also the count of modules left out."""
    everything = bd.base.nodes | bd.head.nodes
    shown = _grow(bd, sorted(touched(bd) & everything), budget=budget)
    return sorted(shown), len(everything) - len(shown)


@dataclass
class View:
    title: str
    touched: list[ModuleId]
    shown: list[ModuleId]
    rest: int
    elsewhere: dict[ModuleId, int]


def views(bd: BranchDiff, max_nodes: int) -> list[View]:
    """The touched modules split into views of at most `max_nodes` drawn modules. A group grows through its own touched
    neighbours while the group plus every touched neighbour fits, and those neighbours are drawn as context, so an edge
    between two touched modules is drawn in the view of either end. Untouched context fills what is left."""
    if max_nodes < 3:
        raise ValueError(f"--max-nodes must be at least 3, got {max_nodes}")
    hot = touched(bd)
    everything = bd.base.nodes | bd.head.nodes
    near: dict[ModuleId, set[ModuleId]] = {m: set() for m in hot}
    for a, b in set(bd.base.edges) | set(bd.head.edges):
        if a in hot and b in hot:
            near[a].add(b)
            near[b].add(a)
    reach = lambda group: set(group).union(*(near[m] for m in group))  # noqa: E731
    # ponytail: greedy, recomputing reach per candidate (quadratic in a group's size); not a minimum number of views.
    free, groups = set(hot), []
    for seed in sorted(hot):
        if seed not in free:
            continue
        group, grew = [seed], True
        free.discard(seed)
        while grew:
            grew = False
            for m in sorted(reach(group) & free):
                if len(reach(group + [m])) <= max_nodes:
                    group.append(m)
                    free.discard(m)
                    grew = True
        groups.append(group)
    home = {m: k for k, group in enumerate(groups, 1) for m in group}
    out = []
    for group in groups:
        # Only a lone module can overflow; it keeps its best-connected touched neighbours, the likeliest to overflow too.
        # ponytail: two adjacent overflowing modules can still drop each other's edge (the test starts at N=5 for that).
        visitors = sorted(reach(group) - set(group), key=lambda m: (-len(near[m]), m))[: max_nodes - len(group)]
        shown = _grow(bd, group + visitors, cap=max_nodes)
        more = len(group) - 1
        title = name(group[0]) + (f" and {more} more" if more else "")
        out.append(View(title, group, shown, len(everything - hot - set(shown)), {m: home[m] for m in visitors}))
    return out


def edges(bd: BranchDiff) -> list[tuple[Edge, str]]:
    """Every edge of either revision, as (edge, "new" | "same" | "removed"): head's sorted, then the removed ones."""
    new = set(bd.head.edges) - set(bd.base.edges)
    return [(e, "new" if key in new else "same") for key, e in sorted(bd.head.edges.items())] + [(e, "removed") for e in bd.edges_removed]


def _candidates(bd: BranchDiff, shown: list[ModuleId]) -> list[tuple[Edge, str]]:
    hot, ids = touched(bd), set(shown)
    return [(e, k) for e, k in edges(bd) if e.src in ids and e.dst in ids and (e.src in hot or e.dst in hot)]


def context(bd: BranchDiff, shown: list[ModuleId]) -> tuple[dict[ModuleId, int], dict[ModuleId, int]]:
    """The untouched drawn modules as (used by, uses): how many touched modules each imports, or is imported by, most
    first. They are listed, not drawn: an untouched module's edges are all unchanged, and one arrow each is a hairball."""
    hot, used_by, uses = touched(bd), Counter(), Counter()
    for e, _ in _candidates(bd, shown):
        used_by.update([e.src] if e.src not in hot else [])
        uses.update([e.dst] if e.dst not in hot else [])
    first = lambda c: dict(sorted(c.items(), key=lambda kv: (-kv[1], kv[0])))  # noqa: E731
    return first(used_by), first(uses)


def links(bd: BranchDiff, shown: list[ModuleId]) -> list[tuple[Edge, str]]:
    """The drawn edges, in Mermaid's link order: both ends drawn and touched."""
    hot = touched(bd)
    return [(e, k) for e, k in _candidates(bd, shown) if e.src in hot and e.dst in hot]


ARROW = {"new": "==>", "same": "-->", "removed": "-.->"}
PILL = {"new": ' <span class="pill added">new</span>', "removed": ' <span class="pill removed">removed</span>', "same": ""}
NO_CHANGES = '<p class="muted pad">No changes in this module.</p>'


def _ids(bd: BranchDiff) -> dict[ModuleId, int]:
    """One number per module of either revision, so every view and the page agree on `n<i>` and `#n-<i>`."""
    return {m: i for i, m in enumerate(sorted(bd.base.nodes | bd.head.nodes))}


def badge(u: Rollup) -> str:
    """The metrics line under a module's name: complexity change, diff coverage, duplication written."""
    parts = [f"cx {u.ccn_delta:+g}"] if u.functions else []
    parts += [f"cov {u.coverage:.0%}"] if u.coverage is not None else []
    parts += [f"dup {u.clones}"] if u.clones else []
    return " · ".join(parts)


def badges(report: Report | None) -> dict[ModuleId, str]:
    return {m: b for m, u in report.modules.items() if (b := badge(u))} if report else {}


def _text(s: str) -> str:
    """A module name as Mermaid label text: it comes from a file path in the branch under review, so it is untrusted."""
    return escape(" ".join(s.split()))


def mermaid(bd: BranchDiff, verdicts: dict[str, str], shown: list[ModuleId], rest: int, elsewhere: dict[ModuleId, int] | None = None,
            badges: dict[ModuleId, str] | None = None) -> str:
    every = _ids(bd)
    ids = {m: f"n{every[m]}" for m in shown}
    elsewhere = elsewhere or {}
    hot = touched(bd)
    used_by, uses = context(bd, shown)
    boxes = [nid for m, nid in ids.items() if m in hot]
    lines = ["flowchart LR"]
    for m, nid in ids.items():
        if m not in hot:
            continue
        facts = [f"+{bd.changed[m][0]} −{bd.changed[m][1]}"] if m in bd.changed else []
        facts += [f"in view {elsewhere[m]}"] if m in elsewhere else []
        facts += [badges[m]] if badges and m in badges else []
        label = f"<b>{_text(name(m))}</b>" + "".join(f"<br/><span class='facts'>{f}</span>" for f in facts)
        cls = ":::added" if m in bd.added else ":::removed" if m in bd.removed else ":::changed" if m in bd.changed else ""
        lines.append(f'  {nid}["{label}"]{cls}')
    for key, title, names in (("usedby", "used by, unchanged", used_by), ("uses", "uses, unchanged", uses)):
        if names:
            rows = "".join(f"<br/><a href='#n-{every[m]}'>{_text(name(m))}</a> <span class='facts'>×{n}</span>" for m, n in names.items())
            lines.append(f'  {key}["<span class=\'facts\'>{title}</span>{rows}"]:::context')
    red = []
    for i, (e, kind) in enumerate(links(bd, shown)):
        lines.append(f"  {ids[e.src]} {ARROW[kind]} {ids[e.dst]}")
        if kind == "new" and verdicts.get(e.key) == "drift":
            red.append(i)
    # Invisible links set the lists left and right of the touched modules; they come last, so data.links indexes the rest.
    lines += [f"  usedby ~~~ {nid}" for nid in boxes] if used_by else []
    lines += [f"  {nid} ~~~ uses" for nid in boxes] if uses else []
    for nid in boxes:
        lines.append(f'  click {nid} href "#n-{nid[1:]}" _self')
    lines += [
        # Shape only: colors come from the page's palette, by class, so they follow --colors and dark mode.
        "  classDef added stroke-width:2px",
        "  classDef removed stroke-width:2px,stroke-dasharray:5 3",
        "  classDef changed stroke-width:2px",
    ]
    # Right-angled lines read as a hand-drawn map; set in the source so a .mmd rendered elsewhere draws them too.
    lines.append("  linkStyle default interpolate step")
    if red:
        lines.append(f"  linkStyle {','.join(map(str, red))} stroke-width:3px")
    return "\n".join(lines) + "\n"


def view_mermaid(bd: BranchDiff, verdicts: dict[str, str], view: View, badges: dict[ModuleId, str] | None = None) -> str:
    return f"%% view: {_text(view.title)}\n" + mermaid(bd, verdicts, view.shown, view.rest, view.elsewhere, badges)


def _files(text: str) -> list[tuple[str, list[str]]]:
    """`git diff` text as (path, lines) per file. With --no-renames both header paths are the same, so it is the first half."""
    out: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        if line.startswith("diff --git a/"):
            both = line[len("diff --git a/"):]
            out.append((both[: (len(both) - 3) // 2], []))
        elif out:
            out[-1][1].append(line)
    return out


class Anchors:
    """Every diff line and file on the page gets an id; `where` finds the one for a (path, side, line) of an edge."""

    def __init__(self):
        self.files = 0
        self.lines: dict[tuple[str, str, int], str] = {}
        self.paths: dict[str, str] = {}

    def diff_html(self, text: str, numstat: dict[str, tuple[int, int] | None],
                  sources: dict[str, str] | None = None, removed: set[str] | None = None) -> str:
        sources, removed = sources or {}, removed or set()
        return "\n".join(self._file_html(path, lines, numstat.get(path), sources.get(path), path in removed)
                         for path, lines in _files(text))

    def _file_html(self, path: str, lines: list[str], stat: tuple[int, int] | None, source: str | None, gone: bool) -> str:
        fid = f"f{self.files}"
        self.files += 1
        self.paths.setdefault(path, fid)
        rows, old, new = [], None, None
        for j, line in enumerate(lines):
            if hunk := HUNK.match(line):
                old, new = int(hunk.group(1)), int(hunk.group(2))
                rows.append(f'<span class="l hdr">{escape(line)}</span>')
            elif old is None or line.startswith("\\"):
                if not line.startswith(("index ", "--- ", "+++ ")):
                    rows.append(f'<span class="l meta">{escape(line)}</span>')
            else:
                kind = "add" if line.startswith("+") else "del" if line.startswith("-") else "ctx"
                o, n = (old if kind != "add" else None), (new if kind != "del" else None)
                lid = f"{fid}-{j}"
                marks = ""
                if o is not None:
                    self.lines.setdefault((path, "o", o), lid)
                    marks += f' data-o="{o}"'
                    old += 1
                if n is not None:
                    self.lines.setdefault((path, "n", n), lid)
                    marks += f' data-n="{n}"'
                    new += 1
                body = highlight(path, line[1:]) if line else ""
                rows.append(f'<span class="l {kind}" id="{lid}"{marks}><i>{o or ""}</i><i>{n or ""}</i>{escape(line[:1])}{body}</span>')
        counts = f' <span class="muted">+{stat[0]} −{stat[1]}</span>' if stat else ""
        # Binary files have no text worth expanding. A missing source keeps the plain header, which is what a
        # caller that only has the hunks (tests, a page built without file reads) still renders.
        if source is None or "\0" in source:
            head = f'<div class="fname mono">{escape(path)}{counts}</div>'
            full = ""
        else:
            head = (f'<button type="button" class="fname mono" aria-expanded="false">{escape(path)}{counts}'
                    f'<span class="hint more">full file</span><span class="hint less">changes</span></button>')
            full = self._full_html(fid, path, source, lines, gone)
        return f'<div class="file" id="{fid}">{head}<pre class="diff hunks">{"".join(rows)}</pre>{full}</div>'

    def _full_html(self, fid: str, path: str, source: str, lines: list[str], gone: bool) -> str:
        """The whole file at the revision the diff left: head, or base when the file was removed.
        Added head lines keep the diff's green; a removed file is red throughout. Line ids stay on the hunks,
        so an edge link still lands on the change; the page moves that link onto this view when it is open."""
        changed, new = set(), None
        for line in lines:
            if hunk := HUNK.match(line):
                new = int(hunk.group(2))
            elif new is None or line.startswith(("\\", "-")):
                continue
            elif line.startswith("+"):
                changed.add(new)
                new += 1
            else:
                new += 1
        rows = []
        for i, line in enumerate(source.splitlines(), 1):
            kind = "del" if gone else "add" if i in changed else "ctx"
            mark = "-" if gone else "+" if i in changed else " "
            old, head = (i, "") if gone else ("", i)
            side = f'data-o="{i}"' if gone else f'data-n="{i}"'
            rows.append(f'<span class="l {kind}" id="{fid}-{"o" if gone else "n"}{i}" {side}>'
                        f'<i>{old}</i><i>{head}</i>{mark}{highlight(path, line)}</span>')
        return f'<pre class="diff full">{"".join(rows)}</pre>'

    def source_html(self, paths: list[str], sources: dict[str, str], removed: set[str] | None = None) -> str:
        """Unchanged files: a header that expands to the code, and a second click that hides it again."""
        removed = removed or set()
        blocks = []
        for path in paths:
            source = sources.get(path)
            if source is None or "\0" in source:
                continue
            fid = f"f{self.files}"
            self.files += 1
            self.paths.setdefault(path, fid)
            gone = path in removed
            side = "o" if gone else "n"
            for i, _ in enumerate(source.splitlines(), 1):
                self.lines.setdefault((path, side, i), f"{fid}-{side}{i}")
            head = (f'<button type="button" class="fname mono" aria-expanded="false">{escape(path)}'
                    f'<span class="hint more">show</span><span class="hint less">hide</span></button>')
            blocks.append(f'<div class="file" id="{fid}">{head}{self._full_html(fid, path, source, [], gone)}</div>')
        return "\n".join(blocks)

    def where(self, e: Edge, kind: str, panel: str | None) -> str | None:
        """The edge's own diff line, else its file's diff, else its source module's panel."""
        side = "o" if kind == "removed" else "n"
        return self.lines.get((e.file, side, e.line)) or self.paths.get(e.file) or panel


INSTALL_HINT = ('<p class="muted">No metrics library found. For complexity and duplication, <code>pip install lizard</code>; '
                'for Python maintainability, <code>pip install radon</code>, into the Python that runs branch-graph. '
                'Coverage comes from a report passed with <code>--coverage</code>.</p>')


def _num(v: float | None) -> str:
    return "—" if v is None else f"{v:g}"


def _change(b: float | None, h: float | None, higher_is_better: bool = False) -> str:
    """A table cell for a value before → after; worse or better only when both sides exist."""
    if b is not None and b == h:
        return f'<td class="num">{_num(h)}</td>'
    cls = ""
    if b is not None and h is not None:
        cls = " better" if (h > b) == higher_is_better else " worse"
    return f'<td class="num{cls}">{_num(b)} → {_num(h)}</td>'


def _pct(covered: int, executable: int) -> str:
    return f"{covered / executable:.0%}" if executable else "—"


def _metrics_section(report: Report, module_link) -> str:
    if not report.tools and not report.reports:
        return f'<section id="metrics"><h2>Metrics</h2>{INSTALL_HINT}</section>'
    body = "".join(
        f"<tr><td>{module_link(m)}</td><td class=\"num\">{u.functions}</td>"
        f'<td class="num{" worse" if u.ccn_delta > 0 else " better" if u.ccn_delta < 0 else ""}">{u.ccn_delta:+g}</td>'
        f'<td class="num">{_num(u.ccn_max) if u.functions else "—"}</td><td class="num">{u.clones}</td>'
        f'<td class="num">{_pct(u.covered, u.executable)}</td></tr>'
        for m, u in sorted(report.modules.items())
    ) or '<tr><td colspan="6" class="muted">No function, clone or covered line the branch touched.</td></tr>'
    hint = "" if report.tools else INSTALL_HINT
    return (f'<section id="metrics"><h2>Metrics</h2>{hint}<div class="scroll"><table><thead><tr><th>Module</th><th>Functions touched</th>'
            f'<th>Complexity Δ</th><th>Worst complexity</th><th>Duplication written</th><th>Diff coverage</th></tr></thead><tbody>{body}'
            '</tbody></table></div></section>')


def _metrics_panel(report: Report, paths: set[str], anchors: Anchors) -> str:
    """One module's touched functions by class, the duplication it wrote, and per-file values (radon's MI)."""
    out = []
    rows = [r for r in report.rows if r.path in paths]
    if rows:
        body, last = [], object()
        for r in sorted(rows, key=lambda r: (r.path, r.cls or "", (r.head or r.base).start)):
            if (r.path, r.cls) != last:
                cls = f"{escape(r.cls)} " if r.cls else ""
                body.append(f'<tr class="cls"><td colspan="5" class="mono">{cls}<span class="muted">{escape(r.path)}</span></td></tr>')
            last = (r.path, r.cls)
            f, side = (r.head, "n") if r.head else (r.base, "o")
            target = anchors.lines.get((r.path, side, f.start)) or anchors.paths.get(r.path)
            label = f"{escape(r.name)}{PILL['new'] if not r.base else PILL['removed'] if not r.head else ''}"
            where = f"{escape(r.path)}:{f.start}"
            cell = f'<a class="mono" href="#{target}" title="{where}">{label}</a>' if target else f'<span class="mono" title="{where}">{label}</span>'
            body.append(f"<tr><td>{cell}</td>{_change(r.value('base', 'ccn'), r.value('head', 'ccn'))}"
                        f"{_change(r.value('base', 'nloc'), r.value('head', 'nloc'))}{_change(r.value('base', 'params'), r.value('head', 'params'))}"
                        f'<td class="num">{_pct(r.covered, r.executable)}</td></tr>')
        out.append('<div class="metrics"><h3>Functions touched</h3><div class="scroll"><table><thead><tr><th>Function</th><th>Complexity</th>'
                   f'<th>Lines</th><th>Params</th><th>Coverage</th></tr></thead><tbody>{"".join(body)}</tbody></table></div></div>')
    clones = [c for c in report.clones if any(p in paths for p, _, _ in c.snippets)]
    if clones:
        def spot(p: str, a: int, b: int) -> str:
            target = anchors.lines.get((p, "n", a)) or anchors.paths.get(p)
            text = f"{escape(p)}:{a}–{b}"
            return f'<a class="mono" href="#{target}">{text}</a>' if target else f'<span class="mono">{text}</span>'
        li = "".join(f"<li>{' ≈ '.join(spot(*s) for s in c.snippets)}</li>" for c in clones)
        out.append(f'<div class="metrics"><h3>Duplication written <span class="muted">{len(clones)}</span></h3><ul>{li}</ul></div>')
    files = sorted(p for p in paths if p in report.base_files or p in report.head_files)
    if files:
        li = "".join(
            f'<li><span class="mono">{escape(p)}</span> maintainability '
            f'{_num(report.base_files.get(p, {}).get("mi"))} → {_num(report.head_files.get(p, {}).get("mi"))}</li>' for p in files)
        out.append(f'<div class="metrics"><h3>Files</h3><ul>{li}</ul></div>')
    return "".join(out)


def page(bd: BranchDiff, title: str, subtitle: str, diagrams: list[tuple[str, str, list[ModuleId]]], verdicts: dict[str, str],
         notes: dict[str, str], hunks: dict[ModuleId, str], shown: list[ModuleId], rest: int,
         colors: dict[str, dict[str, str]] | None = None, excluded: int | None = None, metrics: Report | None = None,
         sources: dict[str, str] | None = None) -> str:
    """diagrams: (view title, Mermaid text, modules it draws); one untitled diagram when there are no views.
    shown: every drawn module, one panel each.
    sources: full text of each shown file, head revision, or base when the file was removed. Changed files
    expand from the hunks to that text. A module with no hunks expands from its file headers to the same text.
    Omitted, the page shows the hunks only."""
    every_id = _ids(bd)
    ids = {m: f"n-{every_id[m]}" for m in shown}
    anchors = Anchors()
    gone = set(bd.base.files) - set(bd.head.files)
    sources = sources or {}
    paths_of: dict[ModuleId, set[str]] = {m: set() for m in shown}
    for path, m in {**bd.base.files, **bd.head.files}.items():
        if m in paths_of:
            paths_of[m].add(path)
    diffs = {}
    for m in shown:
        html = anchors.diff_html(hunks.get(m, ""), bd.numstat, sources, gone)
        diffs[m] = html or anchors.source_html(sorted(paths_of[m]), sources, gone) or NO_CHANGES
    every = edges(bd)
    href = lambda e, kind: anchors.where(e, kind, ids.get(e.src))  # noqa: E731

    def code(e: Edge, kind: str) -> str:
        target = href(e, kind)
        text = f"{escape(e.file)}:{e.line}"
        return f'<a class="mono" href="#{target}">{text}</a>' if target else f'<span class="mono">{text}</span>'

    rows = [(e, "new", verdicts.get(e.key, "")) for e in bd.edges_added] + [(e, "removed", "removed") for e in bd.edges_removed]
    table = "\n".join(
        f'<tr><td class="mono">{escape(e.key)}</td><td>{code(e, kind)}</td>'
        f'<td><span class="pill {escape(v.replace(" ", "-"))}">{escape(v)}</span></td><td>{escape(notes.get(e.key, ""))}</td></tr>'
        for e, kind, v in rows
    ) or '<tr><td colspan="4" class="muted">No import edges added or removed.</td></tr>'

    def module_link(m: ModuleId) -> str:
        return f'<a class="mono" href="#{ids[m]}">{escape(name(m))}</a>' if m in ids else f'<span class="mono">{escape(name(m))}</span>'

    def connections(m: ModuleId) -> str:
        order = {"new": 0, "removed": 1, "same": 2}
        out = []
        for title, mine, other in (("Imports", "src", "dst"), ("Imported by", "dst", "src")):
            items = sorted(((e, k) for e, k in every if getattr(e, mine) == m), key=lambda ek: (order[ek[1]], getattr(ek[0], other)))
            li = "".join(f"<li>{module_link(getattr(e, other))}{PILL[k]} {code(e, k)}</li>" for e, k in items)
            out.append(f'<div><h3>{title} <span class="muted">{len(items)}</span></h3><ul>{li or "<li class=muted>none</li>"}</ul></div>')
        return f'<div class="conn">{"".join(out)}</div>'

    state = lambda m: "added" if m in bd.added else "removed" if m in bd.removed else "changed" if m in bd.changed else "context"  # noqa: E731
    details = "\n".join(
        f'<details id="{ids[m]}"><summary><span class="mono">{escape(name(m))}</span> <span class="pill {state(m)}">{state(m)}</span>'
        + (f' <span class="mono muted">+{bd.changed[m][0]} −{bd.changed[m][1]}</span>' if m in bd.changed else "")
        + f'</summary>{connections(m)}{_metrics_panel(metrics, paths_of[m], anchors) if metrics else ""}{diffs[m]}</details>'
        for m in shown
    )
    data: dict[str, list] = {"links": []}
    graphs = []
    for k, (view, mmd, drawn_here) in enumerate(diagrams, 1):
        gid = f"graph-{k}" if view else "graph"
        heading = f'<h3>View {k} · <span class="mono">{escape(view)}</span></h3>' if view else ""
        graphs.append(VIEW.format(heading=heading, gid=gid, first=len(data["links"]), mmd=escape(mmd)))
        data["links"] += [{"href": href(e, kind), "title": f"{e.key}  {e.file}:{e.line}",
                           "kind": "drift" if kind == "new" and verdicts.get(e.key) == "drift" else kind}
                          for e, kind in links(bd, drawn_here)]
    chips = [("added", f"+{len(bd.added)} modules"), ("removed", f"−{len(bd.removed)} modules"), ("changed", f"~{len(bd.changed)} changed"),
             ("context", f"+{len(bd.edges_added)} / −{len(bd.edges_removed)} edges"), ("drift", f"{sum(v == 'drift' for v in verdicts.values())} drift")]
    chips += [("context", f"{excluded} excluded")] if excluded is not None else []
    outside = sorted(bd.outside.items())
    label = f"{plural(len(outside), 'changed file')} outside the graph"
    chips += [("context", label)] if outside else []
    counted = [s for _, s in outside if s]
    more = len(outside) - OUTSIDE_LIMIT
    outside_html = (
        f'<details class="outside"><summary>{label} '
        f'<span class="mono muted">+{sum(p for p, _ in counted)} −{sum(m for _, m in counted)}</span></summary><div class="metrics"><ul>'
        + "".join(f'<li><span class="mono">{escape(path)}</span> <span class="mono muted">{_stat(s)}</span></li>'
                  for path, s in outside[:OUTSIDE_LIMIT])
        + (f'<li class="muted">… and {more} more; --json lists every one</li>' if more > 0 else "")
        + "</ul></div></details>") if outside else ""
    return TEMPLATE.format(
        title=escape(title), subtitle=escape(subtitle), cdn=MERMAID_CDN, elk=ELK_CDN, graphs="\n".join(graphs), table=table, details=details,
        metrics=_metrics_section(metrics, module_link) if metrics else "",
        chips="".join(f'<span class="pill {c}">{escape(t)}</span>' for c, t in chips),
        caption=f'<p>{plural(rest, "untouched module")} not drawn.</p>' if rest else "", outside=outside_html,
        data=json.dumps(data).replace("</", "<\\/"),
        light=_vars((colors or PALETTE)["light"]), dark=_vars((colors or PALETTE)["dark"]),
    )


VIEW = """<div class="view">{heading}<div class="scroll"><div class="graph" id="{gid}" data-first="{first}"><p class="muted drawing">Drawing the module graph…</p></div></div><p class="focus" hidden></p>
<pre class="mmd" hidden>{mmd}</pre></div>"""

TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap">
<style>
:root {{
  {light}
  --sans: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif; --mono: "IBM Plex Mono", ui-monospace, "SF Mono", Menlo, monospace;
}}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ color-scheme: dark; {dark} }} }}
:root[data-theme="dark"] {{ color-scheme: dark; {dark} }}
html {{ color-scheme: light dark; }}
body {{ margin: 0; background: var(--bg); color: var(--ink); font: 15px/1.55 var(--sans); }}
main {{ max-width: 1100px; margin: 0 auto; padding: 28px 16px 64px; display: grid; gap: 28px; }}
main > * {{ min-width: 0; }}  /* a grid item grows to its widest table otherwise, and the page scrolls sideways on a phone */
h1 {{ font-size: 1.5rem; font-weight: 600; margin: 0; text-wrap: balance; }}
h2 {{ font-size: .78rem; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); margin: 0 0 10px; }}
header {{ display: grid; gap: 10px; }}
.mono {{ font-family: var(--mono); font-size: .86em; }}
.muted {{ color: var(--muted); }}
.chips {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.pill {{ display: inline-block; padding: 1px 9px; border-radius: 999px; font-size: .8rem; font-weight: 500; font-variant-numeric: tabular-nums; border: 1px solid var(--rule); color: var(--muted); }}
.pill.added, .pill.allowed {{ color: var(--add); background: var(--add-bg); border-color: transparent; }}
.pill.removed {{ color: var(--del); background: var(--del-bg); border-color: transparent; }}
.pill.drift {{ color: var(--drift); background: var(--drift-bg); border-color: transparent; }}
.pill.changed {{ color: var(--accent); border-color: var(--accent); }}
.scroll {{ overflow-x: auto; background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; }}
.graph {{ padding: 16px; min-height: 120px; }}
.graph .drawing {{ margin: 0; }}
.graph .mmd-fallback {{ margin: 8px 0 0; white-space: pre; overflow-x: auto; font: 12.5px/1.5 var(--mono); }}
.graph svg {{ max-width: none; }}
/* !important throughout: Mermaid scopes its own theme rules to the diagram's id, which outranks any class rule here. */
.graph svg .flowchart-link {{ stroke: var(--edge) !important; stroke-opacity: .35; }}
.graph svg .flowchart-link.k-new {{ stroke: var(--add) !important; stroke-opacity: 1; stroke-width: 2.5px !important; }}
.graph svg .flowchart-link.k-removed {{ stroke: var(--del) !important; stroke-opacity: 1; }}
.graph svg .flowchart-link.k-drift {{ stroke: var(--drift) !important; stroke-opacity: 1; stroke-width: 3px !important; }}
.graph svg .marker {{ fill: var(--edge) !important; stroke: var(--edge) !important; }}
.graph svg .node rect, .graph svg .node polygon {{ fill: var(--surface) !important; stroke: var(--ink) !important; stroke-width: 1.25px !important; }}
.graph svg .node.added rect {{ fill: var(--add-bg) !important; stroke: var(--add) !important; }}
.graph svg .node.removed rect {{ fill: var(--del-bg) !important; stroke: var(--del) !important; }}
.graph svg .node.changed rect {{ fill: var(--accent-bg) !important; stroke: var(--accent) !important; }}
.graph svg .nodeLabel {{ color: var(--ink) !important; text-align: left; }}
.graph svg .nodeLabel b {{ font-weight: 600; }}
.graph svg .nodeLabel .facts {{ color: var(--muted); font-size: 11px; }}
.graph svg .node.context rect {{ fill: none !important; stroke: var(--rule) !important; stroke-dasharray: 4 3; }}
.graph svg .nodeLabel a {{ color: var(--ink); text-decoration: none; }}
.graph svg .nodeLabel a:hover {{ text-decoration: underline; }}
table {{ border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }}
th, td {{ text-align: left; padding: 8px 12px; border-bottom: 1px solid var(--rule); vertical-align: top; }}
th {{ font-size: .75rem; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); font-weight: 600; }}
tr:last-child td {{ border-bottom: 0; }}
.modules {{ display: grid; gap: 8px; }}
details {{ background: var(--surface); border: 1px solid var(--rule); border-radius: 6px; scroll-margin-top: 16px; }}
details[open] {{ border-color: var(--accent); }}
summary {{ cursor: pointer; padding: 10px 14px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
summary:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
.pad {{ margin: 0; padding: 10px 14px; border-top: 1px solid var(--rule); }}
.conn {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 4px 24px; padding: 10px 14px; border-top: 1px solid var(--rule); }}
.conn h3 {{ font-size: .75rem; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); font-weight: 600; margin: 0 0 4px; }}
.conn ul {{ list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; max-height: 16rem; overflow-y: auto; }}
.conn li {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: baseline; }}
a {{ color: var(--accent); text-underline-offset: 2px; }}
.file {{ border-top: 1px solid var(--rule); }}
.fname {{ padding: 8px 14px; background: var(--bg); position: sticky; left: 0; }}
button.fname {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: baseline; width: 100%; border: 0; color: inherit; font: inherit; text-align: left; cursor: pointer; }}
button.fname .hint {{ color: var(--accent); font-size: 12px; }}
button.fname:focus-visible {{ outline: 2px solid var(--accent); outline-offset: -2px; }}
.file .hint.less, .file pre.full {{ display: none; }}
.file.open .hint.more, .file.open pre.hunks {{ display: none; }}
.file.open .hint.less {{ display: inline; }}
.file.open pre.full {{ display: block; }}
pre.diff {{ margin: 0; padding: 4px 0 10px; overflow-x: auto; font: 12.5px/1.5 var(--mono); }}
pre.diff .l {{ display: block; min-width: max-content; padding-right: 14px; white-space: pre; }}
pre.diff .l i {{ display: inline-block; width: 4.5ch; padding-right: 1ch; text-align: right; font-style: normal; color: var(--muted); user-select: none; }}
pre.diff .add {{ background: var(--add-bg); }}
pre.diff .del {{ background: var(--del-bg); }}
pre.diff .hdr {{ color: var(--hdr); padding-left: 11ch; margin-top: 6px; }}
pre.diff .meta {{ color: var(--muted); padding-left: 11ch; }}
pre.diff .kw {{ color: var(--kw); }}
pre.diff .str {{ color: var(--str); }}
pre.diff .com {{ color: var(--com); font-style: italic; }}
pre.diff .num {{ color: var(--num); }}
pre.diff .fn {{ color: var(--fn); }}
pre.diff .ty {{ color: var(--ty); }}
pre.diff .var {{ color: var(--var); }}
.flash {{ outline: 2px solid var(--accent); outline-offset: -2px; }}
.view + .view {{ margin-top: 20px; }}
.view h3 {{ font-size: .9rem; font-weight: 600; margin: 0 0 6px; }}
.legend {{ margin: 10px 0 0; color: var(--muted); font-size: .8rem; }}
.legend ul {{ display: flex; flex-wrap: wrap; gap: 6px 14px; list-style: none; margin: 0; padding: 0; }}
.legend li {{ display: inline-flex; align-items: center; gap: 6px; }}
.legend .box {{ width: 11px; height: 11px; border-radius: 2px; border: 1.5px solid var(--ink); background: var(--surface); }}
.legend .box.added {{ border-color: var(--add); background: var(--add-bg); }}
.legend .box.removed {{ border-color: var(--del); border-style: dashed; background: var(--del-bg); }}
.legend .box.changed {{ border-color: var(--accent); background: var(--accent-bg); }}
.legend .box.listed {{ border-color: var(--rule); border-style: dashed; background: none; }}
.legend .line {{ width: 18px; border-top: 2px solid var(--edge); }}
.legend .line.new {{ border-top-width: 3px; border-color: var(--add); }}
.legend .line.drift {{ border-top-width: 3px; border-color: var(--drift); }}
.legend .line.gone {{ border-top-style: dashed; border-color: var(--del); }}
.legend p {{ margin: 6px 0 0; }}
.outside {{ margin-top: 12px; }}
.focus {{ margin: 8px 0 0; display: flex; flex-wrap: wrap; gap: 6px 12px; align-items: baseline; }}
.focus[hidden] {{ display: none; }}
.focus button {{ font: inherit; font-size: .85rem; color: var(--muted); background: none; border: 1px solid var(--rule); border-radius: 999px; padding: 0 10px; cursor: pointer; }}
.graph .focusing .flowchart-link:not(.hl) {{ opacity: .1; }}
.graph .focusing .node:not(.hl) {{ opacity: .3; }}
.graph .flowchart-link.hl {{ stroke-width: 3px !important; stroke-opacity: 1; }}
.graph .hit {{ stroke: transparent !important; stroke-width: 14px !important; fill: none; pointer-events: stroke; cursor: pointer; }}
.graph .node {{ cursor: pointer; }}
td.num, th {{ font-variant-numeric: tabular-nums; }}
td.num {{ white-space: nowrap; }}
td.worse {{ color: var(--del); }}
td.better {{ color: var(--add); }}
tr.cls td {{ background: var(--bg); }}
.metrics {{ padding: 10px 14px; border-top: 1px solid var(--rule); }}
.metrics h3 {{ font-size: .75rem; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); font-weight: 600; margin: 0 0 6px; }}
.metrics ul {{ margin: 0; padding-left: 18px; display: grid; gap: 2px; }}
code {{ font-family: var(--mono); font-size: .86em; }}
</style>
<noscript>
<style>.graph, .legend {{ display: none; }} .mmd {{ display: block !important; white-space: pre; overflow: auto; padding: 16px; margin: 0; font: 12.5px/1.5 var(--mono); }}</style>
<p class="muted">JavaScript is off, so the diagram source is shown.</p>
</noscript>
</head>
<body>
<main>
  <header>
    <h1>{title}</h1>
    <div class="muted mono">{subtitle}</div>
    <div class="chips">{chips}</div>
  </header>
  <section>
    <h2>Module graph</h2>
{graphs}
    <div class="legend">
      <ul>
        <li><i class="box added" aria-hidden="true"></i>new</li>
        <li><i class="box removed" aria-hidden="true"></i>removed</li>
        <li><i class="box changed" aria-hidden="true"></i>changed <span class="mono">+N −M</span></li>
        <li><i class="line new" aria-hidden="true"></i>new import</li>
        <li><i class="line drift" aria-hidden="true"></i>drift</li>
        <li><i class="line gone" aria-hidden="true"></i>import removed</li>
        <li><i class="box listed" aria-hidden="true"></i>untouched neighbor ×N</li>
      </ul>
      {caption}
    </div>
    {outside}
  </section>
  <section>
    <h2>Import edges</h2>
    <div class="scroll"><table><thead><tr><th>Edge</th><th>Created at</th><th>Verdict</th><th>Why</th></tr></thead><tbody>
{table}
    </tbody></table></div>
  </section>
  {metrics}
  <section>
    <h2>Modules</h2>
    <div class="modules">
{details}
    </div>
  </section>
</main>
<script type="application/json" id="bg-data">{data}</script>
<script type="module">
// One module, so the code below runs after both imports; a failed load leaves window.mermaid unset and the source shown.
try {{
  window.mermaid = (await import("{cdn}")).default;
  window.mermaid.registerLayoutLoaders((await import("{elk}")).default);
}} catch (e) {{ window.mermaid = undefined; }}
(function () {{
  var root = document.documentElement;
  var asked = new URLSearchParams(location.search).get("theme");
  if (asked === "dark" || asked === "light") root.dataset.theme = asked;
  var dark = root.dataset.theme === "dark" || (root.dataset.theme !== "light" && matchMedia("(prefers-color-scheme: dark)").matches);
  var data = JSON.parse(document.getElementById("bg-data").textContent);

  function setOpen(file, open) {{
    file.classList.toggle("open", open);
    var head = file.querySelector("button.fname");
    if (head) head.setAttribute("aria-expanded", open ? "true" : "false");
  }}
  function go(id) {{
    var el = document.getElementById(id);
    if (!el) return;
    var file = el.closest(".file");
    // A line in a collapsed full file is hidden. Open that file so the link can land on the line.
    if (file && el.closest("pre.full") && !file.classList.contains("open")) setOpen(file, true);
    // The hunk line is hidden while the full file is open. Land on the same head line there; a deleted line
    // is not in that view, so close the expansion and show the hunk again.
    if (file && file.classList.contains("open") && el.closest("pre.hunks")) {{
      var line = el.getAttribute("data-n");
      var dest = line && file.querySelector('pre.full .l[data-n="' + line + '"]');
      if (dest) el = dest; else setOpen(file, false);
    }}
    for (var d = el; d; d = d.parentElement) if (d.tagName === "DETAILS") d.open = true;
    el.scrollIntoView({{ block: el.tagName === "DETAILS" ? "start" : "center" }});
    el.classList.add("flash");
    setTimeout(function () {{ el.classList.remove("flash"); }}, 1600);
  }}
  document.addEventListener("click", function (ev) {{
    var head = ev.target.closest("button.fname");
    if (head) {{
      var file = head.closest(".file");
      setOpen(file, !file.classList.contains("open"));
      return;
    }}
    var a = ev.target.closest("a");
    var href = a && (a.getAttribute("href") || a.getAttribute("xlink:href"));
    if (!href || href.charAt(0) !== "#") return;
    ev.preventDefault();
    var graph = a.closest(".graph");
    if (graph) focus(graph, href.slice(1)); else go(href.slice(1));
  }});
  var graphs = document.querySelectorAll(".graph");
  document.addEventListener("keydown", function (ev) {{ if (ev.key === "Escape") graphs.forEach(function (g) {{ focus(g, null); }}); }});

  function focus(graph, panel) {{
    var svg = graph.querySelector("svg"), bar = graph.closest(".view").querySelector(".focus");
    if (!svg) return;
    var nid = panel && "n" + panel.slice(2);
    if (!panel || svg.dataset.focus === nid) {{ svg.classList.remove("focusing"); delete svg.dataset.focus; bar.hidden = true; return; }}
    svg.dataset.focus = nid;
    svg.classList.add("focusing");
    var near = {{}}, out = 0, into = 0;
    near[nid] = true;
    svg.querySelectorAll("path.flowchart-link").forEach(function (p) {{
      // mermaid.render("g0", ...) prefixes every id, so L_n5_n7_0 arrives as g0-L_n5_n7_0.
      var m = /(?:^|-)L_(n\\d+)_(n\\d+)_\\d+$/.exec(p.id), on = !!m && (m[1] === nid || m[2] === nid);
      p.classList.toggle("hl", on);
      if (on) {{ near[m[1]] = near[m[2]] = true; if (m[1] === nid) out++; else into++; }}
    }});
    svg.querySelectorAll(".node").forEach(function (n) {{
      var m = /flowchart-(n\\d+)-/.exec(n.id);
      n.classList.toggle("hl", !!m && !!near[m[1]]);
    }});
    var summary = document.querySelector("#" + panel + " summary .mono");
    bar.innerHTML = "";
    var b = document.createElement("strong"); b.className = "mono"; b.textContent = summary ? summary.textContent : panel;
    var c = document.createElement("span"); c.className = "muted"; c.textContent = "imports " + out + " · imported by " + into + " drawn";
    var l = document.createElement("a"); l.href = "#" + panel; l.textContent = "connections and diff ↓";
    var x = document.createElement("button"); x.type = "button"; x.textContent = "clear";
    x.addEventListener("click", function () {{ focus(graph, null); }});
    bar.append(b, c, l, x);
    bar.hidden = false;
  }}

  function arm(svg, first) {{
    // Mermaid draws links in source order; their ids number per node pair, not per diagram, so the position is the index.
    svg.querySelectorAll("path.flowchart-link").forEach(function (p, j) {{
      var i = first + j, link = data.links[i];
      if (!link) return;
      p.classList.add("k-" + link.kind);
      var hit = p.cloneNode(false);
      hit.removeAttribute("id"); hit.removeAttribute("marker-end"); hit.removeAttribute("style");
      hit.setAttribute("class", "hit"); hit.dataset.link = i;
      var t = document.createElementNS("http://www.w3.org/2000/svg", "title"); t.textContent = link.title;
      hit.appendChild(t);
      p.parentNode.insertBefore(hit, p.nextSibling);
    }});
  }}

  // The base theme takes the page's own tokens, so --colors and dark mode reach the parts the CSS above does not name.
  var css = getComputedStyle(root), v = function (k) {{ return css.getPropertyValue("--" + k).trim(); }};
  if (window.mermaid) mermaid.initialize({{ startOnLoad: false, securityLevel: "loose", theme: "base", layout: "elk", elk: {{ nodePlacementStrategy: "NETWORK_SIMPLEX" }}, flowchart: {{ htmlLabels: true, nodeSpacing: 24, rankSpacing: 64 }},
    themeVariables: {{ darkMode: dark, background: v("surface"), primaryColor: v("surface"), primaryBorderColor: v("rule"),
                       primaryTextColor: v("ink"), lineColor: v("edge"), fontFamily: v("mono"), fontSize: "13px" }} }});
  // Mermaid sizes each box from its text, so it measures after the web font has loaded, not the fallback.
  function fail(graph, text, why) {{
    graph.innerHTML = "";
    var p = document.createElement("p"); p.className = "muted"; p.textContent = why;
    var pre = document.createElement("pre"); pre.className = "mmd-fallback"; pre.textContent = text;
    graph.append(p, pre);
  }}
  (document.fonts ? document.fonts.ready : Promise.resolve()).then(function () {{ graphs.forEach(function (graph, k) {{
    var text = graph.closest(".view").querySelector(".mmd").textContent;
    if (!window.mermaid) {{ fail(graph, text, "Mermaid did not load; the diagram source is below."); return; }}
    graph.addEventListener("click", function (ev) {{
      var hit = ev.target.closest(".hit");
      if (hit) go(data.links[+hit.dataset.link].href);
      else if (!ev.target.closest("a")) focus(graph, null);
    }});
    mermaid.render("g" + k, text).then(function (r) {{ graph.innerHTML = r.svg; arm(graph.querySelector("svg"), +graph.dataset.first); }})
      .catch(function () {{ fail(graph, text, "The diagram did not draw; the source is below."); }});
  }}); }});
}})();
</script>
</body>
</html>
"""
