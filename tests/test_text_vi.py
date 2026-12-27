import pytest

from agent.llm import ThinkFilter
from agent.text_vi import SentenceSplitter, clean


def split(text: str, size: int = 1) -> list[str]:
    s = SentenceSplitter()
    out = [x for i in range(0, len(text), size) for x in s.feed(text[i : i + size])]
    return out + s.flush()


@pytest.mark.parametrize("size", [1, 3, 1000])
@pytest.mark.parametrize(("text", "expected"), [
    ("Sửa trong file .env nhé. Xong rồi.", ["Sửa trong file .env nhé.", "Xong rồi."]),
    ("Đổi cổng trong file .env.", ["Đổi cổng trong file .env."]),
    ("Dùng Python 3.12 đi. Ổn định.", ["Dùng Python 3.12 đi.", "Ổn định."]),
    ("Giá 1.250.000 đồng. Hết.", ["Giá 1.250.000 đồng.", "Hết."]),
    ("Có bút, vở, v.v. và thước.", ["Có bút, vở, v.v. và thước."]),
    ("Có bút, vở, v.v. Hết hàng.", ["Có bút, vở, v.v.", "Hết hàng."]),
    ("Ở TP. Hồ Chí Minh. Vâng!", ["Ở TP. Hồ Chí Minh.", "Vâng!"]),
    ("1. Mở máy.\n2. Gõ `docker ps`.", ["1. Mở máy.", "2. Gõ docker ps."]),
    ("Từ năm 2025. Đúng vậy.", ["Từ năm 2025.", "Đúng vậy."]),
    ("Thật à? Ừ… Được!", ["Thật à?", "Ừ…", "Được!"]),
])
def test_split(text, expected, size):
    assert split(text, size) == expected


def test_long_first_sentence_is_cut_at_comma_only_once():
    text = ("Trời có màu xanh vì ánh sáng mặt trời gồm nhiều màu khác nhau, và khi đi qua khí quyển, "
            "ánh sáng xanh bị tán xạ nhiều hơn, nên ta thấy màu xanh.")
    parts = split(text)
    assert len(parts) == 2
    assert parts[0].endswith("nhau,")
    assert " ".join(parts) == text


def test_decimal_comma_is_not_a_cut():
    text = "Kết quả của phép tính dài dòng này cho ra con số chính xác là 3,14159 mà không hề có sai lệch nào"
    assert split(text) == [text]


@pytest.mark.parametrize(("raw", "expected"), [
    ("Chạy `docker compose up -d`.", "Chạy docker compose up -d."),
    ("**Quan trọng:** đọc *kỹ*", "Quan trọng: đọc kỹ"),
    ("# Tiêu đề\n- một\n- hai", "Tiêu đề một hai"),
    ("Xem [trang này](http://a.b/c)", "Xem trang này"),
    ("biến my_long_name và 2*3*4", "biến my_long_name và 2*3*4"),
])
def test_clean(raw, expected):
    assert clean(raw) == expected


def test_markdown_only_is_not_spoken():
    assert split("``` \n---\n") == []


@pytest.mark.parametrize("size", [1, 4, 100])
def test_think_filter(size):
    text = "<think>\nLet me think <b\n</think>Chào bạn, 1 < 2"
    f = ThinkFilter()
    out = "".join(f.feed(text[i : i + size]) for i in range(0, len(text), size)) + f.flush()
    assert out == "Chào bạn, 1 < 2"
