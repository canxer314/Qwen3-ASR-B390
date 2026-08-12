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

## Qualified driver

A project-approved exact driver version for the documented B390, model, and inference-path acceptance scope. It permits a host to enter Host qualification and Acceptance, but does not itself prove a Candidate bundle's Hardware closure. A newer driver version is not qualified automatically.

## Host qualification

Static confirmation that a Windows 11 x64 host has the required B390 identity, Qualified driver and applicable qualification policy, and a passing XPU probe. It makes the host eligible to run formal Acceptance; a Candidate bundle's Hardware closure is determined separately in an Acceptance run.

## Supported host

A Windows 11 x64 host with the required B390 identity whose Host qualification has been completed. Other Intel XPU devices are not Supported hosts until separately qualified.

## Portable runtime bundle

A self-contained application directory prepared while network access is allowed and transferable as a unit to a Supported host. It owns the private runtime and inference assets needed for File transcription; the host operating system and GPU driver remain outside the bundle.

## Preparation phase

The network-permitted phase that acquires, verifies, and assembles a Portable runtime bundle. It may run on a network-connected Windows 11 x64 build host that satisfies build prerequisites even when that host has no B390, and is distinct from File transcription.

## Bundle preparation workspace

Mutable state used only during the Preparation phase for downloads, resumable verified artifacts, diagnostics, and assembly. A Bundle preparation workspace is not a delivered bundle and cannot be used for File transcription.

## Runtime closure

The state in which a Portable runtime bundle contains every application-controlled runtime, dependency, native library, model asset, and identity record required for transcription. Runtime closure does not require the bundle to retain the installers and package archives needed to rebuild itself from scratch.

## Runtime manifest

The versioned inventory that binds every delivered path to its size, SHA-256, source artifact, and license material, and records the required Host qualification policy and Qualified driver allowlist identity. It does not assert that an actual host or Candidate bundle has been accepted.

## Sealed bundle

A Portable runtime bundle that has achieved Runtime closure, completed assembly and full verification, and been atomically published from its Bundle preparation workspace. Its identity is immutable once sealed; it may enter the Offline runtime phase and Acceptance, but is not a Bundle release.

## Sealed bundle identity

The immutable identity of a verified Sealed bundle directory. It binds the Runtime manifest, every delivered payload byte and the deterministic pending archive profile, and remains independently verifiable after the directory is copied or extracted without its release archive.

## Candidate bundle identity

The immutable identity assigned only after a Sealed bundle has been packaged as a Candidate archive. It binds the Sealed bundle identity, Runtime manifest identity, deterministic pending archive identity and actual outer archive SHA-256. It is recorded in an external Candidate receipt because embedding an archive's own hash inside that archive would create a circular identity.

## Offline runtime phase

The phase in which a Sealed bundle performs File transcription using only verified local assets. Missing or mismatched assets cause failure rather than network retrieval or repair.

## Preparation kit

The network-capable tooling and locked supply manifest that acquire verified artifacts, assemble a Bundle preparation workspace, and produce a Sealed bundle. The Preparation kit and its download cache are not part of Runtime closure.

## Application-local runtime dependency

A host-independent native runtime component delivered inside the Portable runtime bundle and loaded only from controlled bundle-relative paths. Its exact supplier artifact, files, hashes, and redistribution terms are part of the Runtime manifest.

## Offline policy violation

An attempted network or remote-asset operation during the Offline runtime phase. It is a packaging failure and terminates transcription rather than being retried, ignored, or converted into online preparation.

## Candidate bundle

A Sealed bundle packaged in a hash-identified Candidate archive and sent to a Supported host for formal evaluation. Its Candidate bundle identity binds its Sealed bundle identity and actual outer archive identity. Before Acceptance, it is not a Bundle release.

## Acceptance sample

A sample selected for a specified acceptance objective, authorized for processing, and paired with a human reference and recorded file identity.

## Acceptance run

One execution of the complete acceptance procedure against a single Candidate bundle on a single recorded Supported host. Results from different Candidate bundles or hosts cannot be combined into one passing Acceptance run.

## Hard gate

An acceptance condition that a Candidate bundle must satisfy without waiver during an Acceptance run before it can produce a Qualified baseline. One Hard-gate failure rejects the Candidate bundle even if all other checks pass.

## Observational metric

A recorded measurement used to characterize behavior and compare Candidate bundles that does not decide qualification unless it is explicitly promoted to a Hard gate.

## Acceptance evidence bundle

The immutable, hash-identified collection of machine results, human attestations, runtime identities, and diagnostic records from an Acceptance run. Private sample and reference content can remain local without weakening the evidence required for qualification.

## Invalid acceptance run

An Acceptance run whose environment or acceptance tooling failed before the Candidate bundle could be judged. A product failure cannot be reclassified as an Invalid acceptance run.

## Qualified baseline

The qualification result for one Candidate bundle identity and recorded Host qualification after every Hard gate, including Hardware closure, passes in the same Acceptance run.

## Bundle release

An immutable distribution of the exact same hash-identified Candidate bundle identity that produced its Qualified baseline in the associated Acceptance run and Acceptance evidence bundle. Any runtime, dependency, model, Runtime manifest, or qualification-policy change produces a new Candidate bundle that must be re-evaluated before becoming a new Bundle release.

## Fail closed

A runtime policy that stops with an explicit diagnostic and publishes no transcript when a required asset, Supported host condition, Hardware closure condition, or result-integrity condition is not satisfied, or when an Offline policy violation occurs.
