# Domain Glossary

## File transcription

A local audio file is accepted as input and converted into a transcript after the recording already exists. Live microphone capture and streaming recognition are not file transcription.

## Timestamped transcript

A transcript whose text units are associated with positions on the source audio timeline. The required unit and acceptable timing error remain decisions; the term does not imply word-level precision.

## Hardware closure

A successful transcription accompanied by evidence that Qwen3-ASR inference executed on the Intel Arc B390 GPU and did not silently fall back to CPU execution.

## Offline inference

Transcription that performs no network access and uploads no audio after models, dependencies, and other assets have been prepared during an allowed online setup phase.

## Reproducible CLI

A command-line interface whose runtime, model assets, dependencies, invocation, outputs, and hardware checks are specified sufficiently for the same Windows machine class to reproduce the transcription behavior.

## Portable runtime bundle

An immutable, self-contained application directory prepared while network access is allowed and then transferable as a unit to a supported host. It owns the private runtime and inference assets needed for file transcription; the host operating system and GPU driver remain outside the bundle.

## Supported host

A 64-bit Windows 11 machine with an Intel Arc B390 GPU that satisfies the qualified driver and host checks. Other Intel XPU devices are not supported hosts until separately qualified.

## Preparation phase

The network-permitted phase that acquires, verifies, and assembles a portable runtime bundle. It is distinct from file transcription and may occur on a different supported host.

## Offline runtime phase

The phase in which a prepared bundle performs file transcription using only verified local assets. Missing or mismatched assets cause failure rather than network retrieval or repair.

## Runtime closure

A bundle is runtime-closed when it contains every application-controlled runtime, dependency, native library, model asset, and identity record required for transcription. Runtime closure does not require the bundle to retain the installers and package archives needed to rebuild itself from scratch.

## Qualified driver

A specific GPU driver version for which the supported model and inference path have passed the project's hardware closure. A numerically newer driver is not qualified by implication.

## Bundle release

An immutable portable runtime bundle with one identity and one verified manifest. Changing any runtime, dependency, decoder, model asset, or host qualification produces a different bundle release rather than mutating an existing release.

## Bundle preparation workspace

Mutable state used only during the preparation phase for downloads, resumable verified artifacts, diagnostics, and assembly. A preparation workspace is never a bundle release and cannot be used for file transcription.

## Sealed bundle

A bundle release that has completed assembly and full verification and has been atomically published from its preparation workspace. Only a sealed bundle may enter the offline runtime phase.

## Host qualification

The determination that a host matches the supported GPU identity and an explicitly qualified driver and passes the required XPU probe. A diagnostic run on an unqualified host may produce qualification evidence but does not make its transcription supported.

## Preparation kit

The network-capable tooling and locked supply manifest that acquire verified artifacts, assemble a preparation workspace, and seal a bundle release. The preparation kit and its download cache are not part of the runtime closure.

## Runtime manifest

The versioned inventory that gives a bundle release its identity by binding every delivered path to its size, SHA-256, source artifact, license material, and host qualification. Runtime verification is layered, but every component is fully verified before use.

## Offline policy violation

An attempted network or remote-asset operation during the offline runtime phase. It is a packaging failure and terminates transcription rather than being retried, ignored, or converted into online preparation.

## Candidate bundle

A sealed bundle assembled on a network-connected Windows 11 x64 build host. It becomes a qualified bundle release only after its copied contents pass integrity, host, decoder, ASR, ForcedAligner, and offline acceptance on a supported B390 host.

## Application-local runtime dependency

A host-independent native runtime component delivered inside the portable runtime bundle and loaded only from controlled bundle-relative paths. Its exact supplier artifact, files, hashes, and redistribution terms are part of the runtime manifest.
