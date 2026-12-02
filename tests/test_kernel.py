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

    def test_mode_magic_keeps_output_history(self):
        n = int(re.match(r"o(\d+)", self.result("11")["text/plain"]).group(1))
        self.result("22")
        self.result("33")
        self.execute_helper(code="%mode standard")
        # neither the line number nor oo, ooo, oooo should change
        self.assertEqual(
            self.result("{oo, ooo, oooo}")["text/plain"].splitlines()[0],
            f"o{n + 3} = {{33, 22, 11}}")

if __name__ == "__main__":
    unittest.main()
