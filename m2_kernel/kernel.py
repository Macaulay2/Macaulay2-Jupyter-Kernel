import base64
import mimetypes
import os
import re
import sys
import configparser
import subprocess
from traitlets import CaselessStrEnum, Unicode
from metakernel.process_metakernel import ProcessMetaKernel
from metakernel.replwrap import REPLWrapper
from .symbols import completion_symbols
from .mode_magic import ModeMagic
from .help_magic import M2HelpMagic
from ._version import __version__

class M2Display:
    "Rich display object carrying independent HTML and native-text representations."
    def __init__(self, html, text):
        self._html = html
        self._text = text
    def _repr_html_(self):
        return self._html
    def __repr__(self):
        return self._text

class M2Text:
    "Plain text display for standard mode output."
    def __init__(self, text):
        self._text = text
    def __repr__(self):
        return self._text

class M2REPLWrapper(REPLWrapper):
    """REPLWrapper that records incomplete input in incomplete, rather than
    raising an error that metakernel would write to stderr."""
    incomplete = None

    def run_command(self, command, *args, **kwargs):
        self.incomplete = None
        try:
            return super().run_command(command, *args, **kwargs)
        except ValueError as e:
            if not str(e).startswith("Continuation prompt found"):
                raise
            self.incomplete = command
            return ""

class M2Kernel(ProcessMetaKernel):
    implementation = "macaulay2_jupyter_kernel"
    implementation_version = __version__
    # read configuration from m2_kernel_config.py
    app_name = "m2_kernel"

    execpath = Unicode(
        "M2", help="The Macaulay2 executable to run.").tag(config=True)
    mode = CaselessStrEnum(
        list(ModeMagic.modes), default_value="webapp",
        help="The mode to start in.").tag(config=True)

    @property
    def banner(self):
        return (
            f"Jupyter Kernel for Macaulay2 (v{__version__})\n" +
            f"Running Macaulay2 v{self.version}")

    @property
    def language_info(self):
        return {
            "name": "Macaulay2",
            "mimetype": "text/x-macaulay2",
            "file_extension": ".m2",
            "version": self.version
        }

    # ?x and ??x are M2 code, so help is only %help x
    magic_prefixes = dict(magic="%", shell="!")
    help_suffix = None

    kernel_json = {
        "argv": [
            sys.executable,
            "-m", "m2_kernel",
            "-f", "{connection_file}"],
        "display_name": "Macaulay2",
        "language": "Macaulay2",
        "name": "M2",
    }

    @property
    def help_links(self):
        return super().help_links + [
            {
                "text": "Macaulay2 Documentation",
                "url": "https://macaulay2.com/doc/Macaulay2/share/doc/Macaulay2/Macaulay2Doc/html/",
            },
        ]

    def __init__(self, *args, **kwargs):
        ProcessMetaKernel.__init__(self, *args, **kwargs)
        init_file = f"{os.path.dirname(__file__)}/assets/m2-code/JupyterKernel.m2"
        # also report where the packages are installed; see makeWrapper
        self.init_cmd = (
            f'load \"{init_file}\"; '
            r'stdio << "\x1d" | prefixDirectory | currentLayout#"packages" | "\x1d"')

        # deprecated in favor of m2_kernel_config.py
        configpath = os.getenv("M2JK_CONFIG")
        if configpath:
            self.log.warning(
                "M2JK_CONFIG is deprecated; set M2Kernel.execpath and "
                "M2Kernel.mode in m2_kernel_config.py instead")
            config = configparser.ConfigParser()
            config.read(configpath)
            if "magic" in config:
                if "execpath" in config["magic"]:
                    self.execpath = config["magic"]["execpath"]
                if "mode" in config["magic"]:
                    self.mode = config["magic"]["mode"]

        if self.mode != "webapp":
            self.init_cmd += f"; changeJupyterMode {ModeMagic.modes[self.mode]}"

        self.version = subprocess.check_output(
            [self.execpath, "--version"], text=True).strip()
        self.register_magics(ModeMagic)
        self.register_magics(M2HelpMagic)

    def makeWrapper(self):
        wrapper = M2REPLWrapper(
            f"{self.execpath} --no-readline -e '{self.init_cmd}'",
            # see the prompts in JupyterKernel.m2
            r"i+\d+ : \x19",
            None,
            continuation_prompt_regex=r"\.\.\. : \x19")
        # the startup output before the first prompt includes the packages
        # directory, written by init_cmd
        m = re.search(r"\x1d([^\x1d]*)\x1d", wrapper.child.before)
        self.packages_directory = m.group(1) if m else None
        self._vector_graphics_css = None
        return wrapper

    webapp_regex = re.compile(
        r"""
        \x0e([^\x12]*)\x12([^\x11]*)\x11([^\x12]*)\x12 # rich: with prompt
        | \x11([^\x12]*)\x12                           # rich: without prompt
        | \x1f(.*?)\x16                                # native text region
        | \x17([^\x17]*)\x17                           # local file to send
        """,
        re.DOTALL | re.VERBOSE
    )
    texmacs_regex = re.compile(
        r"""
        \x02html:([^\x05]*)\x05   # rich html region
        | \x1f(.*?)\x16           # native text region
        | \x17([^\x17]*)\x17      # local file to send
        """,
        re.DOTALL | re.VERBOSE
    )

    standard_regex = re.compile(
        r"""
        \x11([^\x12]*)\x12\s*\x1f(.*?)\x16   # rich region and its text (viewHelp)
        | \x17([^\x17]*)\x17                 # local file to send
        """,
        re.DOTALL | re.VERBOSE
    )

    # an output's "oN =" or "oN :" line, which needn't be its first line
    # (e.g. superscripts go above it)
    output_prompt = r"o\d+\s+[=:]"
    output_prompt_regex = re.compile(rf"^(?={output_prompt})(o\d+)",
                                     re.MULTILINE)
    # where standard mode's text is split into outputs: at the blank lines
    # before the rows of a line with an output prompt
    standard_split_regex = re.compile(
        rf"(?:^\n)+(?=(?:.+\n)*{output_prompt})", re.MULTILINE)
    # where an output ends in standard mode: its rows are indented under its
    # output prompts, so printed text starts a line with something else
    standard_output_end_regex = re.compile(
        rf"^(?!{output_prompt})\S", re.MULTILINE)
    # an error or warning from M2 (see printMessage in d/stdiop.d), up to the
    # next blank line or message; the pty merges M2's stderr into its stdout
    message_location = r'(?:"[^"\n]+"|\S+):\d+:\d+:\(\d+\):(?:\[\d+\]:)? '
    message_regex = re.compile(
        rf'^{message_location}(?P<kind>error|warning): (?P<message>.*'
        rf'(?:\n(?!{message_location}(?:error|warning): ).+)*)',
        re.MULTILINE)

    @property
    def vector_graphics_css(self):
        "Contents of VectorGraphics.css from the M2 installation, read on first use."
        if self._vector_graphics_css is None:
            self._vector_graphics_css = ""
            if self.packages_directory:
                try:
                    with open(os.path.join(self.packages_directory,
                                           "VectorGraphics",
                                           "VectorGraphics.css")) as f:
                        self._vector_graphics_css = f.read()
                except OSError:
                    pass
        return self._vector_graphics_css

    def _add_vector_graphics_css(self, html):
        """VectorGraphics pictures rely on VectorGraphics.css for their default
        fill and stroke, so embed it in any output that contains one."""
        if 'class="M2Svg' in html and self.vector_graphics_css:
            return f"<style>\n{self.vector_graphics_css}</style>\n{html}"
        return html

    def _send_display_data(self, html, text):
        self.send_response(self.iopub_socket, 'display_data', {
            'data': {'text/html': html, 'text/plain': text},
            'metadata': {},
            'transient': {}
        })

    def _send_file(self, path):
        """Send a local file shown with show URL as its own display_data, with
        the file's contents if the frontend can render its type."""
        data = {'text/plain': path}
        mimetype, _ = mimetypes.guess_type(path)
        try:
            if mimetype == 'image/svg+xml':
                with open(path) as f:
                    data[mimetype] = f.read()
            elif mimetype and (mimetype.startswith('image/')
                               or mimetype == 'application/pdf'):
                with open(path, 'rb') as f:
                    data[mimetype] = base64.b64encode(f.read()).decode()
        except OSError as e:
            self.Error(f"can't show {path}: {e.strerror}")
            return
        self.send_response(self.iopub_socket, 'display_data', {
            'data': data,
            'metadata': {},
            'transient': {}
        })

    def _split_messages(self, text):
        """Split text into M2's errors and warnings and the text between them,
        as (match, text) pairs, where match is None for the text between."""
        pos = 0
        for m in self.message_regex.finditer(text):
            yield None, text[pos:m.start()]
            yield m, m.group(0)
            pos = m.end()
        yield None, text[pos:]

    def _send_message(self, m):
        """Send an error as an error output, which fails the cell, and a
        warning to stderr."""
        if m.group('kind') == 'warning':
            self.Error(m.group(0))
            return
        self._send_error(m.group('message'), m.group(0).split("\n"))

    def _send_error(self, evalue, traceback):
        "Send an error output, which fails the cell."
        content = {
            'ename': 'error',
            'evalue': evalue,
            'traceback': traceback,
        }
        self.send_response(self.iopub_socket, 'error', content)
        # the reply reports the cell's first error, as M2 runs the lines
        # after it
        if self.kernel_resp['status'] != 'error':
            self.kernel_resp = {
                'status': 'error',
                'execution_count': self.execution_count,
                **content,
            }

    def _write_text(self, text):
        "Write text to stdout, but send its errors and warnings."
        for m, part in self._split_messages(text):
            part = part.strip("\n")
            if m:
                self._send_message(m)
            elif part:
                self.Write(part)

    def _emit_output(self, items):
        """Pair tagged regions with their text regions; emit gaps as stream,
        side-effect rich output as display_data, and return the last return-value
        region as M2Display for execute_result."""
        regions = []
        i = 0
        while i < len(items):
            kind = items[i][0]
            if kind == 'gap':
                regions.append({'kind': 'gap', 'text': items[i][1]})
                i += 1
            elif kind == 'file':
                regions.append({'kind': 'file', 'path': items[i][1]})
                i += 1
            elif kind in ('prompted', 'unprompted'):
                content, prompt = items[i][1], items[i][2] if len(items[i]) > 2 else None
                html = f"<p>{content}</p>\n"
                text = ''
                if i + 1 < len(items) and items[i + 1][0] == 'text':
                    text = items[i + 1][1]
                    i += 2
                else:
                    i += 1
                # Extract prompt from text when not available from tag (e.g. texmacs).
                if prompt is None and text:
                    pm = self.output_prompt_regex.search(text)
                    if pm:
                        prompt = pm.group(1)
                # without one, it was printed (e.g. by show), not a value
                if prompt is None:
                    kind = 'unprompted'
                regions.append({'kind': kind, 'html': html, 'text': text, 'prompt': prompt})
            else:  # orphaned text
                i += 1

        # Merge consecutive prompted regions with the same prompt number so that
        # Print and AfterPrint for the same value form a single display unit
        merged = []
        for r in regions:
            if (r['kind'] == 'prompted' and merged
                    and merged[-1]['kind'] == 'prompted'
                    and r['prompt'] is not None
                    and merged[-1]['prompt'] == r['prompt']):
                merged[-1]['html'] += r['html']
                merged[-1]['text'] += ('\n\n' + r['text'] if merged[-1]['text'] else r['text'])
            else:
                merged.append(r)
        regions = merged

        last_prompted_i = next(
            (i for i in range(len(regions) - 1, -1, -1)
             if regions[i]['kind'] == 'prompted'),
            None)

        for r in regions:
            if r['kind'] in ('prompted', 'unprompted'):
                r['html'] = self._add_vector_graphics_css(r['html'])

        result = None
        for i, r in enumerate(regions):
            if r['kind'] == 'gap':
                self._write_text(r['text'])
            elif r['kind'] == 'file':
                self._send_file(r['path'])
            elif r['kind'] == 'unprompted':
                self._send_display_data(r['html'], r['text'] + "\n\n")
            elif r['kind'] == 'prompted':
                if i == last_prompted_i:
                    result = M2Display(r['html'], r['text'])
                else:
                    self._send_display_data(r['html'], r['text'] + "\n\n")
        return result

    def _run(self, code):
        "Run code in M2 and return its output, without sending it."
        output = super().do_execute_direct(code, True)
        if self.wrapper.incomplete is not None:
            self._send_error(
                "input was incomplete",
                ["input was incomplete:"] + self.wrapper.incomplete.split("\n"))
        # when the command fails (e.g. M2 exits), metakernel's reply has the
        # repr of a traceback object, not a list of lines
        if isinstance(self.kernel_resp.get('traceback'), str):
            self.kernel_resp['traceback'] = (
                self.kernel_resp['evalue'].split("\n"))
        # M2 runs in a pty, which turns each "\n" into "\r\n"
        return repr(output).replace("\r\n", "\n") if output else ""

    def do_execute_direct(self, code, silent=False):
        # run the code silently so we can modify the output
        output = self._run(code)

        if self.mode == "webapp":
            items = []
            pos = 0
            for m in self.webapp_regex.finditer(output):
                gap = output[pos:m.start()].strip()
                if gap:
                    items.append(('gap', gap))
                if m.group(5) is not None:
                    items.append(('text', m.group(5)))
                elif m.group(6) is not None:
                    items.append(('file', m.group(6)))
                elif m.group(1) is not None:
                    items.append(('prompted', re.sub(r"[\x0e\x11\x12]", "", m.group(0)), m.group(1)))
                else:
                    items.append(('unprompted', re.sub(r"[\x0e\x11\x12]", "", m.group(0))))
                pos = m.end()
            gap = output[pos:].strip()
            if gap:
                items.append(('gap', gap))
            return self._emit_output(items)

        elif self.mode == "texmacs":
            items = []
            pos = 0
            for m in self.texmacs_regex.finditer(output):
                gap = output[pos:m.start()].strip()
                if gap:
                    items.append(('gap', gap))
                if m.group(2) is not None:
                    items.append(('text', m.group(2)))
                elif m.group(3) is not None:
                    items.append(('file', m.group(3)))
                else:
                    items.append(('prompted', re.sub(r"\x02html:|\x05", "", m.group(0))))
                pos = m.end()
            gap = output[pos:].strip()
            if gap:
                items.append(('gap', gap))
            return self._emit_output(items)

        else:  # standard mode
            items = []
            def add_block(block, prompt):
                # keep the first row's leading spaces, which align it with
                # the rows below
                block = re.sub(r"\A\s*\n", "", block).rstrip()
                if block:
                    items.append(('prompted' if prompt else 'gap', block,
                                  prompt))
            def add_outputs(text):
                for block in self.standard_split_regex.split(text):
                    m = self.output_prompt_regex.search(block)
                    if m:
                        # the text after the output was printed after it
                        end = self.standard_output_end_regex.search(
                            block, m.end())
                        pos = end.start() if end else len(block)
                        add_block(block[:pos], m.group(1))
                        add_block(block[pos:], None)
                    else:
                        add_block(block, None)
            def add_text(text):
                # errors and warnings are taken out first, so that they aren't
                # added to the output before them
                for m, part in self._split_messages(text):
                    if m:
                        items.append(('message', m, None))
                    else:
                        add_outputs(part)
            # tagged regions are taken out first, since their text may
            # contain lines that look like output prompts (e.g. examples)
            pos = 0
            for m in self.standard_regex.finditer(output):
                add_text(output[pos:m.start()])
                if m.group(3) is not None:
                    items.append(('file', m.group(3), None))
                else:
                    items.append(('rich', (m.group(1), m.group(2)), None))
                pos = m.end()
            add_text(output[pos:])
            # Merge consecutive prompted items with the same prompt number
            merged = []
            for kind, content, prompt in items:
                if (kind == 'prompted' and merged
                        and merged[-1][0] == 'prompted'
                        and merged[-1][2] == prompt):
                    merged[-1][1] += '\n\n' + content
                else:
                    merged.append([kind, content, prompt])
            last_prompted_i = next(
                (i for i in range(len(merged) - 1, -1, -1)
                 if merged[i][0] == 'prompted'),
                None)
            result = None
            for i, (kind, content, prompt) in enumerate(merged):
                if kind == 'gap':
                    self.Write(content)
                elif kind == 'message':
                    self._send_message(content)
                elif kind == 'file':
                    self._send_file(content)
                elif kind == 'rich':
                    html, text = content
                    self._send_display_data(f"<p>{html}</p>\n", text + "\n\n")
                elif kind == 'prompted':
                    if i == last_prompted_i:
                        result = M2Text(content)
                    else:
                        self.send_response(self.iopub_socket, 'display_data', {
                            'data': {'text/plain': content + '\n\n'},
                            'metadata': {},
                            'transient': {}
                        })
            return result

    # see jupyterHelp in JupyterKernel.m2
    help_regex = re.compile(r"\x1d([^\x1d]*)\x1d\x1f(.*?)\x16", re.DOTALL)

    def get_usage(self):
        "Shown by %help on its own."
        return (
            "%help NAME shows the type, value, and documentation of NAME, as\n"
            "does Shift-Tab in a notebook. %help %MAGIC shows the\n"
            "documentation of a magic, and %lsmagic lists them.")

    def get_kernel_help_on(self, info, level=0, none_on_fail=False):
        """Help on a name for %help and the inspector: its help page, as HTML
        and text, in every mode."""
        name = info["help_obj"]
        if name:
            escaped = name.replace("\\", "\\\\").replace('"', '\\"')
            m = self.help_regex.search(self._run(f'jupyterHelp "{escaped}"'))
            if m:
                # a net's rows are padded to its width
                text = re.sub(r" +$", "", m.group(2), flags=re.MULTILINE)
                return {"text/html": m.group(1), "text/plain": text}
        return super().get_kernel_help_on(info, level, none_on_fail)

    def get_completions(self, info):
        return [s for s in completion_symbols if s.startswith(info["obj"])]
