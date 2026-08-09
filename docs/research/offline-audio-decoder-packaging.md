# Offline audio-decoder packaging for the Windows portable bundle

**Decision (first version): bundle PyAV `av==18.0.0` and use it as the sole
file decoder.** Do **not** separately ship `ffmpeg.exe` or SoundFile for the
initial bundle. This covers the prototype's M4A/AAC gap in-process, avoids a
subprocess and a second decoder supply chain, and fits a fully offline runtime
once the wheel is installed/bundled.

## Scope and decision criteria

Target: native Windows 11 x64, CPython 3.12, local-file Qwen3-ASR input after
an allowed connected build/install stage. “Offline” means the decoder opens a
local path and makes no network fetch; the application must reject URLs and
must package all Python/native assets before delivery.

## Comparison

| Option | Format/codec result | Native dependency / executable | Offline and first-version assessment |
| --- | --- | --- | --- |
| **PyAV wheel (recommended)** | PyAV binds FFmpeg. FFmpeg documents the `mov/mp4/3gp` demuxer and explicitly lists `.m4a`; its AAC decoder is registered as `aac` / `AAC (Advanced Audio Coding)`. Thus M4A containing AAC has a supported container-and-decoder path. FFmpeg also has much wider format coverage than the narrow WAV-only prototype. [1][2] | PyAV documents PyPI Windows wheels as **linked against FFmpeg**; the PyAV organisation's `pyav-ffmpeg` project supplies binary FFmpeg/dependencies for PyAV wheels and lists Windows x86_64. This is native library loading in the Python process, not a requirement to locate or invoke `ffmpeg.exe`. [3][4] | Bundle the selected wheel and its installed native files; no runtime download or external executable is required. This is the smallest practical single-decoder path for M4A/AAC. |
| **Ship `ffmpeg.exe`** | The same FFmpeg demuxer/decoder coverage, including M4A/AAC. [1][2] | Explicit subprocess executable; its DLLs, build configuration, notices and source offer must travel with the app. | Technically robust, but adds process/error/quoting management and a second distribution unit when PyAV already embeds the needed FFmpeg API. Keep as a later fallback only if a tested required format fails with the pinned PyAV wheel. |
| **SoundFile + libsndfile** | SoundFile's Windows wheels install libsndfile. libsndfile's official format list includes WAV, FLAC, Ogg/Vorbis, Ogg/Opus and MP3 (among others), but does **not** list MP4/M4A or AAC. [5][6] | Native libsndfile is packaged in the Windows wheel; no external executable is needed. [5] | Useful for its documented formats but not a formal decoder path for the prototype's M4A/AAC input. Do not select it as the sole decoder. |
| **PyAV + SoundFile** | PyAV already supplies the required M4A/AAC path; SoundFile only adds a second decoding implementation for formats PyAV handles. | Adds libsndfile and another native-license inventory. | No first-version benefit. Consider only after a measured, format-specific compatibility need. |
| **PyAV + `ffmpeg.exe`** | Overlapping FFmpeg capability. | Two separately versioned FFmpeg distributions/APIs. | Avoid in v1; it increases update and compliance surface without closing an identified gap. |

## Pinning and reproducibility

* The requested prototype version has an appropriate Windows wheel:
  `av-18.0.0-cp311-abi3-win_amd64.whl`. PyPI declares `Requires-Python >=3.11`;
  `abi3` is CPython's stable ABI, so the `cp311-abi3` wheel is compatible with
  later CPython 3.x on the same platform, including CPython 3.12. [7][8]
* Pin the exact artifact rather than merely `av==18.0.0`. At research time,
  PyPI's release metadata identifies this file and SHA-256:

  ```text
  av-18.0.0-cp311-abi3-win_amd64.whl
  sha256:aaf4d354d2beaa6651e4f92e54409a578bde64f79c0beef9a30b388d06f7c629
  ```

  Put that digest in the locked requirements/build manifest and install with
  pip hash-checking mode (for example, a requirements entry with `--hash` and
  `pip install --require-hashes`). pip requires exact pins and locally supplied
  hashes for every dependency in this mode. Record the wheel URL, SHA-256,
  architecture, Python tag, PyAV version, and the extracted native-file hashes
  in the release bill of materials. [7][9]
* If a later fallback `ffmpeg.exe` is necessary, FFmpeg itself distributes
  **source only**. Its download page links Windows builds from gyan.dev and
  BtbN, but they are third-party builds—not official FFmpeg executables. Pin a
  particular release asset URL and SHA-256 (and preserve the upstream checksum/
  provenance record), or build from an official, signature-verified FFmpeg
  release archive. FFmpeg documents archive `.asc` signature verification and
  signed Git tags. Also record `ffmpeg -version` and `ffmpeg -buildconf` in the
  bundle manifest, because enabled libraries determine capability and license.
  [10][11]

## Licensing and redistribution gate

* PyAV's PyPI project metadata declares **BSD-3-Clause**, but that alone is not
  the complete notice/redistribution answer for a wheel linked against FFmpeg.
  Retain and review the exact wheel's native-library licenses and build
  configuration before release. [3][7]
* FFmpeg is generally LGPL-2.1-or-later; enabling GPL components makes the
  whole FFmpeg build GPL-2.0-or-later. FFmpeg's own compliance guidance for an
  LGPL distribution calls for dynamic linking, source matching the distributed
  binary (including modifications/build instructions), attribution, and no
  reverse-engineering prohibition. A vendor `ffmpeg.exe` must therefore be
  license-audited by its **actual** configuration, not by its filename. [11]
* SoundFile is BSD-3-Clause, while libsndfile is LGPL-2.1-or-later. Bundling
  SoundFile would therefore also require libsndfile notice/source-compliance
  review, with no M4A/AAC benefit in this decision. [5][12]

**Release gate:** before distributing any portable archive, produce and retain
a manifest for the exact native artifacts (name/version/SHA-256/license/source
URL/build flags), include applicable notices and source offer/material, and
exercise local WAV, FLAC, MP3, and M4A/AAC fixtures with networking disabled.
This is a packaging/compliance check, not a claim that any default FFmpeg build
has a particular license configuration.

## Primary sources

1. [FFmpeg formats: MOV/MP4/3GP demuxer and `.m4a`](https://ffmpeg.org/ffmpeg-formats.html)
2. [FFmpeg AAC decoder source (`ff_aac_decoder`)](https://github.com/FFmpeg/FFmpeg/blob/master/libavcodec/aac/aacdec.c)
3. [PyAV installation documentation](https://pyav.org/docs/stable/overview/installation.html)
4. [PyAV's `pyav-ffmpeg` binary-build project](https://github.com/PyAV-Org/pyav-ffmpeg)
5. [SoundFile documentation: packaged Windows libsndfile and license](https://python-soundfile.readthedocs.io/en/latest/)
6. [libsndfile supported formats](https://libsndfile.github.io/libsndfile/formats.html)
7. [PyPI `av` 18.0.0 release metadata and artifact hashes](https://pypi.org/pypi/av/18.0.0/json)
8. [PyPA platform compatibility tags (`abi3`)](https://packaging.python.org/en/latest/specifications/platform-compatibility-tags/)
9. [pip secure installs / hash-checking mode](https://pip.pypa.io/en/stable/topics/secure-installs/)
10. [FFmpeg download page: source-only distribution and Windows build links](https://ffmpeg.org/download.html)
11. [FFmpeg legal and LGPL/GPL compliance guidance](https://ffmpeg.org/legal.html)
12. [libsndfile LGPL-2.1-or-later license text](https://github.com/libsndfile/libsndfile/blob/master/COPYING)
