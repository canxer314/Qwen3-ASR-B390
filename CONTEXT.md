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

A specific GPU driver version for which the supported model and inference path have passed the project's Hardware closure. A numerically newer driver is not qualified by implication.

## Host qualification

The determination that a 64-bit Windows 11 host with an Intel Arc B390 GPU matches a Qualified driver and passes the required XPU probe. A diagnostic run on a host without that determination may produce evidence but does not make its transcription supported.

## Supported host

A 64-bit Windows 11 machine with an Intel Arc B390 GPU whose Host qualification has been established. Other Intel XPU devices are not Supported hosts until separately qualified.

## Portable runtime bundle

An immutable, self-contained application directory prepared while network access is allowed and then transferable as a unit to a Supported host. It owns the private runtime and inference assets needed for File transcription; the host operating system and GPU driver remain outside the bundle.

## Preparation phase

The network-permitted phase that acquires, verifies, and assembles a Portable runtime bundle. It is distinct from File transcription and may occur on a different Supported host.

## Bundle preparation workspace

Mutable state used only during the Preparation phase for downloads, resumable verified artifacts, diagnostics, and assembly. A Bundle preparation workspace is not a delivered bundle and cannot be used for File transcription.

## Runtime closure

The state in which a Portable runtime bundle contains every application-controlled runtime, dependency, native library, model asset, and identity record required for transcription. Runtime closure does not require the bundle to retain the installers and package archives needed to rebuild itself from scratch.

## Runtime manifest

The versioned inventory that gives a Portable runtime bundle its immutable identity by binding every delivered path to its size, SHA-256, source artifact, license material, and Host qualification. Every component is fully verified before use.

## Bundle release

An immutable Portable runtime bundle with one identity and one verified Runtime manifest. Changing any runtime, dependency, decoder, model asset, or Host qualification creates a different Bundle release rather than mutating an existing one.

## Sealed bundle

A Bundle release that has completed assembly and full verification and has been atomically published from its Bundle preparation workspace. Only a Sealed bundle may enter the Offline runtime phase.

## Offline runtime phase

The phase in which a Sealed bundle performs File transcription using only verified local assets. Missing or mismatched assets cause failure rather than network retrieval or repair.

## Preparation kit

The network-capable tooling and locked supply manifest that acquire verified artifacts, assemble a Bundle preparation workspace, and seal a Bundle release. The Preparation kit and its download cache are not part of Runtime closure.

## Application-local runtime dependency

A host-independent native runtime component delivered inside the Portable runtime bundle and loaded only from controlled bundle-relative paths. Its exact supplier artifact, files, hashes, and redistribution terms are part of the Runtime manifest.

## Offline policy violation

An attempted network or remote-asset operation during the Offline runtime phase. It is a packaging failure and terminates transcription rather than being retried, ignored, or converted into online preparation.

## Candidate bundle

A Sealed bundle presented for evaluation for qualification. Its immutable identity cannot change throughout that evaluation.

## Acceptance run

One execution of the complete acceptance procedure against a single Candidate bundle on a recorded Supported host. Results from different Candidate bundles cannot be combined into one passing Acceptance run.

## Hard gate

An acceptance condition that a Candidate bundle must satisfy without waiver during an Acceptance run before it can produce a Qualified baseline. One Hard-gate failure rejects the Candidate bundle even if all other checks pass.

## Qualified baseline

The qualification result for one immutable Candidate bundle identity and one Supported host qualification after every Hard gate passes in one complete Acceptance run. Qualification applies only to the recorded bundle identity, models, dependencies, Windows build, B390 identity, and driver.

## Acceptance sample

A sample selected for a specified acceptance objective, authorized for processing, and paired with a human reference and recorded file identity.

## Acceptance evidence bundle

The immutable, hash-identified collection of machine results, human attestations, runtime identities, and diagnostic records from an Acceptance run. Private sample and reference content can remain local without weakening the evidence required for qualification.

## Observational metric

A recorded measurement used to characterize behavior and compare Candidate bundles that does not decide qualification unless it is explicitly promoted to a Hard gate.

## Invalid acceptance run

An Acceptance attempt whose environment or acceptance tooling failed before the Candidate bundle could be judged. A product failure cannot be reclassified as an Invalid acceptance run.

## Fail closed

A runtime policy that stops with an explicit diagnostic and publishes no transcript when a required asset, Supported host condition, Hardware closure condition, Offline policy violation, or result-integrity condition is not satisfied.
