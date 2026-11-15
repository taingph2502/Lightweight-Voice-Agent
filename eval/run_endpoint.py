"""Ngưỡng im lặng của VAD: câu bị cắt ngang so với thời gian chờ.

    uv run python -m eval.run_endpoint [--limit 20]

Mỗi clip là một câu trọn vẹn. VAD báo hết câu nhiều hơn một lần nghĩa là câu bị cắt ngang. Thời gian chờ đo từ khung
cuối còn tiếng nói (theo năng lượng, độc lập với VAD) tới lúc báo hết câu. Trước và sau clip là nhiễu nhẹ bằng mức nền
của chính clip: im lặng tuyệt đối không có ở mic thật và làm Silero nhả chậm vài giây với bản thu rất nhỏ.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from functools import partial

import numpy as np

from agent.config import load_config
from agent.vad import FRAME, RATE, SpeechEnd, Vad
from eval.common import save, utf8
from eval.data import Clip, load
from eval.metrics import summary

THRESHOLDS = (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
LOUD = 0.05  # khung có tiếng: trên 5% mức to của clip (khoảng −26 dB)
LEAD, TAIL = 1, 4  # giây nền trước và sau clip
SHORT = 5.0  # giây; gần với độ dài câu hỏi cho trợ lý hơn là cả bộ dữ liệu


def measure(clip: Clip, min_silence: float) -> tuple[int, float | None]:
    """(số lần báo hết câu, thời gian chờ ở lần cuối tính bằng giây)."""
    settings = asdict(load_config().vad) | {"min_silence": min_silence, "max_speech": 60.0}
    vad = Vad(**settings)
    audio, _ = clip.audio()
    frames = audio[: len(audio) // FRAME * FRAME].reshape(-1, FRAME)
    level = np.sqrt(np.mean(frames**2, axis=1))
    if not level.any():
        return 0, None  # clip rỗng, có vài clip như vậy trong ViMedCSS
    last = np.flatnonzero(level > LOUD * np.percentile(level, 95))[-1] + 1
    spoken_end = LEAD * RATE + last * FRAME
    room = np.random.default_rng(0).normal(0, max(np.percentile(level, 5), 1e-5), (LEAD + TAIL) * RATE)
    room = room.astype(np.float32)
    audio = np.concatenate([room[: LEAD * RATE], audio, room[LEAD * RATE :]])
    ends, wait = 0, None
    for i in range(0, len(audio) - FRAME + 1, FRAME):
        for event in vad.feed(audio[i : i + FRAME]):
            if isinstance(event, SpeechEnd):
                ends += 1
                wait = (i + FRAME - spoken_end) / RATE
    return ends, wait


def main() -> None:
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, default=300, help="số câu của mỗi bộ dữ liệu")
    args = parser.parse_args()
    short = [c for c in load("vimedcss") + load("fleurs") if c.seconds <= SHORT]
    picks = sorted({round(x) for x in np.linspace(0, len(short) - 1, min(args.limit, len(short)))})
    sets = {"short": [short[i] for i in picks], "vimedcss": load("vimedcss", args.limit),
            "fleurs": load("fleurs", args.limit)}
    out: dict = {"sets": {}}
    with ProcessPoolExecutor(6) as pool:
        for name, clips in sets.items():
            result = out["sets"][name] = {
                "clips": len(clips), "mean_seconds": float(np.mean([c.seconds for c in clips])), "thresholds": {}}
            for t in THRESHOLDS:
                rows = list(pool.map(partial(measure, min_silence=t), clips, chunksize=10))
                heard = [(n, w) for n, w in rows if n]
                result["thresholds"][str(t)] = {
                    "cut": summary(np.array([(n > 1, 1) for n, _ in heard])),
                    "missed": len(rows) - len(heard),
                    "wait_p50": float(np.percentile([w for _, w in heard], 50)),
                    "wait_p95": float(np.percentile([w for _, w in heard], 95))}
                r = result["thresholds"][str(t)]
                print(f"{name} {t}: cắt ngang {r['cut']['value']:.1f}%, chờ {r['wait_p50']:.2f} giây")
    save("endpoint", out)


if __name__ == "__main__":
    main()
