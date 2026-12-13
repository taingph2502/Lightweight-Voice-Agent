"""Dữ liệu huấn luyện phải khớp văn bản, tính đúng và không lẫn điều luật dành cho đánh giá."""

import random
import re

import pytest

from agent.config import load_config
from agent.pipeline import NOT_FOUND, build_messages
from agent.rag import Passage, split_document
from eval.run_rag import is_source, questions
from finetune.build import (
    as_heard,
    held_out,
    law_questions,
    not_answerable,
    outside_questions,
    places,
    sample,
    source_of,
    thin_refusals,
)
from finetune.tinh_toan import KINDS, money, number, words

CASES = law_questions()


@pytest.fixture(scope="module")
def passages() -> list[Passage]:
    folder = load_config().rag.folder
    return [p for f in sorted(folder.glob("*.md")) for p in split_document(f.name, f.read_text(encoding="utf-8"))]


def _numbers(text: str) -> set[str]:
    return {x.lstrip("0") for x in re.findall(r"\d+(?:[.,]\d+)*", text)}


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["hoi"])
def test_law_answer_comes_from_its_passage(case, passages):
    source = source_of(case, passages)
    assert not is_source(source, held_out())
    assert _numbers(case["dap"]) <= _numbers(source.text) | _numbers(case["hoi"])
    assert len(case["dap"].split()) <= 48


def test_no_question_is_repeated_or_taken_from_the_exam():
    mine = [as_heard(x) for x in [*(c["hoi"] for c in CASES), *outside_questions()]]
    assert len(mine) == len(set(mine))
    exam = {as_heard(q["hoi"]) for name in ("cau_hoi_lao_dong", "cau_hoi_nhieu_buoc") for q in questions(name)}
    assert not exam & set(mine)


def test_exceptions_name_real_questions():
    assert not_answerable() <= {c["hoi"] for c in CASES}


def test_prompt_is_the_one_used_live():
    p = [Passage("a.md", "A", "x"), Passage("a.md", "B", "y")]
    row = sample("ngoai", "Hỏi?", p, NOT_FOUND)
    assert row["messages"][:-1] == build_messages([], "Hỏi?", p)
    assert row["messages"][0]["content"].endswith("B: y\n\nA: x")


@pytest.mark.parametrize(("n", "said"), [(5, "năm"), (10, "mười"), (15, "mười lăm"), (21, "hai mươi mốt"),
                                         (105, "một trăm lẻ năm"), (250, "hai trăm năm mươi")])
def test_words(n, said):
    assert words(n) == said


def test_money():
    assert [money(x) for x in (66.5, 1520, 12000)] == ["66,5 nghìn đồng", "1,52 triệu đồng", "12 triệu đồng"]
    assert number(1250) == "1.250"


@pytest.mark.parametrize("kind", KINDS, ids=lambda k: k.__name__)
def test_sums_state_their_rule(kind):
    """Phép "x% của y là z" và "a cộng b" viết trong câu trả lời phải đúng, và x phải có trong quy chế."""
    def value(text: str) -> float:
        return float(text.replace(".", "").replace(",", "."))

    for seed in range(200):
        case = kind(random.Random(seed))
        assert "None" not in case.dap and len(case.dap.split()) <= 48
        share = r"([\d,]+)% của ([\d,]+) triệu(?: là|, tức) ([\d.,]+) (nghìn|triệu)"
        for pct, base, got, unit in re.findall(share, case.dap):
            assert f"{pct}%" in case.dieu
            assert value(got) * (1 if unit == "nghìn" else 1000) == pytest.approx(value(pct) * value(base) * 10)
        for a, b, total in re.findall(r"(\d+)%? cộng (\d+)%?(?: là|, bằng) (\d+)", case.dap):
            assert int(a) + int(b) == int(total)


def test_places():
    p = Passage("a.md", "x", "- Vùng II, gồm các phường A Mai, Bến Tre và các xã Cù Lao, Đa Kai.\n"
                             "- Vùng III, gồm xã Ê Đê.\n- Vùng IV, gồm các xã, phường còn lại.")
    assert places(p) == [("phường A Mai", "II"), ("phường Bến Tre", "II"), ("xã Cù Lao", "II"), ("xã Đa Kai", "II"),
                         ("xã Ê Đê", "III")]


def test_refusals_are_thinned_to_the_share():
    rows = [sample("x", str(i), [], NOT_FOUND if i % 2 else "Có.") for i in range(180)]
    kept = [r["messages"][-1]["content"] for r in thin_refusals(rows, 0.1)]
    assert (kept.count("Có."), kept.count(NOT_FOUND)) == (90, 10)
