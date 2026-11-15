"""Nhận dạng khi có tiếng ồn: 300 câu cố định, 3 môi trường DEMAND, SNR 20/10/5 dB.

    uv run python -m eval.run_noise [--limit 20]

SNR tính theo công suất trung bình của cả câu và của đoạn ồn được trộn.
"""

import argparse
import zlib
from functools import partial

import numpy as np
import soundfile as sf

from eval.common import save, transcribe, utf8
from eval.data import DATA, NOISES, RATE, Clip, load
from eval.metrics import difference, spoken_terms, summary, term_counts, wer_counts

SNRS = (20, 10, 5)
MODEL = "vietnote-int8"


def mix(speech: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    gain = np.sqrt(np.mean(speech**2) / (np.mean(noise**2) * 10 ** (snr_db / 10)))
    mixed = speech + gain * noise
    return (mixed / max(1.0, float(np.abs(mixed).max()))).astype(np.float32)  # hạ cả hai nếu quá biên


def noisy(clip: Clip, noise: np.ndarray, snr_db: float) -> tuple[np.ndarray, int]:
    speech, sr = clip.audio()
    # Vị trí đoạn ồn chỉ phụ thuộc vào câu, nên các mức SNR dùng cùng một đoạn.
    begin = zlib.crc32(clip.id.encode()) % (len(noise) - len(speech))
    return mix(speech, noise[begin : begin + len(speech)], snr_db), sr


def main() -> None:
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, default=300)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    clips = load("vimedcss", args.limit)
    refs, terms = [c.text for c in clips], [spoken_terms(c.text, c.terms) for c in clips]

    def score(hyp: dict[str, str]) -> tuple[np.ndarray, np.ndarray]:
        texts = [hyp[c.id] for c in clips]
        return wer_counts(refs, texts), term_counts(terms, texts)

    # Bản sạch dùng chung bản nhận dạng với run_asr.
    clean = score(transcribe(f"asr-{MODEL}", MODEL, ((c.id, c.audio) for c in clips), args.threads))
    out: dict = {"clips": len(clips), "clean": {"wer": summary(clean[0]), "terms": summary(clean[1])}, "noise": {}}
    for name in NOISES:
        noise, sr = sf.read(DATA / f"demand/{name}.wav", dtype="float32")
        assert sr == RATE
        for snr in SNRS:
            wer, term = score(transcribe(f"noise-{name}-{snr}", MODEL,
                                         ((c.id, partial(noisy, c, noise, snr)) for c in clips), args.threads))
            out["noise"].setdefault(name, {})[str(snr)] = {
                "wer": summary(wer), "terms": summary(term),
                "wer_change": difference(wer, clean[0]), "terms_change": difference(term, clean[1])}
            print(f"{name} {snr} dB: WER {summary(wer)['value']:.1f}")
    save("noise", out)


if __name__ == "__main__":
    main()
