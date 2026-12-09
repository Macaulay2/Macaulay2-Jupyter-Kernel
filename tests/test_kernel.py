import re
import unittest
import jupyter_kernel_test as jkt


class M2KernelTests(jkt.KernelTests):
    kernel_name = "m2"
    language_name = "Macaulay2"
    file_extension = ".m2"
    code_hello_world = 'print "hello, world"'

    # Two statements in one cell: first result → display_data, second → execute_result
    code_display_data = [{"code": "1\n2", "mime": "text/plain"}]

    code_execute_result = [{"code": "1 + 1"}]

    completion_samples = [{"text": "ring"}]

    complete_code_samples = ["1 + 1\n"]
    incomplete_code_samples = ["1 + 1"]

    def setUp(self):
        self.flush_channels()
        self.execute_helper(code="%mode standard")

    def result(self, code):
        _, output_msgs = self.execute_helper(code=code, timeout=60)
        results = [msg for msg in output_msgs
                   if msg["msg_type"] == "execute_result"]
        self.assertEqual(len(results), 1)
        return results[0]["content"]["data"]

    def webapp_html_result(self, code):
        self.execute_helper(code="%mode webapp")
        return self.result(code)["text/html"]

    def test_vector_graphics_css(self):
        html = self.webapp_html_result(
            'needsPackage "VectorGraphics"; Circle{[0,0],1}')
        self.assertIn('<svg class="M2Svg"', html)
        self.assertIn("<style>", html)
        self.assertIn("svg.M2Svg {", html)

    def test_no_css_without_vector_graphics(self):
        self.assertNotIn("<style>", self.webapp_html_result("1 + 1"))

    def test_mode_magic_keeps_output_history(self):
        n = int(re.match(r"o(\d+)", self.result("11")["text/plain"]).group(1))
        self.result("22")
        self.result("33")
        self.execute_helper(code="%mode standard")
        # neither the line number nor oo, ooo, oooo should change
        self.assertEqual(
            self.result("{oo, ooo, oooo}")["text/plain"].splitlines()[0],
            f"o{n + 3} = {{33, 22, 11}}")

    def test_no_carriage_returns(self):
        # two values, so both display_data and execute_result are checked
        code = "R = QQ[x_0..x_3];\nmatrix {{x_0, x_1}, {x_2, x_3}}\nmatrix {{x_0, x_1}, {x_2, x_3}}"
        for mode in ["standard", "webapp", "texmacs"]:
            with self.subTest(mode=mode):
                self.execute_helper(code=f"%mode {mode}")
                _, output_msgs = self.execute_helper(code=code, timeout=60)
                texts = [msg["content"]["data"]["text/plain"]
                         for msg in output_msgs
                         if msg["msg_type"] in ("display_data", "execute_result")]
                self.assertEqual(len(texts), 2)
                for text in texts:
                    self.assertIn("\n", text)
                    self.assertNotIn("\r", text)

if __name__ == "__main__":
    unittest.main()
