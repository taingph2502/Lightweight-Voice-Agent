"""Chất lượng tra cứu và trả lời trên bộ câu hỏi lao động.

    uv run python -m eval.run_rag                       # chỉ tìm kiếm, không cần Ollama
    uv run python -m eval.run_rag --modes fast quality  # thêm câu trả lời của từng chế độ, vài phút mỗi chế độ

Câu trả lời được chấm bằng từ khóa: đủ mọi nhóm từ khóa của câu hỏi là đúng. Cách này không bắt được phần nói thừa bị
sai, nên bản trả lời đầy đủ được lưu ở eval/results/hyp/rag-<chế độ>.jsonl để đọc lại.
"""

import argparse
import asyncio
import json
import re
import time

import numpy as np
from vnasr.itn import spoken_to_digits

from agent.config import ROOT, load_config
from agent.pipeline import Engine, Timing, refused, think
from agent.rag import Passage
from eval.common import HYPS, save, utf8
from eval.metrics import summary


def questions(name: str) -> list[dict]:
    return json.loads((ROOT / "eval" / f"{name}.json").read_text(encoding="utf-8"))["cau_hoi"]


def is_source(passage: Passage, sources: list[str]) -> bool:
    """Nguồn ghi dạng "tên_file: Điều 12", hoặc tên mục đầy đủ với phụ lục không có số điều."""
    section = passage.heading.split(" - ", 1)[-1]
    for source in sources:
        file, name = source.split(": ", 1)
        if passage.file == f"{file}.md" and (section == name or section.startswith(f"{name}.")):
            return True
    return False


def _plain(text: str) -> str:
    return re.sub(r"(?<![\w.,])0+(?=\d)", "", text.lower())


def correct(answer: str, groups: list[list[str]]) -> bool:
    """Mọi nhóm đều có ít nhất một lựa chọn xuất hiện trọn từ. "05 ngày" và "năm ngày" đều khớp "5".

    "1.800.000 nghìn" không khớp "1.800.000" vì sai đơn vị.
    """
    if refused(answer):
        return False
    texts = [_plain(answer), _plain(spoken_to_digits(answer))]
    end = r"(?!\w|[.,]\d|(?<=\.000)\s+(?:nghìn|ngàn|triệu))"
    return all(any(re.search(rf"(?<![\w.,]){re.escape(_plain(x))}{end}", t) for x in group for t in texts)
               for group in groups)


def rate(flags: list[bool]) -> dict:
    return summary(np.array([(x, 1) for x in flags]))


async def ask_all(engine: Engine, mode: str, cases: list[dict], name: str) -> list[dict]:
    rows = []
    for case in cases:
        timing = Timing()
        tokens, _ = await think(engine, [], case["hoi"], mode, timing)
        parts = []
        async for token in tokens:
            timing.mark("first_token")
            parts.append(token)
        timing.mark("done")
        answer = "".join(parts).strip()
        good = correct(answer, case["dap_an"]) if case["dap_an"] else refused(answer)
        rows.append({"hoi": case["hoi"], "co_dap_an": bool(case["dap_an"]), "dung": good,
                     "dap": answer, "ms": timing.ms})
    HYPS.mkdir(parents=True, exist_ok=True)
    (HYPS / f"rag-{name}.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    return rows


async def answers(engine: Engine, mode: str, cases: list[dict], steps: list[dict]) -> dict:
    rows = await ask_all(engine, mode, cases, mode)
    known, unknown = [r for r in rows if r["co_dap_an"]], [r for r in rows if not r["co_dap_an"]]
    out = {"correct": rate([r["dung"] for r in known]), "refused": rate([r["dung"] for r in unknown]),
           "false_refusal": rate([refused(r["dap"]) for r in known]),
           "first_token_p50_ms": float(np.median([r["ms"]["first_token"] for r in known])),
           "steps": rate([r["dung"] for r in await ask_all(engine, mode, steps, f"{mode}-nhieu-buoc")])}
    print(f"{mode}: đúng {out['correct']['value']:.1f}%, từ chối đúng {out['refused']['value']:.1f}%, "
          f"từ chối nhầm {out['false_refusal']['value']:.1f}%, nhiều bước {out['steps']['value']:.1f}%, "
          f"chữ đầu {out['first_token_p50_ms']:.0f} ms")
    return out


def retrieval(engine: Engine, cases: list[dict], steps: list[dict]) -> dict:
    ranks, blocked, ms = [], [], []
    for case in cases:
        start = time.perf_counter()
        hits = engine.rag.search(case["hoi"])
        ms.append((time.perf_counter() - start) * 1000)
        if case["muc"]:
            ranks.append(next((i for i, (_, p) in enumerate(hits) if is_source(p, case["muc"])), 99))
        else:
            blocked.append(not hits)
    out = {"passages": len(engine.rag.passages), "top_k": engine.cfg.rag.top_k,
           "top1": rate([r == 0 for r in ranks]), "found": rate([r < 99 for r in ranks]),
           "blocked": rate(blocked), "p50_ms": float(np.median(ms)),
           "steps_found": rate([any(is_source(p, c["muc"]) for _, p in engine.rag.search(c["hoi"])) for c in steps])}
    print(f"đứng đầu {out['top1']['value']:.1f}%, có trong kết quả {out['found']['value']:.1f}%, "
          f"chặn câu ngoài phạm vi {out['blocked']['value']:.1f}%, "
          f"có trong kết quả của câu nhiều bước {out['steps_found']['value']:.1f}%, {out['p50_ms']:.0f} ms")
    return out


async def run(modes: list[str]) -> dict:
    engine = Engine(load_config())
    await asyncio.to_thread(engine.load)
    if engine.rag is None:
        raise SystemExit(engine.rag_error)
    cases, steps = questions("cau_hoi_lao_dong"), questions("cau_hoi_nhieu_buoc")
    out = {"questions": sum(bool(c["muc"]) for c in cases), "outside": sum(not c["muc"] for c in cases),
           "steps": len(steps), "retrieval": retrieval(engine, cases, steps), "modes": {}}
    try:
        for mode in modes:
            await engine.llm.warm_up(mode)
            out["modes"][mode] = await answers(engine, mode, cases, steps) | {"model": engine.cfg.llm.modes[mode]}
    finally:
        await engine.llm.close()
    return out


def main() -> None:
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--modes", nargs="*", default=[], choices=["fast", "quality"])
    args = parser.parse_args()
    out = asyncio.run(run(args.modes))
    if set(args.modes) == {"fast", "quality"}:  # chỉ bản đo đủ mới vào báo cáo
        save("rag", out)


if __name__ == "__main__":
    main()
