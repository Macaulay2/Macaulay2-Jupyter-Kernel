import base64
import os
import re
import shutil
import tempfile
import unittest
import jupyter_kernel_test as jkt
from jupyter_client.manager import start_new_kernel


class M2KernelTests(jkt.KernelTests):
    kernel_name = "m2"
    language_name = "Macaulay2"
    file_extension = ".m2"
    code_hello_world = 'print "hello, world"'

    # Two statements in one cell: first result → display_data, second → execute_result
    code_display_data = [{"code": "1\n2", "mime": "text/plain"}]

    code_execute_result = [{"code": "1 + 1"}]

    # a warning that local x shields the one before it
    code_stderr = "() -> (x := 1; x := 2)"

    code_generate_error = "1/0"

    completion_samples = [{"text": "ring"}]

    code_page_something = "%help ideal"

    code_inspect_sample = "ideal"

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

    def help_titles(self, text):
        "The titles of the entries in the text of help on a name."
        return re.findall(r"(?m)^\S.*$", text)

    def test_vector_graphics_css(self):
        html = self.webapp_html_result(
            'needsPackage "VectorGraphics"; Circle{[0,0],1}')
        self.assertIn('<svg class="M2Svg"', html)
        self.assertIn("<style>", html)
        self.assertIn("svg.M2Svg {", html)

    def test_show_vector_graphics(self):
        # printed inline with the CSS rather than written to an SVG file
        self.execute_helper(code="%mode webapp")
        _, output_msgs = self.execute_helper(
            code='needsPackage "VectorGraphics"; show Circle{[0,0],1}',
            timeout=60)
        data = [msg["content"]["data"] for msg in output_msgs
                if msg["msg_type"] == "display_data"]
        self.assertEqual(len(data), 1)
        self.assertIn('<svg class="M2Svg"', data[0]["text/html"])
        self.assertIn("<style>", data[0]["text/html"])
        self.assertNotIn("image/svg+xml", data[0])

    def test_view_help(self):
        # rendered as HTML in every mode, even though help isn't in standard
        for mode in ["standard", "webapp", "texmacs"]:
            # matrix(List) has examples, whose output looks like a prompt
            for code, title in [('viewHelp "matrix(List)"', "create a matrix"),
                                ("viewHelp", "Welcome to Macaulay2")]:
                with self.subTest(mode=mode, code=code):
                    self.execute_helper(code=f"%mode {mode}")
                    _, output_msgs = self.execute_helper(code=code, timeout=60)
                    data = [msg["content"]["data"] for msg in output_msgs
                            if msg["msg_type"] in ("display_data",
                                                   "execute_result")]
                    self.assertEqual(len(data), 1)
                    self.assertIn(title, data[0]["text/html"])
                    self.assertIn(title, data[0]["text/plain"])
        self.execute_helper(code="%mode standard")
        self.assertNotIn("text/html", self.result('help "ideal"'))

    def test_output_like_prompt(self):
        # output that pauses after something that looks like a prompt (e.g.
        # an example in help) doesn't end the cell early
        _, output_msgs = self.execute_helper(
            code='<< "i1 : " << flush; sleep 1; << "done" << endl; 1 + 1',
            timeout=60)
        text = "".join(msg["content"]["text"] for msg in output_msgs
                       if msg["msg_type"] == "stream")
        self.assertIn("i1 : done", text)
        results = [msg["content"]["data"]["text/plain"] for msg in output_msgs
                   if msg["msg_type"] == "execute_result"]
        self.assertEqual(len(results), 1)
        self.assertRegex(results[0], r"^o\d+ = 2")

    def test_multiline_statements(self):
        # statements continued on the next line get M2's continuation
        # prompt, which mustn't end the cell or show up in its output
        for mode in ["standard", "webapp", "texmacs"]:
            with self.subTest(mode=mode):
                self.execute_helper(code=f"%mode {mode}")
                _, output_msgs = self.execute_helper(
                    code="f = x -> (\n    x + 1)\n(f 1,\n f 2)", timeout=60)
                self.assertEqual([msg["msg_type"] for msg in output_msgs],
                                 ["display_data", "execute_result"])
                texts = [msg["content"]["data"]["text/plain"]
                         for msg in output_msgs]
                self.assertRegex(texts[0], r"^o\d+ = f\n")
                self.assertRegex(texts[1], r"^o\d+ = \(2, 3\)\n")
                for text in texts:
                    self.assertNotIn("... :", text)
                    self.assertNotIn("\x19", text)

    def test_no_css_without_vector_graphics(self):
        self.assertNotIn("<style>", self.webapp_html_result("1 + 1"))

    def test_magics_keep_output_history(self):
        # %mode and help run code in M2, but neither the line number nor oo,
        # ooo, oooo should change
        for code in ["%mode standard", "%help ideal"]:
            with self.subTest(code=code):
                n = int(re.match(r"o(\d+)",
                                 self.result("11")["text/plain"]).group(1))
                self.result("22")
                self.result("33")
                self.execute_helper(code=code)
                self.assertEqual(
                    self.result("{oo, ooo, oooo}")["text/plain"].splitlines()[0],
                    f"o{n + 3} = {{33, 22, 11}}")

    def test_help(self):
        # facts about the value, ending with the help page, as HTML with
        # links to the website and as text
        for code in ["%help ideal", "%%help ideal"]:
            with self.subTest(code=code):
                reply, output_msgs = self.execute_helper(code=code, timeout=60)
                self.assertEqual(output_msgs, [])
                data = reply["content"]["payload"][0]["data"]
                self.assertTrue(data["text/html"].lstrip().startswith(
                    "<dl>\n  <dt>Type</dt>"))
                self.assertIn("<h1>ideal -- make an ideal</h1>",
                              data["text/html"])
                self.assertIn('href="https://www.macaulay2.com/doc/Macaulay2/',
                              data["text/html"])
                self.assertEqual(self.help_titles(data["text/plain"]),
                                 ["Type", "Value", "Location", "Documentation"])
                self.assertIn("\nDocumentation\n    ideal -- make an ideal\n",
                              data["text/plain"])
                self.assertNotRegex(data["text/plain"], r"(?m) $")
        # and in the inspector
        msg_id = self.kc.inspect("ideal")
        reply = self.get_non_kernel_info_reply(timeout=60)
        self.assertEqual(reply["parent_header"]["msg_id"], msg_id)
        self.assertIn("<h1>ideal -- make an ideal</h1>",
                      reply["content"]["data"]["text/html"])
        self.flush_channels()
        # names without documentation, and ones that need escaping
        for name in ["fooBarBaz", '"', "\\"]:
            with self.subTest(name=name):
                reply, _ = self.execute_helper(code=f"%help {name}")
                self.assertEqual(
                    reply["content"]["payload"][0]["data"],
                    {"text/plain": f"Sorry, no help is available on '{name}'."})
                self.kc.inspect(name)
                reply = self.get_non_kernel_info_reply(timeout=60)
                self.assertFalse(reply["content"]["found"])
                self.flush_channels()
        # and on its own, how to use it
        reply, _ = self.execute_helper(code="%help")
        self.assertIn("%help NAME",
                      reply["content"]["payload"][0]["data"]["text/plain"])

    def test_help_on_values(self):
        # the type and value of the user's own names, without documentation,
        # the same in %help and the inspector
        self.execute_helper(
            code='R = QQ[x,y]; L = {1, 2, 3}; f = z -> z + 1; w', timeout=60)
        for name, titles in [("R", ["Type", "Value"]),
                             ("L", ["Type", "Value", "Length"]),
                             ("f", ["Type", "Value", "Location"]),
                             ("w", ["Type", "Value", "Location"])]:
            with self.subTest(name=name):
                reply, _ = self.execute_helper(code=f"%help {name}")
                data = reply["content"]["payload"][0]["data"]
                self.assertEqual(self.help_titles(data["text/plain"]), titles)
                self.assertIn("<dt>Type</dt>", data["text/html"])
                self.kc.inspect(name)
                reply = self.get_non_kernel_info_reply(timeout=60)
                self.assertEqual(reply["content"]["data"], data)
                self.flush_channels()
        # documented names that aren't symbols yet still get their help
        reply, _ = self.execute_helper(code="%help Schubert2", timeout=60)
        self.assertTrue(reply["content"]["payload"][0]["data"][
            "text/plain"].startswith("Schubert2 -- "))

    def test_question_marks_are_m2(self):
        # ?x and ??x are M2 code, not help
        self.assertIn("Ways to use ideal", self.result("?ideal")["text/plain"])
        self.assertRegex(self.result("??ideal")["text/plain"],
                         r"\Ao\d+ = ideal\n")
        # and so is x?, though incomplete
        reply, _ = self.execute_helper(code="ideal?")
        self.assertEqual(reply["content"]["status"], "error")
        self.assertIn("input was incomplete", reply["content"]["evalue"])

    def test_incomplete_input(self):
        # an error output, not stderr, and a reply that follows the spec
        # (execute_helper checks it), after which M2 is back at its prompt
        reply, output_msgs = self.execute_helper(code="1 +")
        self.assertEqual(reply["content"]["status"], "error")
        self.assertEqual([msg["msg_type"] for msg in output_msgs], ["error"])
        error = output_msgs[0]["content"]
        self.assertEqual(error["ename"], "error")
        self.assertEqual(error["evalue"], "input was incomplete")
        self.assertEqual(error["traceback"], ["input was incomplete:", "1 +"])
        self.assertEqual(reply["content"], {**reply["content"], **error})
        self.assertRegex(self.result("2")["text/plain"], r"\Ao\d+ = 2\Z")

    def test_mode_magic_arguments(self):
        # an unknown mode is an error and leaves the mode alone
        _, output_msgs = self.execute_helper(code="%mode foo")
        stderr = "".join(msg["content"]["text"] for msg in output_msgs
                         if msg["msg_type"] == "stream"
                         and msg["content"]["name"] == "stderr")
        self.assertIn("expected one of ['standard', 'webapp', 'texmacs']",
                      stderr)
        self.assertNotIn("text/html", self.result("1 + 1"))
        # modes aren't case-sensitive
        self.execute_helper(code="%mode WebApp")
        self.assertIn("text/html", self.result("1 + 1"))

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

    def test_errors(self):
        # the whole error is an error output, rather than stdout or part of
        # the output before it, and the lines after it still run; the
        # warning just before it goes to stderr
        for mode in ["standard", "webapp", "texmacs"]:
            with self.subTest(mode=mode):
                self.execute_helper(code=f"%mode {mode}")
                reply, output_msgs = self.execute_helper(
                    code="1\n1foo\n2", timeout=60)
                self.assertEqual(reply["content"]["status"], "error")
                self.assertEqual(
                    [msg["msg_type"] for msg in output_msgs],
                    ["display_data", "stream", "error", "execute_result"])
                stream = output_msgs[1]["content"]
                self.assertEqual(stream["name"], "stderr")
                self.assertIn("warning: character 'f' immediately following",
                              stream["text"])
                self.assertNotIn("error", stream["text"])
                error = output_msgs[2]["content"]
                self.assertEqual(error["ename"], "error")
                self.assertTrue(error["evalue"].startswith(
                    "no method for adjacent objects"))
                self.assertIn("SPACE", error["evalue"])
                self.assertEqual(reply["content"],
                                 {**reply["content"], **error})
                for msg in output_msgs[0], output_msgs[3]:
                    self.assertNotIn("error",
                                     msg["content"]["data"]["text/plain"])
                # with two errors, each is an error output, and the reply
                # reports the first
                reply, output_msgs = self.execute_helper(
                    code="1/0\nfoo(3)", timeout=60)
                self.assertEqual(reply["content"]["status"], "error")
                self.assertEqual([msg["msg_type"] for msg in output_msgs],
                                 ["error", "error"])
                errors = [msg["content"] for msg in output_msgs]
                self.assertEqual(errors[0]["evalue"], "division by zero")
                self.assertTrue(errors[1]["evalue"].startswith(
                    "no method for adjacent objects"))
                self.assertEqual(reply["content"],
                                 {**reply["content"], **errors[0]})

    def test_printed_text(self):
        # text printed before and after an output is its own stream, in
        # order, without the kernel's markup; print goes through the mode's
        # print method, which is rich only in webapp mode
        for mode, print_type in [("standard", "stream"),
                                 ("webapp", "display_data"),
                                 ("texmacs", "stream")]:
            with self.subTest(mode=mode):
                self.execute_helper(code=f"%mode {mode}")
                _, output_msgs = self.execute_helper(
                    code='<< "before" << endl;\n1\n<< "after" << endl;\n2',
                    timeout=60)
                self.assertEqual(
                    [msg["msg_type"] for msg in output_msgs],
                    ["stream", "display_data", "stream", "execute_result"])
                for msg, text in [(output_msgs[0], "before"),
                                  (output_msgs[2], "after")]:
                    self.assertEqual(msg["content"]["name"], "stdout")
                    self.assertEqual(msg["content"]["text"], text)
                for msg in output_msgs[1], output_msgs[3]:
                    self.assertNotRegex(msg["content"]["data"]["text/plain"],
                                        r"[\x00-\x09\x0b-\x1f]")
                _, output_msgs = self.execute_helper(code='print "hello"',
                                                     timeout=60)
                self.assertEqual([msg["msg_type"] for msg in output_msgs],
                                 [print_type])
                content = output_msgs[0]["content"]
                text = (content["text"] if print_type == "stream"
                        else content["data"]["text/plain"])
                self.assertEqual(text.rstrip("\n"), "hello")

    def test_standard_superscripts(self):
        # the row of exponents above an "oN =" or "oN :" line stays with
        # it, with each exponent just after its S
        for code, prompt in [("S = QQ[x,y,z];\nres coker vars S", "="),
                             ("vars S", ":")]:
            with self.subTest(code=code):
                _, output_msgs = self.execute_helper(code=code, timeout=60)
                self.assertNotIn("stream", [msg["msg_type"]
                                            for msg in output_msgs])
                results = [msg["content"]["data"]["text/plain"]
                           for msg in output_msgs
                           if msg["msg_type"] == "execute_result"]
                self.assertEqual(len(results), 1)
                m = re.search(rf"^(.*)\n(o\d+ {prompt} .*)$", results[0],
                              re.MULTILINE)
                self.assertIsNotNone(m)
                exponents, line = m.groups()
                self.assertEqual(exponents.index("1"), line.index("S") + 1)

    def test_show_file(self):
        # a 1x1 PNG
        png = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
               "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
        svg = '<svg xmlns="http://www.w3.org/2000/svg"/>'
        pdf = b"%PDF-1.0\n%%EOF\n"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = os.path.realpath(tmpdir)
            pngfile, svgfile, pdffile, txtfile = [
                os.path.join(tmpdir, f"foo.{ext}")
                for ext in ["png", "svg", "pdf", "txt"]]
            for path, contents in [(pngfile, base64.b64decode(png)),
                                   (svgfile, svg.encode()),
                                   (pdffile, pdf),
                                   (txtfile, b"foo\n")]:
                with open(path, "wb") as f:
                    f.write(contents)
            # from a read-only directory, so nothing may be written there
            code = (f'dir = currentDirectory(); changeDirectory "/";\n'
                    f'1\nshow URL "file://{pngfile}"\nshow URL "{svgfile}"\n'
                    f'show URL "{pdffile}"\nshow URL "{txtfile}"\n'
                    f'2\nchangeDirectory dir;')
            for mode in ["standard", "webapp", "texmacs"]:
                with self.subTest(mode=mode):
                    self.execute_helper(code=f"%mode {mode}")
                    _, output_msgs = self.execute_helper(code=code, timeout=60)
                    data = [msg["content"]["data"] for msg in output_msgs
                            if msg["msg_type"] in ("display_data",
                                                   "execute_result")]
                    # each file is its own output, in order
                    self.assertEqual(len(data), 6)
                    self.assertRegex(data[0]["text/plain"], r"^o\d+ = 1")
                    self.assertEqual(data[1]["image/png"], png)
                    self.assertEqual(data[1]["text/plain"], pngfile)
                    self.assertEqual(data[2]["image/svg+xml"], svg)
                    self.assertEqual(data[2]["text/plain"], svgfile)
                    self.assertEqual(data[3]["application/pdf"],
                                     base64.b64encode(pdf).decode())
                    self.assertEqual(data[3]["text/plain"], pdffile)
                    # other types get only the path
                    self.assertEqual(data[4], {"text/plain": txtfile})
                    self.assertRegex(data[5]["text/plain"], r"^o\d+ = 2")

    def test_show_unreadable_file(self):
        # the rest of the cell's output survives
        code = '<< "\\x17/nonexistent/foo.png\\x17" << flush;\n1'
        for mode in ["standard", "webapp", "texmacs"]:
            with self.subTest(mode=mode):
                self.execute_helper(code=f"%mode {mode}")
                _, output_msgs = self.execute_helper(code=code, timeout=60)
                errors = [msg["content"]["text"] for msg in output_msgs
                          if msg["msg_type"] == "stream"
                          and msg["content"]["name"] == "stderr"]
                self.assertEqual(len(errors), 1)
                self.assertIn("can't show /nonexistent/foo.png", errors[0])
                self.assertNotIn("display_data",
                                 [msg["msg_type"] for msg in output_msgs])
                self.assertEqual(
                    len([msg for msg in output_msgs
                         if msg["msg_type"] == "execute_result"]), 1)

    def test_show_web_url(self):
        # a script opens the page, with a link in case it doesn't, as HTML
        # in every mode, and the URL is the plain text
        url = "https://www.macaulay2.com"
        for mode in ["standard", "webapp", "texmacs"]:
            with self.subTest(mode=mode):
                self.execute_helper(code=f"%mode {mode}")
                _, output_msgs = self.execute_helper(
                    code=f'show URL "{url}"', timeout=60)
                self.assertEqual([msg["msg_type"] for msg in output_msgs],
                                 ["display_data"])
                data = output_msgs[0]["content"]["data"]
                self.assertIn(f'<script>window.open("{url}")</script>',
                              data["text/html"])
                self.assertIn(f'<a href="{url}">', data["text/html"])
                self.assertEqual(data["text/plain"].strip(), url)


class M2KernelConfigTests(unittest.TestCase):
    "Each test starts its own kernel, configured differently."

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.env = dict(os.environ, JUPYTER_CONFIG_DIR=self.tmpdir.name)
        self.env.pop("M2JK_CONFIG", None)

    def write(self, name, text):
        path = os.path.join(self.tmpdir.name, name)
        with open(path, "w") as f:
            f.write(text)
        return path

    def start(self, **kwargs):
        # config files are read from the working directory too
        km, kc = start_new_kernel(kernel_name="m2", env=self.env,
                                  cwd=self.tmpdir.name, **kwargs)
        self.addCleanup(km.shutdown_kernel)
        self.addCleanup(kc.stop_channels)
        return kc

    def result(self, kc, code="1/2"):
        output_msgs = []
        kc.execute_interactive(code, output_hook=output_msgs.append,
                               timeout=60)
        results = [msg["content"]["data"] for msg in output_msgs
                   if msg["msg_type"] == "execute_result"]
        self.assertEqual(len(results), 1)
        return results[0]

    def assertMode(self, kc, mode):
        data = self.result(kc)
        self.assertRegex(data["text/plain"], r"\bo1 = -")
        if mode == "standard":
            self.assertNotIn("text/html", data)
        elif mode == "texmacs":
            self.assertIn("<math", data["text/html"])
        else:
            self.assertIn("\\frac", data["text/html"])

    def test_default(self):
        self.assertMode(self.start(), "webapp")

    def test_mode_config_file(self):
        for mode in ["standard", "texmacs", "WebApp"]:
            with self.subTest(mode=mode):
                self.write("m2_kernel_config.py",
                           f"c.M2Kernel.mode = {mode!r}\n")
                self.assertMode(self.start(), mode.lower())

    def test_mode_command_line(self):
        self.assertMode(
            self.start(extra_arguments=["--M2Kernel.mode=standard"]),
            "standard")

    def test_bad_mode(self):
        self.write("m2_kernel_config.py", 'c.M2Kernel.mode = "html"\n')
        with self.assertRaises(RuntimeError):
            self.start()

    def test_execpath(self):
        # a wrapper around M2 that gives its own version
        m2 = self.write(
            "M2", "#!/bin/sh\n"
            'if [ "$1" = --version ]; then echo 9.9; '
            f'else exec {shutil.which("M2")} "$@"; fi\n')
        os.chmod(m2, 0o755)
        self.write("m2_kernel_config.py", f"c.M2Kernel.execpath = {m2!r}\n")
        kc = self.start()
        kc.kernel_info()
        reply = kc.get_shell_msg(timeout=10)
        self.assertEqual(reply["content"]["language_info"]["version"], "9.9")
        self.assertMode(kc, "webapp")

    def test_bad_execpath(self):
        self.write("m2_kernel_config.py",
                   'c.M2Kernel.execpath = "/nonexistent/M2"\n')
        with self.assertRaises(RuntimeError):
            self.start()

    def test_m2jk_config(self):
        # deprecated, but still read
        self.env["M2JK_CONFIG"] = self.write(
            "m2jk.ini", "[magic]\nmode = standard\n")
        self.assertMode(self.start(), "standard")

if __name__ == "__main__":
    unittest.main()
