import argparse
import hashlib
import json
import time
from pathlib import Path

import torch
from qwen_asr import Qwen3ForcedAligner
from torch.profiler import ProfilerActivity, profile, record_function


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def annotate_module(module: torch.nn.Module, label: str):
    contexts = []

    def before_forward(_module, _inputs):
        context = record_function(label)
        context.__enter__()
        contexts.append(context)

    def after_forward(_module, _inputs, _output):
        contexts.pop().__exit__(None, None, None)

    return (
        module.register_forward_pre_hook(before_forward),
        module.register_forward_hook(after_forward, always_call=True),
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("audio", type=Path)
    parser.add_argument("--text", required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--trace", type=Path, required=True)
    args = parser.parse_args()

    audio = args.audio.resolve(strict=True)
    model_path = args.model.resolve(strict=True)
    args.trace.parent.mkdir(parents=True, exist_ok=True)

    if not torch.xpu.is_available():
        raise RuntimeError("PyTorch XPU is unavailable")

    load_started = time.perf_counter()
    aligner = Qwen3ForcedAligner.from_pretrained(
        str(model_path),
        dtype=torch.float32,
        device_map="xpu:0",
        attn_implementation="eager",
        local_files_only=True,
    )
    torch.xpu.synchronize()
    load_seconds = time.perf_counter() - load_started

    parameter_devices = sorted({str(parameter.device) for parameter in aligner.model.parameters()})
    buffer_devices = sorted({str(buffer.device) for buffer in aligner.model.buffers()})
    if parameter_devices != ["xpu:0"] or "cpu" in buffer_devices:
        raise RuntimeError(
            f"Aligner is not fully on XPU: parameters={parameter_devices}, buffers={buffer_devices}"
        )

    hooks = [
        *annotate_module(aligner.model.thinker.audio_tower, "qwen3_aligner_audio_encoder"),
        *annotate_module(aligner.model.thinker.model, "qwen3_aligner_thinker"),
    ]
    inference_started = time.perf_counter()
    try:
        with profile(
            activities=[ProfilerActivity.CPU, ProfilerActivity.XPU],
            record_shapes=True,
            profile_memory=True,
        ) as profiler:
            with record_function("qwen3_forced_aligner"):
                result = aligner.align(
                    audio=str(audio),
                    text=args.text,
                    language="Chinese",
                )
            torch.xpu.synchronize()
    finally:
        for hook in hooks:
            hook.remove()
    inference_seconds = time.perf_counter() - inference_started
    profiler.export_chrome_trace(str(args.trace))

    xpu_events = []
    for event in profiler.key_averages():
        xpu_time = getattr(event, "self_device_time_total", 0.0)
        if xpu_time:
            xpu_events.append(
                {
                    "key": event.key,
                    "count": event.count,
                    "self_device_time_us": xpu_time,
                    "cpu_time_total_us": event.cpu_time_total,
                }
            )
    xpu_events.sort(key=lambda item: item["self_device_time_us"], reverse=True)

    items = [
        {
            "text": item.text,
            "start_time": item.start_time,
            "end_time": item.end_time,
        }
        for item in result[0].items
    ]
    payload = {
        "audio": {
            "path": str(audio),
            "sha256": sha256(audio),
        },
        "input_text": args.text,
        "runtime": {
            "torch": torch.__version__,
            "device_name": torch.xpu.get_device_name(0),
            "device_properties": str(torch.xpu.get_device_properties(0)),
            "parameter_devices": parameter_devices,
            "buffer_devices": buffer_devices,
            "dtype": str(aligner.model.dtype),
            "attention": "eager",
            "load_seconds": load_seconds,
            "inference_seconds": inference_seconds,
            "memory_allocated": torch.xpu.memory_allocated(0),
            "memory_reserved": torch.xpu.memory_reserved(0),
            "max_memory_allocated": torch.xpu.max_memory_allocated(0),
            "max_memory_reserved": torch.xpu.max_memory_reserved(0),
        },
        "alignment": items,
        "trace": str(args.trace.resolve()),
        "top_xpu_events": xpu_events[:30],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))

    if not items:
        raise RuntimeError("ForcedAligner returned no timestamp items")
    if any(item["end_time"] < item["start_time"] for item in items):
        raise RuntimeError("ForcedAligner returned an invalid time interval")
    if not xpu_events:
        raise RuntimeError("Profiler captured no XPU device events")


if __name__ == "__main__":
    main()
