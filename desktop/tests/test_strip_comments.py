# SPDX-License-Identifier: MIT
"""tools/strip_comments: what people install has no comments, and the code is the same.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import strip_comments as S  # noqa: E402


class Python(unittest.TestCase):
    def test_comments_go_code_and_licence_stay(self):
        src = ("#!/usr/bin/env python3\n# SPDX-License-Identifier: MIT\n# Copyright (c) 2026 x\n"
               "# a note\nx = 1  # why\ns = '# not a comment'\n\n    # indented note\n"
               "def f():\n    # inside\n    return x\n")
        out = S.strip_py(src)
        self.assertIn("#!/usr/bin/env python3", out)
        self.assertIn("SPDX-License-Identifier", out)
        self.assertIn("Copyright", out)
        self.assertNotIn("a note", out)
        self.assertNotIn("why", out)
        self.assertNotIn("inside", out)
        self.assertIn("s = '# not a comment'", out)
        self.assertIn("x = 1\n", out)

    def test_docstrings_stay(self):
        src = 'def f():\n    """says what f does"""\n    return 1  # one\n'
        self.assertEqual(S.strip_py(src), 'def f():\n    """says what f does"""\n    return 1\n')


class Js(unittest.TestCase):
    def test_line_and_block_comments(self):
        self.assertEqual(S.strip_js("let a = 1; // one\n/* two */\nlet b = 2;\n"), "let a = 1;\n\nlet b = 2;\n")

    def test_strings_urls_and_regexes_are_code(self):
        src = ('const u = "http://x/y"; // a url\n'
               "const r = /^https?:\\/\\//i.test(u);\n"
               "const c = /[/]/.test(u); // a slash in a class\n"
               "const t = `http://${host}:${port}/v1`; // template\n"
               "const d = a / b / c;\n")
        out = S.strip_js(src)
        self.assertNotIn("a url", out)
        self.assertNotIn("a slash in a class", out)
        self.assertNotIn("// template", out)
        for keep in ('"http://x/y"', "/^https?:\\/\\//i", "/[/]/", "`http://${host}:${port}/v1`", "a / b / c"):
            self.assertIn(keep, out)

    def test_nested_template(self):
        src = "const s = `a ${ x ? `b ${y} // no` : '/* no */' } c`; // yes\n"
        self.assertEqual(S.strip_js(src), "const s = `a ${ x ? `b ${y} // no` : '/* no */' } c`;\n")

    def test_licence_block_stays_and_tokens_dont_join(self):
        self.assertIn("/*! MIT */", S.strip_js("/*! MIT */\nx();\n"))
        self.assertEqual(S.strip_js("a/**/b\n"), "a b\n")

    def test_regex_after_return(self):
        self.assertEqual(S.strip_js("function f(s) { return /a\\/b/.test(s); } // x\n"),
                         "function f(s) { return /a\\/b/.test(s); }\n")


class Css(unittest.TestCase):
    def test_css(self):
        self.assertEqual(S.strip_js('a { /* x */ color: red; background: url("//cdn/x.png"); }\n', css=True),
                         'a { color: red; background: url("//cdn/x.png"); }\n')


if __name__ == "__main__":
    unittest.main()
