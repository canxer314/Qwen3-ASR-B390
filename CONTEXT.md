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
