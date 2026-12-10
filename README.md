# M2JK — Jupyter kernel for Macaulay2

[![](https://img.shields.io/pypi/v/macaulay2-jupyter-kernel.svg?style=flat-square)](https://pypi.org/project/macaulay2-jupyter-kernel/)
[![](https://img.shields.io/github/commits-since/Macaulay2/Macaulay2-Jupyter-Kernel/latest.svg?style=flat-square)](#)

> Beta Testing!

You can now use [Jupyter](http://www.jupyter.org) (Notebook or Lab) as a front-end for [Macaulay2](https://macaulay2.com).

See the [demo][demo] for sample use and an outline of the kernel-specific features.
For bugs or requests, open an issue.
For recent changes, see the [changelog](CHANGELOG.md).

![](/demo/screenshot1.png)

## Requirements

You need a recent version of Python and `pip`.
Python 3 is recommended for build installs and necessary for source installs.
You can install Jupyter directly from PyPI by
```bash
pip3 install --upgrade pip
pip3 install jupyter
```

Macaulay2 needs to be installed and on your path.
If you are using Emacs as your front-end, it already is, but you can test it by `which M2`.
Otherwise, you can achieve that by running `setup()` from within an M2 session.
Alternatively, you can [configure](#configuration) M2JK to use a specific binary.

## Installation

You can install the latest release version directly from PyPI by

```bash
$ pip3 install macaulay2-jupyter-kernel
$ python3 -m m2_kernel install
```

You can install the latest development version from source by

```bash
$ pip3 install git+https://github.com/Macaulay2/Macaulay2-Jupyter-Kernel
$ python3 -m m2_kernel install
```

## Docker

A docker image packing the latest versions of the kernel and Macaulay2 is
available as `ghcr.io/macaulay2/m2jk`.  To run locally, you need to map port
`8888` in the container to a port on your machine, e.g., `10000`.

```bash
$ docker run -p 10000:8888 ghcr.io/macaulay2/m2jk &
```

Then visit `http://localhost:10000/?token=...`, using the token from the URL
printed by Jupyter.

## Running the notebook

Once the installation is complete, you need to start (or restart) Jupyter by

```bash
$ jupyter notebook &
```

This shoud fire up a browser for you. If not, copy the output URL into one.
Then select File ⇨ New Notebook ⇨ M2 from the main menu.

## Magics

Besides Macaulay2 code, cells can contain magics, which start with `%`.

- `%help NAME` shows the documentation of `NAME`.
  So do Shift-Tab after a name and, in JupyterLab, Help ⇨ Show Contextual Help.
  Unlike in many other Jupyter kernels, where `?NAME` and `NAME?` also show
  help, here both are run as Macaulay2 code.
- `%mode MODE` switches the output between `webapp` (HTML with MathJax, the
  default), `texmacs` (HTML with MathML), and `standard` (plain text, as in a
  terminal).
- `%lsmagic` lists the other magics, which come from
  [metakernel](https://github.com/Calysto/metakernel), and `%help %MAGIC` shows
  the documentation of one.

## Configuration

Two settings can be changed:

- `M2Kernel.execpath` is the Macaulay2 executable to run (default `M2`).
- `M2Kernel.mode` is the mode to start in: `webapp` (the default), `texmacs`,
  or `standard`, as with `%mode`.

Set them in a file named `m2_kernel_config.py` in your Jupyter config
directory (run `jupyter --config-dir` to find it) or in the notebook's
directory:

```python
c.M2Kernel.execpath = "/opt/macaulay2/bin/M2"
c.M2Kernel.mode = "standard"
```

You can also give them as command-line options, e.g.,
`--M2Kernel.mode=standard`, by adding them to `argv` in the kernel's
`kernel.json` (run `jupyter kernelspec list` to find it).

The `M2JK_CONFIG` environment variable, naming an INI file whose `[magic]`
section sets `execpath` and `mode`, is deprecated and will be removed in a
future release.

<!-- Note that while the notebooks from the [Examples](#Examples) section are
statically rendered locally and reside on Github,
they are displayed thru [nbviewer](https://nbviewer.jupyter.org)
since Github seems to only support plain text output.
This isn't a problem when using the default display mode.
On the other hand, client-side syntax highlighting, such as in the screenshots,
is missing entirely. -->

## License

This software is not part of Macaulay2 and is released under the MIT License.

[demo]: https://nbviewer.jupyter.org/github/Macaulay2/Macaulay2-Jupyter-Kernel/blob/master/demo/demo.ipynb
[features]: https://nbviewer.jupyter.org/github/Macaulay2/Macaulay2-Jupyter-Kernel/blob/master/demo/features.ipynb
[m2book]: https://nbviewer.jupyter.org/github/Macaulay2/Macaulay2-Jupyter-Kernel/blob/master/demo/m2book.ipynb
