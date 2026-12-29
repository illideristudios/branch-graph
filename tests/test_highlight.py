"""Diff lines are escaped, and Python, PHP, Swift and Rust get token spans."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))

from branch_graph.highlight import highlight  # noqa: E402


class HighlightTest(unittest.TestCase):
    def test_python_marks_keywords_strings_comments_and_numbers(self):
        html = highlight("shop/checkout.py", "from shop.cart import total  # 2")
        self.assertIn('<span class="kw">from</span>', html)
        self.assertIn('<span class="kw">import</span>', html)
        self.assertIn('<span class="com"># 2</span>', html)
        self.assertIn('<span class="num">2</span>', highlight("a.py", "n = 2"))
        self.assertIn('<span class="str">&#x27;&lt;x&gt;&#x27;</span>', highlight("a.py", "Y = '<x>'"))

    def test_php_marks_keywords_and_variables(self):
        html = highlight("Shop/Checkout.php", "return Cart::total($lines);")
        self.assertIn('<span class="kw">return</span>', html)
        self.assertIn('<span class="var">$lines</span>', html)
        self.assertIn('<span class="fn">total</span>', html)

    def test_swift_and_rust_mark_declarations(self):
        self.assertIn('<span class="kw">func</span>', highlight("App.swift", "public func launch()"))
        rust = highlight("src/lib.rs", 'pub fn draw(source: &str) -> String {')
        self.assertIn('<span class="kw">fn</span>', rust)
        self.assertIn('<span class="ty">String</span>', rust)
        self.assertIn('<span class="str">r#&quot;hi&quot;#</span>', highlight("a.rs", 'let s = r#"hi"#;'))

    def test_markup_in_source_cannot_escape_the_span(self):
        html = highlight("a.py", "<img src=x onerror=alert(1)>")
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img", html)
        self.assertEqual(highlight("README.md", "<script>x</script>"), "&lt;script&gt;x&lt;/script&gt;")

    def test_a_rust_lifetime_does_not_swallow_the_rest_of_the_line(self):
        html = highlight("a.rs", "fn f<'a>(x: &'a str) { let c = 'x'; }")
        self.assertIn("&#x27;a", html)
        self.assertIn('<span class="str">&#x27;x&#x27;</span>', html)
        self.assertIn('<span class="kw">let</span>', html)


if __name__ == "__main__":
    unittest.main()
