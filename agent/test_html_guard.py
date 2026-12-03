"""P2：Agent 正文 HTML 流式护栏回归。"""
import unittest

import html_guard


def drain(chunks):
    return "".join(html_guard.strip_html_stream(chunks))


class HtmlGuardTests(unittest.TestCase):
    def test_strip_complete_tags(self):
        self.assertEqual(html_guard.strip_html_tags("<small>免责</small>正文"), "免责正文")
        self.assertEqual(html_guard.strip_html_tags("<script>x</script>"), "x")

    def test_stream_single_chunk(self):
        self.assertEqual(drain(["<small>免责</small>正文"]), "免责正文")

    def test_stream_split_tag(self):
        self.assertEqual(drain(["<sma", "ll>免责</small>正文"]), "免责正文")

    def test_stream_script_split(self):
        self.assertEqual(drain(["<scr", "ipt>alert(1)</script>正文"]), "alert(1)正文")

    def test_attributes_stripped(self):
        self.assertEqual(drain(['<small class="x">免责</small>']), "免责")

    def test_keeps_comparisons(self):
        self.assertEqual(drain(["a < b"]), "a < b")
        self.assertEqual(drain(["a <b"]), "a <b")

    def test_empty_input(self):
        self.assertEqual(drain([]), "")
        self.assertEqual(html_guard.strip_html_tags(""), "")


if __name__ == "__main__":
    unittest.main()
