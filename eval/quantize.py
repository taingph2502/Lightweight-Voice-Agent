"""Tự nén VietNote fp32 sang int8 theo hai cách rồi đo dung lượng và tốc độ.

    uv run python -m eval.quantize

Độ chính xác của các bản nén nằm trong eval.run_asr. Chạy riêng phép đo này, không chạy việc nặng khác cùng lúc.
"""

import argparse
import os
import shutil
import time

import numpy as np

from agent.asr import Asr
from eval.common import ASR_MODELS, save, utf8
from eval.data import load

PARTS = ("encoder", "decoder", "joiner")
VARIANTS = {"vietnote-pt": False, "vietnote-pc": True}
SPEED_MODELS = ("vietnote-fp32", "vietnote-int8", "vietnote-pt", "vietnote-pc", "zipformer")
WARM_UP = 3


def quantize(model: str, per_channel: bool) -> None:
    from onnxruntime.quantization import QuantType, quantize_dynamic

    dest = ASR_MODELS[model]
    if (dest / "tokens.txt").exists():
        return
    dest.mkdir(parents=True, exist_ok=True)
    for part in PARTS:
        quantize_dynamic(str(ASR_MODELS["vietnote-fp32"] / f"{part}.onnx"), str(dest / f"{part}.int8.onnx"),
                         weight_type=QuantType.QInt8, op_types_to_quantize=["MatMul"], per_channel=per_channel)
    shutil.copy(ASR_MODELS["vietnote-fp32"] / "tokens.txt", dest)  # chép sau cùng: có file này là đã nén xong
    print(f"đã nén {model}")


def main() -> None:
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, default=100, help="số câu đo tốc độ")
    parser.add_argument("--quantize-only", action="store_true")
    args = parser.parse_args()
    for model, per_channel in VARIANTS.items():
        quantize(model, per_channel)
    if args.quantize_only:
        return

    clips = [c.audio() for c in load("vimedcss", args.limit)]
    seconds = np.array([len(x) / sr for x, sr in clips])
    recognizers = {m: Asr(ASR_MODELS[m], 4) for m in SPEED_MODELS}
    for asr in recognizers.values():
        for clip in clips[:WARM_UP]:
            asr.transcribe(*clip)
    times: dict[str, list[float]] = {m: [] for m in SPEED_MODELS}
    for clip in clips:  # xen kẽ các model trên từng câu, để nhiệt độ hay xung nhịp thay đổi không thiên vị ai
        for model, asr in recognizers.items():
            start = time.perf_counter()
            asr.transcribe(*clip)
            times[model].append(time.perf_counter() - start)
    save("quantize", {
        "clips": len(clips), "audio_seconds": float(seconds.sum()), "threads": 4, "cpu_count": os.cpu_count(),
        "models": {m: {
            "mb": sum(f.stat().st_size for f in ASR_MODELS[m].glob("*.onnx")) / 2**20,
            "rtf": sum(t) / float(seconds.sum()),
            "p50_ms": float(np.percentile(t, 50) * 1000), "p95_ms": float(np.percentile(t, 95) * 1000),
        } for m, t in times.items()}})
    for m, t in times.items():
        print(f"{m:14} RTF {sum(t) / seconds.sum():.4f}")


if __name__ == "__main__":
    main()
