"""The diagram draws what the branch touched and one hop around it, and nothing between two untouched modules."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))

from branch_graph import domain as d, render  # noqa: E402


class DrawnTest(unittest.TestCase):
    def test_context_to_context_edges_are_not_drawn(self):
        files = {f"{m}.py": (m,) for m in "tcxyz"}
        base = d.Graph(files=dict(files))
        head = d.Graph(files=dict(files))
        for g in (base, head):
            g.add(d.Edge(("x",), ("t",), "x.py", 1))
            g.add(d.Edge(("z",), ("t",), "z.py", 1))
            g.add(d.Edge(("x",), ("z",), "x.py", 2))
        head.add(d.Edge(("t",), ("c",), "t.py", 1))
        bd = d.diff(base, head, {"t.py": (1, 0)})
        shown, rest = render.drawn(bd)
        self.assertEqual(shown, [("c",), ("t",), ("x",), ("z",)])
        self.assertEqual(rest, 1)
        mmd = render.mermaid(bd, {}, shown, rest)
        self.assertEqual(mmd.count("-->") + mmd.count("==>"), 1)
        self.assertEqual(render.context(bd, shown), ({("x",): 1, ("z",): 1}, {}))


class ContextTest(unittest.TestCase):
    def test_untouched_neighbours_are_listed_with_how_many_touched_modules_they_meet(self):
        files = {f"{m}.py": (m,) for m in "abchu"}
        base, head = d.Graph(files=dict(files)), d.Graph(files=dict(files))
        for g in (base, head):
            for src in "abc":
                g.add(d.Edge((src,), ("h",), f"{src}.py", 1))
            g.add(d.Edge(("u",), ("a",), "u.py", 1))
        head.add(d.Edge(("a",), ("b",), "a.py", 2))
        bd = d.diff(base, head, {"a.py": (1, 0), "b.py": (1, 0), "c.py": (1, 0)})
        shown = [("a",), ("b",), ("c",), ("h",), ("u",)]
        self.assertEqual(render.context(bd, shown), ({("u",): 1}, {("h",): 3}))
        self.assertEqual([(e.src, e.dst) for e, _ in render.links(bd, shown)], [(("a",), ("b",))])
        mmd = render.mermaid(bd, {}, shown, 0)
        self.assertIn("<a href='#n-3'>h</a> <span class='facts'>×3</span>", mmd)
        self.assertIn("usedby ~~~ n0", mmd)
        self.assertNotIn("click n3 ", mmd)


class HostileNameTest(unittest.TestCase):
    def test_a_module_name_cannot_inject_markup_or_mermaid(self):
        evil = '<img src=x onerror=alert(1)>"]\nclick'
        files = {f"{m}.py": (m,) for m in ("a", evil, "u")}
        base, head = d.Graph(files=dict(files)), d.Graph(files=dict(files))
        for g in (base, head):
            g.add(d.Edge(("u",), (evil,), "u.py", 1))
        head.add(d.Edge(("a",), (evil,), "a.py", 1))
        bd = d.diff(base, head, {"a.py": (1, 0)})
        mmd = render.mermaid(bd, {}, [("a",), (evil,), ("u",)], 0)
        self.assertNotIn("<img", mmd)
        self.assertNotIn('"]\nclick', mmd)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;&quot;] click", mmd)


class BudgetTest(unittest.TestCase):
    """Context is added most-connected first while the drawn edges fit the budget; touched modules are always drawn."""

    def setUp(self):
        files = {f"{m}.py": (m,) for m in "tuabc"}
        base, head = d.Graph(files=dict(files)), d.Graph(files=dict(files))
        for g in (base, head):
            for src, dst in ("at", "au", "ta", "bt", "cu", "tu"):
                g.add(d.Edge((src,), (dst,), f"{src}.py", 1))
        self.bd = d.diff(base, head, {"t.py": (1, 0), "u.py": (0, 1)})

    def test_most_connected_context_first(self):
        self.assertEqual(render.drawn(self.bd, budget=4), ([("a",), ("t",), ("u",)], 2))

    def test_a_context_module_that_does_not_fit_stops_the_fill(self):
        self.assertEqual(render.drawn(self.bd, budget=3), ([("t",), ("u",)], 3))

    def test_touched_modules_are_drawn_even_over_budget(self):
        self.assertEqual(render.drawn(self.bd, budget=0), ([("t",), ("u",)], 3))

    def test_the_default_budget_draws_everything_here(self):
        self.assertEqual(render.drawn(self.bd)[1], 0)


class FocusIdsTest(unittest.TestCase):
    def test_click_focus_reads_mermaid_ids_that_carry_the_diagram_prefix(self):
        files = {f"{m}.py": (m,) for m in "ab"}
        base, head = d.Graph(files=dict(files)), d.Graph(files=dict(files))
        head.add(d.Edge(("a",), ("b",), "a.py", 1))
        bd = d.diff(base, head, {"a.py": (1, 0)})
        shown, rest = render.drawn(bd)
        html = render.page(bd, "t", "s", [("", render.mermaid(bd, {}, shown, rest), shown)], {}, {}, {}, shown, rest)
        edge = re.search(r"/([^/\n]*L_[^/\n]*)/\.exec\(p\.id\)", html)
        node = re.search(r"/([^/\n]*flowchart-[^/\n]*)/\.exec\(n\.id\)", html)
        self.assertIsNotNone(edge)
        self.assertIsNotNone(node)
        self.assertEqual(re.search(edge.group(1), "g0-L_n0_n1_0").groups(), ("n0", "n1"))
        self.assertEqual(re.search(edge.group(1), "L_n0_n1_0").groups(), ("n0", "n1"))
        self.assertEqual(re.search(node.group(1), "g0-flowchart-n0-0").group(1), "n0")
        self.assertEqual(re.search(node.group(1), "flowchart-n0-0").group(1), "n0")
        self.assertIn('class="box added"', html)
        self.assertIn("untouched neighbor ×N", html)
        self.assertNotIn("Green: new module", html)


DIFF = """diff --git a/a.py b/a.py
index 1111111..2222222 100644
--- a/a.py
+++ b/a.py
@@ -5,3 +5,3 @@
 keep
-old
+new
 keep
"""

SOURCE = "outside\nthe\nhunk\nwindow\nkeep\nnew\nkeep\n"


class FullFileRenderTest(unittest.TestCase):
    def parts(self, html):
        hunks = re.search(r'<pre class="diff hunks">(.*?)</pre>', html, re.S).group(1)
        full = re.search(r'<pre class="diff full">(.*?)</pre>', html, re.S)
        return hunks, None if full is None else full.group(1)

    def test_the_header_holds_the_lines_the_hunk_left_out(self):
        html = render.Anchors().diff_html(DIFF, {"a.py": (1, 1)}, {"a.py": SOURCE})
        hunks, full = self.parts(html)
        self.assertIn('<button type="button" class="fname mono" aria-expanded="false">', html)
        self.assertIn("full file", html)
        self.assertIn("changes", html)
        self.assertNotIn("outside", hunks)
        self.assertIn("outside", full)
        self.assertIn('<span class="l add" id="f0-n6" data-n="6">', full)
        self.assertIn("+new</span>", full)
        # Edge links stay on the hunk line, which is the view shown first.
        self.assertRegex(hunks, r'id="f0-\d+" data-n="6"')

    def test_without_the_file_text_the_header_does_not_expand(self):
        html = render.Anchors().diff_html(DIFF, {"a.py": (1, 1)})
        self.assertIn('<div class="fname mono">', html)
        self.assertNotIn("<button", html)
        self.assertNotIn('class="diff full"', html)

    def test_a_removed_file_expands_to_the_base_revision(self):
        diff = DIFF.replace("a.py", "gone.py").replace("+new", "+")
        html = render.Anchors().diff_html(diff, {"gone.py": (0, 1)}, {"gone.py": "was here\n"}, {"gone.py"})
        _, full = self.parts(html)
        self.assertIn('class="l del"', full)
        self.assertIn("was here", full)
        self.assertIn('data-o="1"', full)

    def test_full_file_markup_is_escaped_and_highlighted(self):
        html = render.Anchors().diff_html(DIFF, {"a.py": (1, 1)}, {"a.py": "import os\nY = '<x>'\n"})
        _, full = self.parts(html)
        self.assertIn('<span class="kw">import</span>', full)
        self.assertIn('<span class="str">&#x27;&lt;x&gt;&#x27;</span>', full)
        self.assertNotIn("<x>", full)

    def test_an_unchanged_module_expands_to_its_code(self):
        files = {"a.py": ("a",), "b.py": ("b",)}
        base = d.Graph(files=dict(files))
        base.add(d.Edge(("b",), ("a",), "b.py", 1))
        head = d.Graph(files=dict(files))
        head.add(d.Edge(("b",), ("a",), "b.py", 1))
        bd = d.diff(base, head, {"b.py": (1, 0)})
        shown, rest = render.drawn(bd)
        html = render.page(
            bd, "t", "s", [("", render.mermaid(bd, {}, shown, rest), shown)], {}, {},
            {("b",): DIFF.replace("a.py", "b.py")}, shown, rest,
            sources={"a.py": "VALUE = 'keep-me'\n", "b.py": SOURCE},
        )
        panel = re.search(r'<details id="n-\d+"><summary><span class="mono">a</span>.*?</details>', html, re.S).group(0)
        self.assertNotIn("No changes in this module", panel)
        self.assertIn(">show<", panel)
        self.assertIn(">hide<", panel)
        self.assertIn("keep-me", panel)
        self.assertIn('id="f', panel)
        self.assertIn("pre.full", html)
        self.assertIn('el.closest("pre.full")', html)

    def test_the_page_script_toggles_the_header_both_ways(self):
        files = {"a.py": ("a",)}
        base, head = d.Graph(files=dict(files)), d.Graph(files=dict(files))
        head.add(d.Edge(("a",), ("a",), "a.py", 1))
        bd = d.diff(base, head, {"a.py": (1, 1)})
        shown, rest = render.drawn(bd)
        html = render.page(bd, "t", "s", [("", render.mermaid(bd, {}, shown, rest), shown)], {}, {}, {("a",): DIFF}, shown, rest,
                           sources={"a.py": SOURCE})
        self.assertIn("setOpen(file, !file.classList.contains(\"open\"))", html)
        self.assertIn('head.setAttribute("aria-expanded"', html)
        self.assertIn("pre.full .l[data-n=", html)


class PaletteTest(unittest.TestCase):
    def test_override_one_token_in_one_mode(self):
        colors = render.palette({"light": {"add": "rgb(0, 128, 0)"}})
        self.assertEqual(colors["light"]["add"], "rgb(0, 128, 0)")
        self.assertEqual(colors["dark"]["add"], render.PALETTE["dark"]["add"])
        self.assertEqual(render.PALETTE["light"]["add"], "#1f8a4c")

    def test_unknown_mode_or_token_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "unknown token 'green'"):
            render.palette({"light": {"green": "#0f0"}})
        with self.assertRaisesRegex(ValueError, "not a mode"):
            render.palette({"sepia": {"add": "#0f0"}})

    def test_a_value_cannot_escape_the_style_element(self):
        for bad in ("red; } body { display: none", "#fff</style><script>", "url('x')", 7):
            with self.assertRaisesRegex(ValueError, "plain CSS color"):
                render.palette({"dark": {"bg": bad}})


if __name__ == "__main__":
    unittest.main()
