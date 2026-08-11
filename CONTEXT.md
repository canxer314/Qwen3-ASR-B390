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

## Acceptance sample

A natural Mandarin recording that the user is authorized to process, paired with a human reference transcript and a recorded file identity. Synthetic speech and diagnostic probes are not acceptance samples.

## Qualified baseline

The exact immutable runtime bundle and host combination that has passed every hard gate in one complete acceptance run. Qualification applies only to the recorded bundle identity, models, dependencies, Windows build, B390 identity, and driver.

## Acceptance run

One execution of the complete acceptance matrix against a single release candidate on a recorded host. Results from different release candidates cannot be combined into one passing acceptance run.

## Acceptance evidence bundle

The immutable, hash-identified collection of machine results, human attestations, runtime identities, and diagnostic records from an acceptance run. Private audio and transcript content can remain local without weakening the evidence required for qualification.

## Hard gate

An acceptance condition that every release candidate must satisfy without waiver before it can become a qualified baseline. One hard-gate failure rejects the candidate even if all other checks pass.

## Observational metric

A recorded measurement used to characterize behavior and compare candidates but not to decide whether the first release is qualified. Poor observational results remain visible but do not override passing hard gates.

## Invalid acceptance run

An acceptance attempt whose environment or acceptance tooling failed before the product could be judged. A product failure cannot be reclassified as an invalid run.

## Fail closed

A runtime policy that stops with an explicit diagnostic and publishes no transcript when a required asset, qualified device, hardware-closure condition, offline policy, or result-integrity condition is not satisfied.
