import os
import shutil
from pathlib import Path

from jupyter_lsp.specs.utils import ShellSpec


class M2LanguageServer(ShellSpec):
    cmd = key = "M2-language-server"
    languages = ["macaulay2"]
    spec = dict(
        display_name=key,
        mime_types=["text/x-macaulay2"],
        urls=dict(
            home="https://github.com/Macaulay2/M2",
            issues="https://github.com/Macaulay2/M2/issues",
        ),
        troubleshoot=(
            "M2-language-server comes with Macaulay2 1.26.06 or later. "
            "Make sure it is on the PATH of the Jupyter server."
        ),
        requires_documents_on_disk=False,
    )


class M2Ls(ShellSpec):
    cmd = key = "m2-ls"
    languages = ["macaulay2"]
    spec = dict(
        display_name=key,
        mime_types=["text/x-macaulay2"],
        urls=dict(
            home="https://github.com/AlexanderGolys/m2-ls",
            issues="https://github.com/AlexanderGolys/m2-ls/issues",
        ),
        install=dict(cargo="cargo install m2-ls"),
        troubleshoot=(
            "Install m2-ls with `cargo install m2-ls`. It is looked for on "
            "the PATH of the Jupyter server and in Cargo's bin directory "
            "($CARGO_HOME/bin, by default ~/.cargo/bin)."
        ),
        requires_documents_on_disk=False,
    )

    def solve(self):
        # cargo install puts it in ~/.cargo/bin, often not on the PATH
        cargo_bin = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
        return super().solve() or shutil.which(self.cmd, path=cargo_bin / "bin")


m2_language_server = M2LanguageServer()
m2_ls = M2Ls()
