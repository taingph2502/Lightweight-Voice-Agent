"""Bộ câu hỏi lao động phải khớp với tài liệu: điều được dẫn có thật, trích đúng nguyên văn, phép tính đúng."""

import re

import pytest

from agent.config import ROOT
from eval.run_rag import correct, questions

SINGLE, STEPS = questions("cau_hoi_lao_dong"), questions("cau_hoi_nhieu_buoc")
SECTIONS = {f"{path.stem}: {part.splitlines()[0]}": part
            for path in (ROOT / "tai_lieu/lao_dong").glob("*.md")
            for part in re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.M)[1:]}


def text_of(source: str) -> str:
    found = [text for name, text in SECTIONS.items() if name == source or name.startswith(f"{source}.")]
    assert len(found) == 1, source
    return found[0]


def value(expression: str) -> float:
    for old, new in ((",", "."), (";", ","), ("×", "*"), ("−", "-")):
        expression = expression.replace(old, new)
    assert re.fullmatch(r"(?:max|min|[\d.,()+*/\s-])+", expression), expression
    return eval(expression, {"__builtins__": {}}, {"max": max, "min": min})


def test_no_duplicate_questions():
    asked = [re.sub(r"\W+", " ", c["hoi"].lower()).strip() for c in SINGLE + STEPS]
    assert len(set(asked)) == len(asked)


@pytest.mark.parametrize("case", [c for c in SINGLE if c["muc"]], ids=lambda c: c["hoi"])
def test_quote_is_in_the_cited_article(case):
    assert case["dap_an"]
    assert any(case["trich"] in text for text in [text_of(s) for s in case["muc"]])


@pytest.mark.parametrize("case", STEPS, ids=lambda c: c["hoi"])
def test_calculation_gives_the_answer(case):
    assert all(text_of(s) for s in case["muc"])
    if " = " not in case["tinh"]:  # câu tra bảng hoặc suy luận, không có phép tính
        return
    left, right = case["tinh"].split(" = ")
    assert value(left) == pytest.approx(value(right))
    # Tiền ghi bằng triệu hoặc nghìn đồng, nên so các chữ số có nghĩa.
    digits = [re.sub(r"\D", "", x).rstrip("0") for x in case["dap_an"][0]]
    assert re.sub(r"\D", "", right).strip("0") in digits


def test_wrong_unit_is_not_correct():
    groups = [["1,8 triệu", "1.800.000", "1 triệu 800"]]
    assert correct("Được 1.800.000 đồng.", groups) and correct("Được 1 triệu 800 nghìn.", groups)
    assert not correct("Được 1.800.000 nghìn.", groups)


def test_out_of_scope_questions_have_no_source():
    assert all(not c["muc"] and not c["trich"] for c in SINGLE if not c["dap_an"])
