# Portable Windows Python runtime — 3.12.13 availability and packaging decision

## Decision: the requested **official prebuilt** runtime does not exist

There is **no official CPython 3.12.13 Windows x64 installer or embeddable ZIP** to package.
The official 3.12.13 release (3 March 2026) says **“No installers”** and provides only source
releases. Therefore a release cannot truthfully claim to use an official prebuilt,
self-contained CPython 3.12.13 runtime, and the usual CPython embeddable-ZIP recommendation
is unavailable at this exact patch version. [CPython 3.12.13 release][cpy-release]

For the stated zero-install, no-admin, immutable-directory and copied-as-a-unit constraints,
choose one of these explicit product decisions:

1. **Keep the exact 3.12.13 requirement:** produce and own a reproducible Windows x64 CPython
   build from the official 3.12.13 source release on a controlled build machine, then assemble
   and test the complete private runtime. This is a vendor-built CPython binary, not an
   official prebuilt CPython package. It needs a documented build provenance, toolchain lock,
   artifact hashes, a license review, and equivalent-B390-host acceptance before it can be
   called reliable.
2. **Keep the official-prebuilt-runtime requirement:** change the Python patch version to one
   for which python.org publishes the required Windows artifact, then use its embeddable
   package plus staged dependencies as described below. Do not silently substitute a different
   patch version.
3. **Use a third-party binary runtime:** only after a separate supplier/trust, security,
   compatibility, and redistribution review. It is not an official CPython artifact and is
   outside the evidence established here.

A copied full CPython installation/venv does **not** solve the 3.12.13 availability gap and is
not the recommended portable format.

## If a private 3.12.13 build is approved: assembly model

Ship a single read-only application directory built on a disposable build host:

```text
AppRoot/                         # immutable at runtime; copied as one unit
  python/                        # vendor-built CPython 3.12.13 x64
  app/                           # relative launcher and application code
  packages/                      # fully staged, hash-verified dependency closure
  models/                        # pre-downloaded model assets
  licenses/                      # CPython and every included artifact notice
  manifest/                      # build provenance, wheel and file SHA-256 inventory
```

The final B390 host executes only the runtime-relative launcher and never installs, downloads,
updates, or writes under `AppRoot`. Put logs, temporary files, and any unavoidable caches in a
separate user-writable location; disable or redirect cache creation before release.

For a CPython version that has an official embeddable package, CPython documents it as a
minimal environment intended to be embedded in another application. It excludes `pip` and the
Microsoft C runtime; CPython says ordinary pip dependency management is unsupported there and
that third-party packages should be installed alongside it by the application installer.
That model remains the appropriate *layout pattern* for a vendor-built 3.12.13 runtime, but it
is not evidence that python.org supplied a 3.12.13 embed ZIP. [CPython Windows: embeddable
package][cpy-embed]

Control interpreter imports explicitly. A `._pth` file beside the executable ignores registry
and environment paths and disables `site` unless it has an `import site` line; list only the
standard-library, application, and staged-package directories required by the release. This
prevents a system Python from winning import resolution. [CPython Windows: finding modules][cpy-path]

## Native code and B390 closure

Freeze the **complete** resolved closure, not only the four named projects. The official XPU
wheel index contains `torch-2.11.0+xpu-cp312-cp312-win_amd64.whl`; PyTorch's prior-version
instructions pair it with `torchvision==0.26.0` and `torchaudio==2.11.0` from that XPU index.
PyAV 18.0.0 provides `av-18.0.0-cp311-abi3-win_amd64.whl`; its use on 3.12 depends on its
`abi3`/limited-API compatibility rather than a cp312-specific wheel. Transformers 4.57.6 is
`py3-none-any`. qwen-asr 0.0.6 pins Transformers 4.57.6 but has multiple unpinned runtime
dependencies (including nagisa, soynlp, qwen-omni-utils, librosa, soundfile, sox, gradio,
flask, and pytz) and does not itself pin the requested Torch/PyAV versions. Resolve, stage,
and validate every transitive/native dependency together.
[PyTorch XPU index][torch-index] [PyTorch XPU setup][torch-xpu] [PyAV 18.0.0][av-pypi]
[CPython Stable ABI][stable-abi] [Transformers 4.57.6][transformers-pypi]
[qwen-asr 0.0.6 metadata][qwen-pypi]

Before importing any extension module, make each controlled directory containing its dependent
DLLs available to the process. Since Python 3.8 the Windows loader no longer searches an
extension module's own directory for dependencies; Python documents `os.add_dll_directory()`
for its controlled DLL search path. Do not rely on host `PATH` or the current directory.
Also supply CPython's required Microsoft C runtime app-locally or make it an explicit
prerequisite: the embeddable distribution does not include it. Comply with Microsoft's Visual
Studio redistribution terms if shipping that runtime. Perform import and actual XPU inference
acceptance on the copied runtime, with the target Intel driver and B390, rather than inferring
correctness from successful installation. [Python DLL loading][os-dll]
[CPython Windows: embeddable package][cpy-embed] [Microsoft VC++ Redistributable][vc-redist]
[PyTorch XPU setup][torch-xpu]

## Offline, hash-verified staging

Resolve and acquire artifacts only in the allowed online build phase. Use `pip download` to
resolve the intended Windows `cp312`/`win_amd64` closure into a retained wheelhouse; its
target-platform, Python-version and ABI selectors support this, while cross-target downloading
requires `--only-binary=:all:` or `--no-deps`. [pip download][pip-download] Record every allowed wheel's filename, source
URL and SHA-256 in a fully pinned lock/requirements file, then build/stage using only that
local wheelhouse:

* `--no-index` ignores package indexes and considers only `--find-links` locations; a local
  directory is a supported `--find-links` source. [pip install options][pip-install]
* `--require-hashes` requires hashes for all requirements and dependencies and pinned versions
  (or URL/path requirements). Pair it with `--only-binary :all:` when source builds are
  prohibited. [pip secure installs][pip-hashes]

The shipped runtime contains no `pip` installation/update path. PyTorch's XPU guide directs
binary installations to `https://download.pytorch.org/whl/xpu`, requires an Intel GPU driver,
and lists Windows 11 support for Intel client GPUs including Arc B-Series; acquire the exact
artifact during assembly, never from the final offline host. [PyTorch XPU setup][torch-xpu]

## Comparison

| Approach | Fit for this request |
|---|---|
| **Official 3.12.13 embeddable package + staged packages** | **Unavailable.** python.org published no 3.12.13 Windows binary/embeddable artifact. |
| **Vendor-built CPython 3.12.13 + staged packages** | Only route preserving both exact 3.12.13 and a portable no-install directory. Treat it as a controlled internal binary build: provenance, hashes, DLL closure, B390 inference test and license inventory are release gates. |
| **Full private CPython install plus copied venv** | Reject. CPython says venvs are not movable/copyable; their installed scripts have absolute interpreter paths and environments are inherently non-portable. Re-creating at the destination would violate the immutable/no-install constraint. [CPython `venv`][venv] |
| **Full private CPython directory without venv** | Not an official 3.12.13 binary solution; it still requires the vendor build above and adds path/launcher surface. Do not use generated console-script entry points; launch the private interpreter relatively. |
| **Full CPython installer at the endpoint** | Trustworthy installed-runtime alternative—the documented full installer includes the standard library and pip—but it is neither a zero-install deployment nor a portable copied artifact. [CPython full installer][cpy-full] |
| **Conda plus `conda-pack`** | A credible alternative if a separately validated Windows x64 closure is available. It packages an environment for deployment, but is OS-specific and `conda-unpack` performs prefix cleanup after extraction; the environment cannot then be relocated again. This conflicts with arbitrary later copying, so validate the exact deployment path and all license/supply-chain implications. [conda-pack caveats][conda-pack] |
| **Frozen one-directory package** | A possible additional packaging layer over the vendor-built runtime, but it does not create an official 3.12.13 binary. Accept only after it demonstrates complete PyTorch/XPU/PyAV DLL closure and B390 inference. Avoid self-extracting one-file forms where immutable/no-write operational behavior matters. |
| **NuGet/Store/installer/package-manager runtime** | Do not use for the fixed copied-directory goal. CPython describes its NuGet packages as reduced environments for CI/build systems, not a portable end-user runtime. [CPython Windows: NuGet][cpy-nuget] |

## Redistribution release gate

Include an immutable `licenses/` directory in the copied unit.

1. Preserve CPython's PSF License and copyright notice. Binary redistribution is permitted
   only if the PSF license agreement and copyright notice are retained; a CPython derivative
   must also include a brief summary of changes. Preserve applicable bundled third-party
   notices and do not imply PSF endorsement. [CPython license][cpy-license]
2. Preserve the license/notice material in every selected wheel and native bundle, including
   `*.dist-info/licenses/`, `LICENSE*`, `NOTICE*`, and native-library notices. For Apache-2.0
   components, preserve the license, applicable attribution notices, modified-file notices and
   upstream `NOTICE` contents where present. Account from the exact archived artifacts for
   qwen-asr and Transformers (Apache-2.0), PyAV (BSD-3-Clause), PyTorch (its BSD-3 binary
   redistribution notice/conditions/disclaimer), every PyTorch transitive component, and
   FFmpeg/native code carried by the selected PyAV artifact. PyAV's BSD label alone does not
   settle FFmpeg's obligations: FFmpeg states that default builds are LGPL-2.1-or-later but
   GPL-enabled configurations make the whole build GPL. [Apache-2.0 §4][apache-license]
   [PyTorch license][torch-license] [PyAV installation][pyav-install] [FFmpeg legal][ffmpeg-legal]
3. Publish an internal release inventory connecting each delivered file/artifact/version/SHA-256
   to its license/notice. Include the license terms for an added app-local Microsoft runtime.

## Sources (official/primary)

* [CPython 3.12.13 release — source-only, no installers][cpy-release]
* [CPython Windows — embeddable package][cpy-embed] and [path discovery][cpy-path]
* [CPython `venv` portability][venv], [DLL search API][os-dll], and [license][cpy-license]
* [pip install options][pip-install] and [pip hash-checking mode][pip-hashes]
* [PyTorch XPU setup][torch-xpu] and [official XPU wheel index][torch-index]
* [qwen-asr 0.0.6][qwen-pypi], [Transformers 4.57.6][transformers-pypi], and
  [PyAV 18.0.0][av-pypi] releases

[cpy-release]: https://www.python.org/downloads/release/python-31213/
[cpy-embed]: https://docs.python.org/3.12/using/windows.html#the-embeddable-package
[cpy-path]: https://docs.python.org/3.12/using/windows.html#finding-modules
[venv]: https://docs.python.org/3.12/library/venv.html#how-venvs-work
[os-dll]: https://docs.python.org/3.12/library/os.html#os.add_dll_directory
[cpy-license]: https://docs.python.org/3/license.html
[pip-install]: https://pip.pypa.io/en/stable/cli/pip_install/#options
[pip-download]: https://pip.pypa.io/en/stable/cli/pip_download/
[pip-hashes]: https://pip.pypa.io/en/stable/topics/secure-installs/#hash-checking-mode
[torch-xpu]: https://docs.pytorch.org/docs/2.11/notes/get_start_xpu.html
[torch-index]: https://download.pytorch.org/whl/xpu/torch/
[qwen-pypi]: https://pypi.org/pypi/qwen-asr/0.0.6/json
[transformers-pypi]: https://pypi.org/project/transformers/4.57.6/
[av-pypi]: https://pypi.org/project/av/18.0.0/#files
[stable-abi]: https://docs.python.org/3.12/c-api/stable.html#c.Py_LIMITED_API
[vc-redist]: https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170
[cpy-full]: https://docs.python.org/3.12/using/windows.html#the-full-installer
[conda-pack]: https://conda.github.io/conda-pack/#caveats
[apache-license]: https://www.apache.org/licenses/LICENSE-2.0#redistribution
[torch-license]: https://raw.githubusercontent.com/pytorch/pytorch/main/LICENSE
[pyav-install]: https://pyav.basswood.io/docs/stable/overview/installation.html
[ffmpeg-legal]: https://ffmpeg.org/legal.html
[cpy-nuget]: https://docs.python.org/3.12/using/windows.html#the-nuget-org-packages
