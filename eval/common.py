"""Phần dùng chung của các phép đo: model, lưu bản nhận dạng để chạy tiếp được, ghi JSON kết quả."""

import json
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path

import numpy as np

from agent.asr import Asr
from agent.config import ROOT

MODELS = ROOT / "models"
RESULTS = ROOT / "eval" / "results"
HYPS = RESULTS / "hyp"  # bản nhận dạng từng câu, git bỏ qua

ASR_MODELS = {
    "vietnote-int8": MODELS / "vietnote/int8",
    "vietnote-fp32": MODELS / "vietnote/fp32",
    "vietnote-pt": MODELS / "vietnote/tu-nen-per-tensor",
    "vietnote-pc": MODELS / "vietnote/tu-nen-per-channel",
    "zipformer": MODELS / "zipformer-vi",
}


def utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", line_buffering=True)


def save(name: str, data: dict) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{name}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"đã ghi {path.relative_to(ROOT).as_posix()}")


def transcribe(run: str, model: str, items: Iterable[tuple[str, Callable[[], tuple[np.ndarray, int]]]],
               threads: int) -> dict[str, str]:
    """Nhận dạng các mục (id, hàm nạp âm thanh). Câu đã có trong eval/results/hyp thì không làm lại."""
    path: Path = HYPS / f"{run}.jsonl"
    done: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                done[row["id"]] = row["hyp"]
            except (ValueError, KeyError):  # dòng cuối dở dang khi lần trước bị ngắt
                continue
    items = list(items)
    todo = [(i, load) for i, load in items if i not in done]
    if todo:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Ghi lại các dòng nguyên vẹn, để dòng dở dang không dính vào dòng mới.
        path.write_text("".join(json.dumps({"id": i, "hyp": h}, ensure_ascii=False) + "\n" for i, h in done.items()),
                        encoding="utf-8")
        asr = Asr(ASR_MODELS[model], threads)
        started = time.perf_counter()
        with path.open("a", encoding="utf-8") as f:
            for n, (item, load) in enumerate(todo, 1):
                done[item] = asr.transcribe(*load())
                f.write(json.dumps({"id": item, "hyp": done[item]}, ensure_ascii=False) + "\n")
                if n % 200 == 0 or n == len(todo):
                    f.flush()
                    print(f"{run}: {n}/{len(todo)} câu, {time.perf_counter() - started:.0f} giây")
    return {i: done[i] for i, _ in items}
