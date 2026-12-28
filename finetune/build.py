"""Tạo dữ liệu huấn luyện cho model trả lời theo tài liệu, dạng hội thoại JSONL.

    uv run python -m finetune.build

Ghi train.jsonl và valid.jsonl vào data/finetune/. Prompt lấy từ `build_messages` nên giống hệt lúc chạy thật.
Mọi điều luật mà bộ đánh giá trong eval/ dùng đều bị loại, kể cả khỏi các đoạn đưa vào làm nhiễu.

    luat        câu hỏi soạn từ điều luật (cau_hoi_luat.json), kèm các đoạn tìm được thật
    vung        phường, xã thuộc vùng lương nào, sinh từ phụ lục Nghị định 399
    tinh        tính toán trên quy chế công ty hư cấu (tinh_toan.py)
    thieu_*     câu hỏi như trên nhưng đoạn chứa đáp án bị lấy đi: phải từ chối
    ngoai       câu ngoài phạm vi (ngoai_pham_vi.txt): phải từ chối
"""

import json
import random
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path

import numpy as np

from agent.config import ROOT, load_config
from agent.pipeline import NOT_FOUND, build_messages
from agent.rag import Embedder, Passage, Rag
from eval.run_rag import is_source, questions
from finetune.tinh_toan import COMPANIES, KINDS, overtime, stacked

HERE = Path(__file__).parent
OUT = ROOT / "data" / "finetune"
TOP_K = 3
REGIONS, SUMS = 220, 560
MISSING_REGIONS, MISSING_SUMS = 50, 90
TOO_CLOSE = 0.85  # câu huấn luyện giống một câu đánh giá hơn mức này thì bỏ
REFUSALS = 0.1  # tỉ lệ mẫu từ chối; đã thử 0,26 và 0,1, từ chối nhầm không khác rõ (docs/THU_NGHIEM.md)
REPEATS = 0.87  # đoạn giống một đoạn đánh giá từ mức này là nhắc lại cùng nội dung
SAME = 0.8  # đoạn khác giống đoạn nguồn hơn mức này có thể cũng chứa đáp án


def law_questions() -> list[dict]:
    return json.loads((HERE / "cau_hoi_luat.json").read_text(encoding="utf-8"))


def outside_questions() -> list[str]:
    return (HERE / "ngoai_pham_vi.txt").read_text(encoding="utf-8").splitlines()


def not_answerable() -> set[str]:
    """Câu mà bỏ điều nguồn rồi vẫn trả lời được từ điều khác, nên không dùng làm mẫu từ chối."""
    return set((HERE / "van_tra_loi_duoc.txt").read_text(encoding="utf-8").splitlines())


def held_out() -> list[str]:
    return sorted({m for name in ("cau_hoi_lao_dong", "cau_hoi_nhieu_buoc") for q in questions(name) for m in q["muc"]})


def source_of(case: dict, passages: Iterable[Passage]) -> Passage:
    return next(p for p in passages if is_source(p, [case["nguon"]]) and case["trich"] in p.text)


def as_heard(text: str) -> str:
    """Câu hỏi như bộ nhận dạng giọng nói có thể trả về: không viết hoa, không dấu câu."""
    return re.sub(r"[?.,!]", "", text).lower()


def sample(kind: str, question: str, passages: Sequence[Passage], answer: str) -> dict:
    """`passages` xếp theo độ khớp giảm dần, như kết quả tìm kiếm."""
    return {"loai": kind,
            "messages": [*build_messages([], question, passages), {"role": "assistant", "content": answer}]}


def place(source: Passage, others: Sequence[Passage], rng: random.Random) -> list[Passage]:
    """Đoạn đúng thường đứng đầu, nhưng không phải luôn luôn: tìm kiếm thật có đoạn đúng đứng đầu 77%."""
    out = list(others[: TOP_K - 1])
    out.insert(rng.choices(range(len(out) + 1), [77, 12, 11][: len(out) + 1])[0], source)
    return out


def law(pool: list[Passage], matrix: np.ndarray, embed: Embedder, rng: random.Random) -> list[dict]:
    cases, out, skip = law_questions(), [], not_answerable()
    scores = embed([c["hoi"] for c in cases]) @ matrix.T
    for case, score in zip(cases, scores, strict=True):
        source = source_of(case, pool)
        near = matrix @ matrix[pool.index(source)]
        ranked = [pool[i] for i in np.argsort(-score)]
        top = ranked[:TOP_K]
        if source not in top:
            top = place(source, ranked, rng)
        out.append(sample("luat", case["hoi"], top, case["dap"]))
        # Bản thứ hai: câu hỏi kiểu nhận dạng giọng nói, các đoạn nhiễu khác.
        rest = [p for p in ranked[:12] if p not in top]
        out.append(sample("luat", as_heard(case["hoi"]), place(source, rng.sample(rest, 2), rng), case["dap"]))
        if case["hoi"] not in skip:
            far = [pool[i] for i in np.argsort(-score)
                   if near[i] < SAME and not is_source(pool[i], [case["nguon"]])]
            out.append(sample("thieu_luat", case["hoi"], far[:TOP_K], NOT_FOUND))
    return out


_REGION = re.compile(r"Vùng (I{1,3}|IV), gồm (?!các xã, phường)(.+)")


def places(passage: Passage) -> list[tuple[str, str]]:
    """Các cặp ("phường Kinh Bắc", "II") trong một đoạn phụ lục."""
    out = []
    for region, text in _REGION.findall(passage.text):
        kind = ""
        for item in re.split(r", | và (?=các |xã |phường )", text.rstrip(".;")):
            if m := re.match(r"(?:các )?(phường|xã|đặc khu) (.+)", item):
                kind, item = m[1], m[2]
            if kind and re.fullmatch(r"(?:[A-ZĐÀ-Ỹ][\w']*)(?: [A-ZĐÀ-Ỹ0-9][\w']*){0,3}", item):
                out.append((f"{kind} {item}", region))
    return out


def regions(pool: list[Passage], rng: random.Random) -> list[dict]:
    lists = [p for p in pool if "Vùng lương tối thiểu tại" in p.heading]
    found = [(p, name, region) for p in lists for name, region in places(p)]
    # Một tên có mặt ở hai vùng của cùng tỉnh thì câu hỏi mơ hồ.
    count = Counter((p.heading, name.split(" ", 1)[1]) for p, name, _ in found)
    found = [x for x in found if count[x[0].heading, x[1].split(" ", 1)[1]] == 1]
    out = []
    for i, (p, name, region) in enumerate(rng.sample(found, REGIONS + MISSING_REGIONS)):
        province = re.split(r"tại (?:tỉnh |thành phố (?!Hồ))", p.heading)[-1].split("tại ")[-1]
        province = province[0].upper() + province[1:]
        ask = rng.choice([f"{name[0].upper() + name[1:]} ở {province} thuộc vùng lương mấy?",
                          f"Làm việc ở {name}, {province} thì tính lương tối thiểu theo vùng nào?",
                          f"{province} có {name}, chỗ đó là vùng mấy?"])
        others = rng.sample([x for x in lists if x.heading != p.heading], TOP_K)
        if i < REGIONS:
            out.append(sample("vung", ask, place(p, others, rng),
                              f"{name[0].upper() + name[1:]} ở {province} thuộc vùng {region}."))
        else:
            out.append(sample("thieu_vung", ask, others, NOT_FOUND))
    return out


def sums(pool: list[Passage], rng: random.Random) -> list[dict]:
    out = []
    no_overtime = [p for p in pool if "thêm giờ" not in p.text]
    for i in range(SUMS + MISSING_SUMS):
        main = KINDS[i % len(KINDS)]
        # Hai điều đều nói về làm thêm giờ mà nằm cạnh nhau thì câu hỏi có hai đáp án.
        clash = {main} | ({overtime, stacked} if main in (overtime, stacked) else set())
        kinds = [main, *rng.sample([k for k in KINDS if k not in clash], TOP_K)]
        company, first = rng.choice(COMPANIES), rng.randint(3, 40)
        rules = [k(rng) for k in kinds]
        made = [Passage("quy_che.md", f"Quy chế Công ty {company} - Điều {first + n}. {x.ten}", x.dieu)
                for n, x in enumerate(rules)]
        others = made[1:] if rng.random() < 0.6 else rng.sample(no_overtime, TOP_K)
        case = rules[0]
        ask = as_heard(case.hoi) if rng.random() < 0.2 and not re.search(r"\d[.,]\d", case.hoi) else case.hoi
        if i < SUMS:
            out.append(sample("tinh", ask, place(made[0], others, rng), case.dap))
        else:
            out.append(sample("thieu_tinh", ask, others, NOT_FOUND))
    return out


def outside(pool: list[Passage], matrix: np.ndarray, embed: Embedder) -> list[dict]:
    asks = outside_questions()
    return [sample("ngoai", ask, [pool[i] for i in np.argsort(-score)[:TOP_K]], NOT_FOUND)
            for ask, score in zip(asks, embed(asks) @ matrix.T, strict=True)]


def question_of(row: dict) -> str:
    return row["messages"][-2]["content"]


def drop_close(rows: list[dict], embed: Embedder) -> list[dict]:
    """Bỏ câu gần trùng câu đánh giá. Câu hỏi vùng luôn giống nhau về mẫu câu, chỉ khác tên nơi, nên không xét."""
    exam = embed([q["hoi"] for name in ("cau_hoi_lao_dong", "cau_hoi_nhieu_buoc") for q in questions(name)])
    close = (embed([question_of(r) for r in rows]) @ exam.T).max(axis=1)
    return [r for r, x in zip(rows, close, strict=True) if x < TOO_CLOSE or r["loai"].endswith("vung")]


def usable(passages: Sequence[Passage], matrix: np.ndarray) -> list[int]:
    """Bỏ điều luật dành cho đánh giá và các điều nhắc lại nội dung của chúng ở văn bản khác.

    Các phụ lục vùng lương giống nhau về mẫu câu nhưng khác tỉnh nên vẫn giữ.
    """
    exam = held_out()
    held = np.array([is_source(p, exam) for p in passages])
    near = (matrix @ matrix[held].T).max(axis=1) >= REPEATS
    repeated = {(p.file, p.heading) for p, x in zip(passages, near, strict=True) if x and "Vùng lương" not in p.heading}
    return [i for i, p in enumerate(passages) if not held[i] and (p.file, p.heading) not in repeated]


def build() -> list[dict]:
    cfg, rng = load_config().rag, random.Random(20261228)
    embed = Embedder(cfg.model_dir)
    rag = Rag(cfg.folder, embed, cfg.cache, TOP_K, cfg.min_score)
    keep = usable(rag.passages, rag._matrix)
    pool, matrix = [rag.passages[i] for i in keep], rag._matrix[keep]
    rows = [*law(pool, matrix, embed, rng), *regions(pool, rng), *sums(pool, rng), *outside(pool, matrix, embed)]
    unique = {json.dumps(r["messages"], ensure_ascii=False): r for r in rows}
    rows = drop_close(list(unique.values()), embed)
    rng.shuffle(rows)
    return thin_refusals(rows)


def is_refusal(row: dict) -> bool:
    return row["messages"][-1]["content"] == NOT_FOUND


def thin_refusals(rows: list[dict], share: float = REFUSALS) -> list[dict]:
    """Giữ các mẫu từ chối đầu tiên, vừa đủ `share` tổng số. `rows` phải được xáo trước."""
    room = round(sum(not is_refusal(r) for r in rows) * share / (1 - share))
    out = []
    for row in rows:
        if is_refusal(row):
            if room <= 0:
                continue
            room -= 1
        out.append(row)
    return out


def split(rows: list[dict], share: float = 0.05) -> tuple[list[dict], list[dict]]:
    """Tách theo câu hỏi, để hai bản của một câu không nằm ở cả hai bên."""
    names = list(dict.fromkeys(as_heard(question_of(r)) for r in rows))
    valid = set(names[: round(len(names) * share)])
    return ([r for r in rows if as_heard(question_of(r)) not in valid],
            [r for r in rows if as_heard(question_of(r)) in valid])


def main() -> None:
    rows = build()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, part in zip(("train", "valid"), split(rows), strict=True):
        (OUT / f"{name}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part), encoding="utf-8", newline="\n")
        print(name, len(part), dict(Counter(r["loai"] for r in part)))
    refusals = sum(map(is_refusal, rows))
    print(f"tổng {len(rows)}, mẫu từ chối {refusals / len(rows):.0%}")


if __name__ == "__main__":
    main()
