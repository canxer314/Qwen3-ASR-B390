# Portable Windows Python Runtime: recommendation

**Decision.** For a copied-as-a-unit, zero-install Windows 11 x64 application, ship the
**official CPython 3.12.13 embeddable ZIP**, a deliberately staged dependency tree, model
assets, native-DLL directories, and license notices beneath one read-only application root.
Build and test that tree on an equivalent B390 host, then copy the completed tree unchanged.
Do **not** ship a copied virtual environment, do not invoke `pip` in the delivered runtime,
and invoke the application with the runtime-relative `python.exe` rather than a generated
console-script executable.

This is the CPython distribution specifically intended for embedding in another application.
It is a minimal ZIP, includes the interpreter and standard library, and excludes `pip`,
Tcl/Tk, documentation, and the Microsoft C runtime. CPython says that third-party packages
should be installed by the application installer alongside it and that ordinary `pip`
dependency management is unsupported for this distribution. [CPython Windows: embeddable
package][cpy-embed]

## Recommended layout and operating rules

```text
AppRoot/                         # read-only after assembly
  python/                        # CPython 3.12.13 embeddable package
    python.exe
    python312._pth
    Lib/site-packages/           # fully staged, hash-verified wheels
  app/                           # application code and launcher
  models/                        # already-downloaded, immutable model assets
  licenses/                      # CPython + all shipped-component notices
```

* Make `python312._pth` an explicit allow-list: include the standard-library ZIP, the
  application/package directories, and `import site` if `site-packages` and its `.pth`
  processing are needed. A `._pth` beside the executable ignores registry and environment
  paths and does not import `site` unless that line is present; this is the documented way to
  prevent a host Python from taking precedence. [CPython Windows: finding modules][cpy-path]
* Resolve, download, hash-check, install/stage, and smoke-test the exact tree only on a
  disposable **build** host. The delivered B390 host only executes its relative launcher; it
  neither downloads nor writes into `AppRoot`. Keep mutable logs, temporary files, and any
  optional cache outside that root (or disable cache writes).
* Ship the verified Windows artifacts, not source distributions: the official PyTorch XPU
  index contains `torch-2.11.0+xpu-cp312-cp312-win_amd64.whl`; PyAV 18.0.0 supplies
  `av-18.0.0-cp311-abi3-win_amd64.whl` (usable by CPython 3.12 via `abi3`); Transformers
  4.57.6 is `py3-none-any`; and qwen-asr 0.0.6 declares Python `>=3.9` and Apache-2.0.
  Freeze the *complete resolved closure*, including compatible torchvision/torchaudio and
  transitive dependencies, rather than treating these four names as the closure.
  [PyTorch XPU wheel index][torch-index] [PyAV 18 release][av-pypi]
  [Transformers 4.57.6 release][transformers-pypi] [qwen-asr 0.0.6 release][qwen-pypi]
* Put every directory that contains DLL dependencies of `.pyd` extensions on the process DLL
  search path before importing the extension. Prefer the documented
  `os.add_dll_directory()` mechanism over relying on host `PATH`; it changes the DLL search
  path for the process and is needed for dependencies of extension modules on Windows.
  Keep CPython's required Microsoft C runtime app-local or make it an explicit prerequisite:
  CPython says the embeddable ZIP does not supply it. Test imports and a real XPU inference
  with the copied tree on the target driver/B390 combination. [Python `os` DLL loading][os-dll]
  [CPython Windows: embeddable package][cpy-embed] [PyTorch XPU setup][torch-xpu]

## Reproducible, offline assembly

Use a lock/requirements file that pins every resolved distribution and records SHA-256 for
each allowed wheel. On the build host, save those wheels into a wheelhouse, then install/stage
using only that local wheelhouse. Pip documents `--no-index` as ignoring package indexes and
looking only at `--find-links` locations; a local directory is valid for `--find-links`.
Pip's `--require-hashes` mode requires hashes for every requirement/dependency, requires
version pins (or URLs/paths), and is intended to be paired with `--only-binary :all:` when
source builds are prohibited. Retain the lock file, wheelhouse manifest (filename, URL,
SHA-256), and an assembly manifest in the release evidence. [pip install options][pip-install]
[pip secure installs][pip-hashes]

PyTorch's official XPU instructions use `https://download.pytorch.org/whl/xpu` and require
an Intel GPU driver; the supported Windows client-GPU list includes Arc B-Series. Acquire the
exact XPU wheel and all other wheels during the allowed online assembly phase; do not let the
final offline install resolve against an index. [PyTorch XPU setup][torch-xpu]

## Options compared

| Option | Assessment under these constraints |
|---|---|
| **Embeddable CPython + staged packages (recommended)** | CPython's intended application-bundling form; no pip or host path/registry dependency when `._pth` is controlled. Requires deliberate staging, an app-local Microsoft C runtime/prerequisite, DLL-path handling, and a target-host XPU smoke test. |
| **Full private CPython install copied with a venv** | Reject. CPython explicitly says virtual environments are not movable/copyable. Installed scripts point at the environment interpreter with absolute paths, so copying to a different root invalidates them. Recreate a venv at its final path only when installation/mutation is allowed—which it is not here. [CPython `venv`][venv] |
| **Full private CPython directory without a venv** | Less suitable. It can be kept private, but CPython documents the embeddable package—not a copied regular installation—as the application embedding distribution. It adds installer/launcher and path-state surface area without solving native-DLL closure. Use only if a required dependency demonstrably cannot run from the embedded layout, and then ship a fixed assembled directory and prohibit generated script entry points. |
| **Frozen/one-directory application tool** | A reasonable fallback only after it proves the full PyTorch/XPU/PyAV DLL closure on B390. Prefer an *onedir* output, not a self-extracting one-file build: it is easier to audit, preserve notices, make read-only, and copy intact. This is an additional packager layer rather than the CPython-documented embeddable route, so it needs its own first-party license and compatibility review. |
| **NuGet/Store/installer/Conda-style runtime** | Do not use for this requirement: those approaches introduce an install/package-manager contract (and often a writable environment) rather than a fixed portable application directory. CPython describes its NuGet packages as reduced environments intended for CI/build systems, not an end-user portable runtime. [CPython Windows: NuGet][cpy-nuget] |

## License and redistribution release gate

Place an immutable `licenses/` directory in the copied unit and include, at minimum:

1. CPython's supplied `LICENSE.txt`/PSF License and copyright notice. The PSF license permits
   binary redistribution only when the license agreement and PSF copyright notice are retained;
   a modified CPython derivative also needs a summary of changes. Preserve the included
   third-party notices as applicable. [CPython licenses][cpy-license]
2. The license/notice material shipped in **every selected wheel** (including
   `*.dist-info/licenses/`, `LICENSE*`, `NOTICE*`, and bundled native-library notices), plus
   the license for any added app-local Microsoft runtime. Do not discard this metadata when
   staging. Specifically account for qwen-asr's Apache-2.0, Transformers' Apache-2.0, PyAV's
   BSD-3-Clause, PyTorch and their transitive/native components; determine the exact text from
   the archived artifacts selected by the lock, not package-name assumptions.
3. A release inventory tying each artifact filename/version/SHA-256 to its license/notice
   file(s), and the applicable FFmpeg/native-code notices delivered within the PyAV artifact.
   If an artifact carries copyleft or attribution conditions, satisfy those exact artifact
   terms before release.

The application must not claim Python Software Foundation endorsement or use PSF marks as
product endorsement. [CPython licenses][cpy-license]

## Sources (primary/official)

* [CPython 3.12 Windows — embeddable package][cpy-embed]
* [CPython 3.12 Windows — module/path discovery][cpy-path]
* [CPython 3.12 `venv`][venv]
* [CPython 3.12 `os.add_dll_directory`][os-dll]
* [CPython license and included component notices][cpy-license]
* [pip install reference][pip-install] and [pip secure installs][pip-hashes]
* [PyTorch 2.11 XPU installation][torch-xpu] and [official XPU wheel index][torch-index]
* [qwen-asr 0.0.6][qwen-pypi], [Transformers 4.57.6][transformers-pypi], and
  [PyAV 18.0.0][av-pypi] release records

[cpy-embed]: https://docs.python.org/3.12/using/windows.html#the-embeddable-package
[cpy-path]: https://docs.python.org/3.12/using/windows.html#finding-modules
[venv]: https://docs.python.org/3.12/library/venv.html#how-venvs-work
[os-dll]: https://docs.python.org/3.12/library/os.html#os.add_dll_directory
[cpy-license]: https://docs.python.org/3/license.html
[pip-install]: https://pip.pypa.io/en/stable/cli/pip_install/#options
[pip-hashes]: https://pip.pypa.io/en/stable/topics/secure-installs/#hash-checking-mode
[torch-xpu]: https://docs.pytorch.org/docs/2.11/notes/get_start_xpu.html
[torch-index]: https://download.pytorch.org/whl/xpu/torch/
[qwen-pypi]: https://pypi.org/project/qwen-asr/0.0.6/
[transformers-pypi]: https://pypi.org/project/transformers/4.57.6/
[av-pypi]: https://pypi.org/project/av/18.0.0/
[cpy-nuget]: https://docs.python.org/3.12/using/windows.html#the-nuget-org-packages
