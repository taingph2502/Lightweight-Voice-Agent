"""Độ chính xác nhận dạng trên ViMedCSS (test, hard) và FLEURS.

    uv run python -m eval.run_asr [--limit 20] [--models vietnote-int8 zipformer]

Phần chấm điểm luôn dùng mọi model đã có đủ bản nhận dạng.
"""

import argparse

from eval.common import ASR_MODELS, save, transcribe, utf8
from eval.data import load
from eval.metrics import difference, spoken_terms, summary, term_counts, wer_counts

SPLITS = ("test", "hard", "fleurs")
BASE = "vietnote-int8"


def main() -> None:
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, help="số câu của mỗi bộ dữ liệu")
    parser.add_argument("--models", nargs="+", choices=ASR_MODELS, default=[BASE, "zipformer"])
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--no-score", action="store_true", help="chỉ nhận dạng, để chạy nhiều model song song")
    args = parser.parse_args()
    clips = load("vimedcss", args.limit) + load("fleurs", args.limit)
    hyps = {m: transcribe(f"asr-{m}", m, ((c.id, c.audio) for c in clips), args.threads) for m in args.models}
    if args.no_score:
        return

    out: dict = {"limit": args.limit, "splits": {}, "models": {}, "differences": {}}
    counts: dict = {}
    for split in SPLITS:
        part = [c for c in clips if c.split == split]
        out["splits"][split] = {"clips": len(part), "hours": sum(c.seconds for c in part) / 3600,
                                "terms_labelled": sum(len(c.terms) for c in part),
                                "terms_scored": sum(len(spoken_terms(c.text, c.terms)) for c in part)}
        for model, hyp in hyps.items():
            texts = [hyp[c.id] for c in part]
            wer = counts[model, split, "wer"] = wer_counts([c.text for c in part], texts)
            result = out["models"].setdefault(model, {}).setdefault(split, {"wer": summary(wer)})
            result["empty"] = sum(not t for t in texts)
            if split != "fleurs":
                terms = counts[model, split, "terms"] = term_counts(
                    [spoken_terms(c.text, c.terms) for c in part], texts)
                result["terms"] = summary(terms)
    for model in hyps:
        if model != BASE and BASE in hyps:
            out["differences"][f"{model} - {BASE}"] = {
                split: {k: difference(counts[model, split, k], counts[BASE, split, k])
                        for k in ("wer", "terms") if (model, split, k) in counts} for split in SPLITS}
    save("asr", out)
    for model, r in out["models"].items():
        print(model, {s: {k: round(v["value"], 1) for k, v in x.items() if k != "empty"} for s, x in r.items()})


if __name__ == "__main__":
    main()
